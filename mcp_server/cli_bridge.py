"""Bridge for discovering and invoking EasyEDA Pro CLI (easyeda-pro)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from mcp_server.eprj3_parser import inspect_eprj3_project

DEFAULT_WINDOWS_PATHS = [
    r"D:\english-file\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\easyeda-pro\easyeda-pro.exe",
    r"C:\Program Files (x86)\easyeda-pro\easyeda-pro.exe",
    r"D:\Program Files\easyeda-pro\easyeda-pro.exe",
]


def find_easyeda_cli() -> str | None:
    """Locate lceda-pro / easyeda-pro executable from env var, PATH, or common install paths."""
    for env_key in ("EASYEDA_PRO_PATH", "LCEDA_PRO_PATH"):
        env_path = os.environ.get(env_key)
        if env_path and Path(env_path).is_file():
            return env_path

    for name in ("lceda-pro", "lceda-pro.exe", "easyeda-pro", "easyeda-pro.exe", "easyeda-client-cli"):
        found = shutil.which(name)
        if found:
            return found

    for candidate in DEFAULT_WINDOWS_PATHS:
        if Path(candidate).is_file():
            return candidate

    return None


def run_cli(args: list[str], timeout_sec: int = 15) -> dict[str, Any]:
    """Run easyeda-pro CLI with given arguments and parse JSON output if possible."""
    exe = find_easyeda_cli()
    if not exe:
        return {
            "ok": False,
            "error": "easyeda-pro executable not found. Set EASYEDA_PRO_PATH or add it to PATH.",
        }

    try:
        proc = subprocess.run(
            [exe, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_sec,
        )
    except Exception as exc:
        return {"ok": False, "executable": exe, "error": str(exc)}

    stdout = proc.stdout.strip()
    stderr = proc.stderr.strip()
    parsed: Any = None
    if stdout:
        try:
            parsed = json.loads(stdout)
        except json.JSONDecodeError:
            parsed = None

    return {
        "ok": proc.returncode == 0,
        "executable": exe,
        "returncode": proc.returncode,
        "json": parsed,
        "stdout": stdout if parsed is None else None,
        "stderr": stderr or None,
    }


def check_environment() -> dict[str, Any]:
    """Check Python runtime, easyeda-pro CLI availability, and editor connection."""
    import sys

    exe = find_easyeda_cli()
    result: dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "easyeda_cli_path": exe,
        "doctor": None,
    }
    if exe:
        result["doctor"] = run_cli(["doctor"])
    else:
        result["note"] = (
            "未在默认路径或 PATH 中检测到 easyeda-pro；可通过环境变量 EASYEDA_PRO_PATH 指定路径。"
        )
    return result


def open_project(project_path: str | Path) -> dict[str, Any]:
    """Open an .eprj3 project in the running EasyEDA Pro editor."""
    return run_cli(["open", "--path", str(Path(project_path).resolve())])


def list_sessions() -> dict[str, Any]:
    """List active EasyEDA Pro editor sessions."""
    return run_cli(["session", "list"])


def invoke_script(session_id: str, script_code: str) -> dict[str, Any]:
    """Execute JavaScript inside an active EasyEDA Pro editor session."""
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write(script_code)
        tmp_path = tmp.name
    try:
        return run_cli(["invoke", "--session", session_id, "--script", tmp_path])
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def validate_project(project_path: str | Path) -> dict[str, Any]:
    """Validate an .eprj3 project via CLI format validate + local structural parser."""
    resolved = str(Path(project_path).resolve())
    local_summary = inspect_eprj3_project(resolved)
    cli_res = run_cli(["format", "validate", "--path", resolved]) if find_easyeda_cli() else None
    return {
        "ok": len(local_summary.errors) == 0 and (cli_res is None or cli_res.get("ok", False)),
        "local_validation": {
            "project_file": local_summary.project_file,
            "schematic_count": len(local_summary.schematic_files),
            "pcb_count": len(local_summary.pcb_files),
            "component_count": len(local_summary.components),
            "net_count": len(local_summary.nets),
            "errors": local_summary.errors,
        },
        "cli_validation": cli_res,
    }
