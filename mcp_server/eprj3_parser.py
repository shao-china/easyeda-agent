"""Lightweight parser for EasyEDA Pro .eprj3 folder-based projects."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Eprj3Summary:
    """Structured summary of an .eprj3 project directory."""

    project_dir: str
    project_file: str | None
    schematic_files: list[str] = field(default_factory=list)
    pcb_files: list[str] = field(default_factory=list)
    record_counts: dict[str, int] = field(default_factory=dict)
    components: list[dict[str, Any]] = field(default_factory=list)
    nets: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_dir": self.project_dir,
            "project_file": self.project_file,
            "schematic_files": self.schematic_files,
            "pcb_files": self.pcb_files,
            "record_counts": self.record_counts,
            "components": self.components,
            "nets": self.nets,
            "errors": self.errors,
        }


def parse_log_document(file_path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse an EasyEDA Pro JSON-lines log document (.esch2 / .epcb2).

    Each non-empty line follows:
        {"type":"...","id":"...","ticket":N}||{"key":"value",...}|
    """
    records: list[dict[str, Any]] = []
    errors: list[str] = []

    text = file_path.read_text(encoding="utf-8", errors="replace")
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        if line.endswith("|"):
            line = line[:-1]
        if "||" not in line:
            errors.append(f"{file_path.name}:{line_no}: missing '||' delimiter")
            continue

        meta_str, payload_str = line.split("||", 1)
        try:
            meta = json.loads(meta_str)
            payload = json.loads(payload_str)
            records.append({"meta": meta, "payload": payload})
        except json.JSONDecodeError as exc:
            errors.append(f"{file_path.name}:{line_no}: JSON decode error: {exc}")

    return records, errors


def inspect_eprj3_project(project_path: str | Path) -> Eprj3Summary:
    """Inspect an .eprj3 project directory and extract a structured summary."""
    root = Path(project_path).resolve()
    if not root.exists():
        return Eprj3Summary(
            project_dir=str(root),
            project_file=None,
            errors=[f"Path does not exist: {root}"],
        )

    # Support passing either the project directory or the .eprj3 file itself
    if root.is_file():
        project_file = root
        root = root.parent
    else:
        eprj3_files = sorted(root.glob("*.eprj3"))
        project_file = eprj3_files[0] if eprj3_files else None

    summary = Eprj3Summary(
        project_dir=str(root),
        project_file=str(project_file) if project_file else None,
    )

    if project_file is None:
        summary.errors.append("No .eprj3 index file found in project directory.")

    sch_dir = root / "sch"
    if sch_dir.exists():
        for esch in sorted(sch_dir.rglob("*.esch2")):
            rel = str(esch.relative_to(root))
            summary.schematic_files.append(rel)
            records, parse_errs = parse_log_document(esch)
            summary.errors.extend(parse_errs)
            summary.record_counts[rel] = len(records)

            net_set = set(summary.nets)
            placed_components: dict[str, dict[str, Any]] = {}
            attrs_by_parent: dict[str, dict[str, Any]] = {}

            for rec in records:
                meta = rec["meta"]
                payload = rec["payload"]
                rec_type = str(meta.get("type", "")).upper()
                rec_id = str(meta.get("id", ""))

                if rec_type == "COMPONENT":
                    placed_components[rec_id] = {
                        "id": rec_id,
                        "part_id": payload.get("partId"),
                        "x": payload.get("x"),
                        "y": payload.get("y"),
                        "rotation": payload.get("rotation", 0),
                        "attrs": dict(payload.get("attrs") or {}),
                    }
                elif rec_type == "ATTR":
                    parent_id = payload.get("parentId") or payload.get("partId") or ""
                    key = payload.get("key")
                    val = payload.get("value")
                    if parent_id and key:
                        attrs_by_parent.setdefault(str(parent_id), {})[str(key)] = val
                    if str(key).lower() in ("net", "netname") and isinstance(val, str) and val.strip():
                        net_set.add(val.strip())
                elif rec_type in ("NETLABEL", "PORT"):
                    net_name = payload.get("net") or payload.get("name") or payload.get("text")
                    if isinstance(net_name, str) and net_name.strip():
                        net_set.add(net_name.strip())

            for comp_id, comp in placed_components.items():
                part_id = str(comp.get("part_id") or "")
                merged_attrs = {}
                if part_id in attrs_by_parent:
                    merged_attrs.update(attrs_by_parent[part_id])
                if comp_id in attrs_by_parent:
                    merged_attrs.update(attrs_by_parent[comp_id])
                merged_attrs.update(comp.get("attrs") or {})

                summary.components.append(
                    {
                        "id": comp_id,
                        "part_id": part_id or None,
                        "designator": merged_attrs.get("Designator") or merged_attrs.get("designator"),
                        "value": merged_attrs.get("Value") or merged_attrs.get("value") or merged_attrs.get("Name"),
                        "footprint": merged_attrs.get("Footprint") or merged_attrs.get("footprint"),
                        "x": comp["x"],
                        "y": comp["y"],
                    }
                )
            summary.nets = sorted(net_set)

    pcb_dir = root / "pcb"
    if pcb_dir.exists():
        for epcb in sorted(pcb_dir.rglob("*.epcb2")):
            summary.pcb_files.append(str(epcb.relative_to(root)))

    return summary
