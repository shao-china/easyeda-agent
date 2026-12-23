"""Bridge for discovering and invoking EasyEDA Pro CLI (easyeda-pro)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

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
