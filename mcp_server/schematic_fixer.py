"""Check-Fix auto-repair loop and STM32 minimum-system .eprj3 project generator."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from mcp_server.eprj3_parser import inspect_eprj3_project, parse_log_document
from mcp_server.pinout_codegen import generate_board_pins_header
from mcp_server.schematic_editor import _find_target_esch2, _format_log_line, _resolve_project_root
from mcp_server.snapshot_manager import backup_snapshot
from mcp_server.stm32_analyzer import allocate_stm32_pins, audit_stm32_schematic
from mcp_server.stm32_db import lookup_stm32_mcu


def _next_designator(existing_designators: set[str], prefix: str) -> str:
    idx = 1
    while f"{prefix}{idx}" in existing_designators:
        idx += 1
    des = f"{prefix}{idx}"
    existing_designators.add(des)
    return des


def _append_component(
    records: list[dict[str, Any]],
    next_ticket: int,
    designator: str,
    value: str,
    part_id: str,
    x: int,
    y: int,
) -> int:
    comp_id = f"c_{uuid.uuid4().hex[:8]}"
    records.append(
        {
            "meta": {"type": "COMPONENT", "ticket": next_ticket, "id": comp_id},
            "payload": {"partId": part_id, "x": x, "y": y, "rotation": 0, "attrs": {}},
        }
    )
    records.append(
        {
            "meta": {"type": "ATTR", "ticket": next_ticket + 1, "id": f"a_{uuid.uuid4().hex[:8]}"},
            "payload": {"parentId": comp_id, "key": "Designator", "value": designator},
        }
    )
    records.append(
        {
            "meta": {"type": "ATTR", "ticket": next_ticket + 2, "id": f"a_{uuid.uuid4().hex[:8]}"},
            "payload": {"parentId": comp_id, "key": "Value", "value": value},
        }
    )
    return next_ticket + 3


def _append_netlabel(
    records: list[dict[str, Any]],
    next_ticket: int,
    net_name: str,
) -> int:
    records.append(
        {
            "meta": {"type": "NETLABEL", "ticket": next_ticket, "id": f"n_{uuid.uuid4().hex[:8]}"},
            "payload": {"net": net_name},
        }
    )
    return next_ticket + 1


def auto_fix_stm32_schematic(
    project_path: str | Path,
    max_rounds: int = 2,
) -> dict[str, Any]:
    """Run Check-Fix loop on an .eprj3 STM32 schematic until clean or max_rounds reached."""
    root = _resolve_project_root(project_path)
    esch_file = _find_target_esch2(root)
    if esch_file is None:
        return {"ok": False, "error": "No .esch2 schematic file found."}

    before_audit = audit_stm32_schematic(root)
    if not before_audit.get("ok"):
        return before_audit

    if (
        before_audit["summary"]["error_count"] == 0
        and before_audit["summary"]["warning_count"] == 0
    ):
        return {
            "ok": True,
            "rounds_executed": 0,
            "applied_fixes": [],
            "before_summary": before_audit["summary"],
            "after_summary": before_audit["summary"],
            "remaining_issues": before_audit["issues"],
        }

    snap = backup_snapshot(root, label="before_autofix")
    if not snap.get("ok"):
        return {"ok": False, "error": "Snapshot backup failed", "snapshot": snap}

    applied_fixes: list[str] = []
    rounds_executed = 0

    for _ in range(max_rounds):
        current_audit = audit_stm32_schematic(root)
        codes = {i["code"] for i in current_audit["issues"]}
        fixable = codes & {
            "MISSING_3V3_NET",
            "INSUFFICIENT_DECOUPLING_CAPS",
            "F4_MISSING_VCAP",
            "BOOT0_UNCONNECTED",
            "BOOT0_NO_PULLDOWN",
            "MISSING_NRST_NET",
            "MISSING_SWD_DEBUG",
            "I2C_MISSING_PULLUP",
        }
        if not fixable:
            break

        rounds_executed += 1
        records, _ = parse_log_document(esch_file)
        max_ticket = max((r["meta"].get("ticket", 0) for r in records if isinstance(r["meta"].get("ticket"), int)), default=0)
        next_ticket = max_ticket + 1

        summary = inspect_eprj3_project(root)
        existing_des = {str(c.get("designator")) for c in summary.components if c.get("designator")}
        existing_nets = {n.upper() for n in summary.nets}
        y_cursor = 700 + len(applied_fixes) * 40

        if "MISSING_3V3_NET" in codes:
            if "3V3" not in existing_nets:
                next_ticket = _append_netlabel(records, next_ticket, "3V3")
                existing_nets.add("3V3")
            if "GND" not in existing_nets:
                next_ticket = _append_netlabel(records, next_ticket, "GND")
                existing_nets.add("GND")
            applied_fixes.append("补齐 3V3 与 GND 供电网络标签")

        if "INSUFFICIENT_DECOUPLING_CAPS" in codes:
            mcu_name = next((m["mcu"] for m in current_audit["detected_mcus"] if m.get("known")), "STM32F103C8T6")
            min_caps = lookup_stm32_mcu(mcu_name)["spec"]["min_decoupling_caps"]
            cur_caps = current_audit["summary"]["decoupling_cap_count"]
            needed = max(0, min_caps - cur_caps)
            for idx in range(needed):
                des = _next_designator(existing_des, "C")
                next_ticket = _append_component(records, next_ticket, des, "100nF", "C0603_100nF.1", 250 + idx * 50, y_cursor)
            if needed:
                applied_fixes.append(f"补齐 {needed} 颗 100nF 去耦电容")

        if "F4_MISSING_VCAP" in codes:
            for idx in range(2):
                des = _next_designator(existing_des, "C")
                next_ticket = _append_component(records, next_ticket, des, "2.2uF", "C0603_2.2uF.1", 250 + idx * 50, y_cursor + 40)
            for net in ("VCAP_1", "VCAP_2"):
                if net not in existing_nets:
                    next_ticket = _append_netlabel(records, next_ticket, net)
            applied_fixes.append("补齐 STM32F4 VCAP_1/VCAP_2 2.2uF 电容")

        if "BOOT0_UNCONNECTED" in codes or "BOOT0_NO_PULLDOWN" in codes:
            if "BOOT0" not in existing_nets:
                next_ticket = _append_netlabel(records, next_ticket, "BOOT0")
            des = _next_designator(existing_des, "R")
            next_ticket = _append_component(records, next_ticket, des, "10k", "R0603_10k.1", 400, y_cursor)
            applied_fixes.append(f"添加 BOOT0 网络标签与 10kΩ 下拉电阻 ({des})")

        if "MISSING_NRST_NET" in codes:
            if "NRST" not in existing_nets:
                next_ticket = _append_netlabel(records, next_ticket, "NRST")
            des = _next_designator(existing_des, "C")
            next_ticket = _append_component(records, next_ticket, des, "100nF", "C0603_100nF.1", 450, y_cursor)
            applied_fixes.append(f"添加 NRST 复位网络与 100nF 电容 ({des})")

        if "MISSING_SWD_DEBUG" in codes:
            for net in ("SWDIO", "SWCLK"):
                if net not in existing_nets:
                    next_ticket = _append_netlabel(records, next_ticket, net)
            applied_fixes.append("引出 SWDIO / SWCLK 调试接口网络")

        if "I2C_MISSING_PULLUP" in codes:
            r_scl = _next_designator(existing_des, "R")
            r_sda = _next_designator(existing_des, "R")
            next_ticket = _append_component(records, next_ticket, r_scl, "4.7k", "R0603_4.7k.1", 520, y_cursor)
            next_ticket = _append_component(records, next_ticket, r_sda, "4.7k", "R0603_4.7k.1", 570, y_cursor)
            applied_fixes.append(f"为 I2C 总线补齐 4.7kΩ 上拉电阻 ({r_scl}, {r_sda})")

        lines = [_format_log_line(r["meta"], r["payload"]) for r in records]
        esch_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    after_audit = audit_stm32_schematic(root)
    return {
        "ok": after_audit["summary"]["error_count"] == 0 and after_audit["summary"]["warning_count"] == 0,
        "snapshot_id": snap["snapshot_id"],
        "rounds_executed": rounds_executed,
        "applied_fixes": applied_fixes,
        "before_summary": before_audit["summary"],
        "after_summary": after_audit["summary"],
        "remaining_issues": after_audit["issues"],
    }


def create_stm32_project(
    target_dir: str | Path,
    project_name: str,
    mcu_name: str = "STM32F103C8T6",
    peripherals: list[str] | None = None,
) -> dict[str, Any]:
    """Create a clean, validated STM32 .eprj3 project from scratch with board_pins.h."""
    mcu_res = lookup_stm32_mcu(mcu_name)
    if not mcu_res.get("ok"):
        return mcu_res
    mcu = mcu_res["mcu"]
    spec = mcu_res["spec"]

    root = Path(target_dir).resolve() / project_name
    sch_dir = root / "sch" / f"{project_name}_Main"
    pcb_dir = root / "pcb"
    sch_dir.mkdir(parents=True, exist_ok=True)
    pcb_dir.mkdir(parents=True, exist_ok=True)

    (root / f"{project_name}.eprj3").write_text(
        json.dumps({"name": project_name, "format": "folder", "ticket": 1}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (pcb_dir / "PCB.epcb2").write_text("", encoding="utf-8")

    records: list[dict[str, Any]] = [
        {"meta": {"type": "DOCHEAD", "ticket": 1}, "payload": {"docType": "SCH_PAGE", "editVersion": "4.1.128"}},
        {"meta": {"type": "META", "ticket": 2, "id": "META"}, "payload": {"title": f"{project_name}_Main"}},
    ]
    t = 3
    t = _append_component(records, t, "U1", mcu, f"{mcu}.1", 500, 500)
    t = _append_component(records, t, "Y1", "8MHz", "XTAL_8MHz.1", 350, 500)
    for net in ("3V3", "GND", "NRST", "BOOT0", "SWDIO", "SWCLK"):
        t = _append_netlabel(records, t, net)

    # Decoupling + BOOT0/NRST passives
    for i in range(spec["min_decoupling_caps"]):
        t = _append_component(records, t, f"C{i+1}", "100nF", "C0603_100nF.1", 250 + i * 40, 620)
    t = _append_component(records, t, f"C{spec['min_decoupling_caps']+1}", "100nF", "C0603_100nF.1", 400, 620)
    t = _append_component(records, t, "R1", "10k", "R0603_10k.1", 450, 620)

    if spec.get("requires_vcap"):
        t = _append_component(records, t, "C_VCAP1", "2.2uF", "C0603_2.2uF.1", 300, 660)
        t = _append_component(records, t, "C_VCAP2", "2.2uF", "C0603_2.2uF.1", 340, 660)
        t = _append_netlabel(records, t, "VCAP_1")
        t = _append_netlabel(records, t, "VCAP_2")

    alloc_res = allocate_stm32_pins(mcu, used_pins=[], requested_peripherals=peripherals or [])
    if not alloc_res.get("ok"):
        return alloc_res

    for req_name, info in alloc_res["allocations"].items():
        if info["type"] == "peripheral":
            bus = info["bus"]
            for role in info["pins"]:
                t = _append_netlabel(records, t, f"{bus}_{role}")
            if bus.startswith("I2C"):
                t = _append_component(records, t, f"R_{bus}_SCL", "4.7k", "R0603_4.7k.1", 600, 620)
                t = _append_component(records, t, f"R_{bus}_SDA", "4.7k", "R0603_4.7k.1", 640, 620)
        else:
            t = _append_netlabel(records, t, req_name.upper())

    esch_file = sch_dir / "Sheet1.esch2"
    esch_file.write_text(
        "\n".join(_format_log_line(r["meta"], r["payload"]) for r in records) + "\n",
        encoding="utf-8",
    )

    audit = audit_stm32_schematic(root)
    header_res = generate_board_pins_header(
        root,
        mcu_name=mcu,
        pin_allocations=alloc_res["allocations"],
        output_path=root / "firmware" / "board_pins.h",
    )

    return {
        "ok": audit["summary"]["error_count"] == 0 and audit["summary"]["warning_count"] == 0 and header_res["ok"],
        "project_dir": str(root),
        "mcu": mcu,
        "allocations": alloc_res["allocations"],
        "audit_summary": audit["summary"],
        "board_pins_header": header_res["output_path"],
    }
