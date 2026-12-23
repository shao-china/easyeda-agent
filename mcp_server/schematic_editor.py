"""Safe schematic editing primitives for .eprj3 / .esch2 files with auto-snapshot & diff."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from mcp_server.eprj3_parser import inspect_eprj3_project, parse_log_document
from mcp_server.snapshot_manager import backup_snapshot


def _resolve_project_root(project_path: str | Path) -> Path:
    root = Path(project_path).resolve()
    return root.parent if root.is_file() else root


def _format_log_line(meta: dict[str, Any], payload: dict[str, Any]) -> str:
    meta_json = json.dumps(meta, ensure_ascii=False, separators=(",", ":"))
    payload_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"{meta_json}||{payload_json}|"


def _find_target_esch2(root: Path, sheet_name: str | None = None) -> Path | None:
    esch_files = sorted((root / "sch").rglob("*.esch2")) if (root / "sch").exists() else []
    if not esch_files:
        return None
    if not sheet_name:
        return esch_files[0]
    for f in esch_files:
        if f.stem == sheet_name or f.name == sheet_name:
            return f
    return None


def update_component_attr(
    project_path: str | Path,
    designator_or_id: str,
    key: str,
    new_value: str,
    sheet_name: str | None = None,
) -> dict[str, Any]:
    """Safely update (or add) an ATTR on a placed component in an .esch2 sheet.

    Automatically creates a pre-edit snapshot and verifies zero parse errors after writing.
    """
    root = _resolve_project_root(project_path)
    esch_file = _find_target_esch2(root, sheet_name)
    if esch_file is None:
        return {"ok": False, "error": "No matching .esch2 schematic file found."}

    records, parse_errs = parse_log_document(esch_file)
    if parse_errs:
        return {"ok": False, "error": "Aborted due to existing parse errors", "details": parse_errs[:5]}

    # Build component lookup by id and Designator
    comp_ids: set[str] = set()
    designator_to_comp_id: dict[str, str] = {}
    max_ticket = 0

    for rec in records:
        meta = rec["meta"]
        payload = rec["payload"]
        ticket = meta.get("ticket")
        if isinstance(ticket, int) and ticket > max_ticket:
            max_ticket = ticket

        rec_type = str(meta.get("type", "")).upper()
        if rec_type == "COMPONENT":
            comp_ids.add(str(meta.get("id", "")))
        elif rec_type == "ATTR" and payload.get("key") == "Designator":
            parent_id = str(payload.get("parentId") or "")
            val = str(payload.get("value") or "")
            if parent_id and val:
                designator_to_comp_id[val] = parent_id

    target_comp_id = (
        designator_or_id
        if designator_or_id in comp_ids
        else designator_to_comp_id.get(designator_or_id)
    )
    if not target_comp_id:
        return {
            "ok": False,
            "error": f"Placed component '{designator_or_id}' not found in {esch_file.name}.",
        }

    # Take safety snapshot before modifying any file
    snap = backup_snapshot(root, label=f"edit_{designator_or_id}_{key}")
    if not snap.get("ok"):
        return {"ok": False, "error": "Failed to create pre-edit snapshot", "snapshot": snap}

    old_value: Any = None
    updated = False
    for rec in records:
        meta = rec["meta"]
        payload = rec["payload"]
        if (
            str(meta.get("type", "")).upper() == "ATTR"
            and str(payload.get("parentId") or "") == target_comp_id
            and payload.get("key") == key
        ):
            old_value = payload.get("value")
            payload["value"] = new_value
            meta["ticket"] = max_ticket + 1
            updated = True
            break

    if not updated:
        new_id = f"e_{uuid.uuid4().hex[:8]}"
        new_rec = {
            "meta": {"type": "ATTR", "ticket": max_ticket + 1, "id": new_id},
            "payload": {
                "groupId": "",
                "locked": False,
                "zIndex": 100,
                "parentId": target_comp_id,
                "key": key,
                "value": new_value,
                "keyVisible": False,
                "valueVisible": key in ("Designator", "Value"),
                "x": None,
                "y": None,
                "rotation": 0,
                "align": "LEFT_BOTTOM",
                "version": "2.0",
                "yAxisDirection": "up",
            },
        }
        records.append(new_rec)

    lines = [_format_log_line(r["meta"], r["payload"]) for r in records]
    esch_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Post-edit verification
    post_summary = inspect_eprj3_project(root)
    return {
        "ok": len(post_summary.errors) == 0,
        "snapshot_id": snap["snapshot_id"],
        "sheet": str(esch_file.relative_to(root)),
        "diff": {
            "component_id": target_comp_id,
            "target": designator_or_id,
            "key": key,
            "old_value": old_value,
            "new_value": new_value,
            "action": "updated" if updated else "inserted",
        },
        "post_errors": post_summary.errors,
    }
