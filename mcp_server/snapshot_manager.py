"""Snapshot backup and rollback manager for .eprj3 projects."""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

SNAPSHOT_DIR_NAME = ".easyeda-agent-snapshots"


def _resolve_project_root(project_path: str | Path) -> Path:
    root = Path(project_path).resolve()
    if root.is_file():
        return root.parent
    return root


def _sanitize_label(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_\-]+", "_", label.strip())
    return cleaned.strip("_") or "auto"


def backup_snapshot(project_path: str | Path, label: str = "auto") -> dict[str, Any]:
    """Create a full snapshot of an .eprj3 project directory before editing."""
    root = _resolve_project_root(project_path)
    if not root.exists():
        return {"ok": False, "error": f"Project path does not exist: {root}"}

    snapshots_root = root / SNAPSHOT_DIR_NAME
    snapshots_root.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    safe_label = _sanitize_label(label)
    snapshot_id = f"{ts}_{safe_label}"
    target_dir = snapshots_root / snapshot_id
    target_dir.mkdir(parents=True, exist_ok=True)

    copied_files: list[str] = []
    for item in root.iterdir():
        if item.name in (SNAPSHOT_DIR_NAME, ".git"):
            continue
        dest = target_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
            for f in dest.rglob("*"):
                if f.is_file():
                    copied_files.append(str(f.relative_to(target_dir)))
        elif item.is_file():
            shutil.copy2(item, dest)
            copied_files.append(item.name)

    manifest = {
        "snapshot_id": snapshot_id,
        "label": label,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "project_dir": str(root),
        "file_count": len(copied_files),
        "files": sorted(copied_files),
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    return {"ok": True, **manifest, "snapshot_path": str(target_dir)}


def list_snapshots(project_path: str | Path) -> dict[str, Any]:
    """List available snapshots for an .eprj3 project, newest first."""
    root = _resolve_project_root(project_path)
    snapshots_root = root / SNAPSHOT_DIR_NAME
    if not snapshots_root.exists():
        return {"ok": True, "project_dir": str(root), "snapshots": []}

    snapshots: list[dict[str, Any]] = []
    for entry in sorted(snapshots_root.iterdir(), reverse=True):
        if not entry.is_dir():
            continue
        manifest_file = entry / "manifest.json"
        if manifest_file.is_file():
            try:
                snapshots.append(json.loads(manifest_file.read_text(encoding="utf-8")))
                continue
            except json.JSONDecodeError:
                pass
        snapshots.append({"snapshot_id": entry.name, "snapshot_path": str(entry)})

    return {"ok": True, "project_dir": str(root), "snapshots": snapshots}


def rollback_snapshot(project_path: str | Path, snapshot_id: str) -> dict[str, Any]:
    """Restore an .eprj3 project directory from a previously saved snapshot."""
    root = _resolve_project_root(project_path)
    snapshot_dir = root / SNAPSHOT_DIR_NAME / snapshot_id
    if not snapshot_dir.is_dir():
        return {
            "ok": False,
            "error": f"Snapshot not found: {snapshot_id}",
            "project_dir": str(root),
        }

    # Remove current project files/dirs except snapshot storage and .git
    for item in root.iterdir():
        if item.name in (SNAPSHOT_DIR_NAME, ".git"):
            continue
        if item.is_dir():
            shutil.rmtree(item)
        elif item.is_file():
            item.unlink()

    restored_files: list[str] = []
    for item in snapshot_dir.iterdir():
        if item.name == "manifest.json":
            continue
        dest = root / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
            for f in dest.rglob("*"):
                if f.is_file():
                    restored_files.append(str(f.relative_to(root)))
        elif item.is_file():
            shutil.copy2(item, dest)
            restored_files.append(item.name)

    return {
        "ok": True,
        "snapshot_id": snapshot_id,
        "project_dir": str(root),
        "restored_count": len(restored_files),
        "restored_files": sorted(restored_files),
    }
