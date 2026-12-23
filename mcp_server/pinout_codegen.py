"""Generate STM32 firmware board_pins.h synchronized with .eprj3 schematic & pin allocations."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from mcp_server.eprj3_parser import inspect_eprj3_project
from mcp_server.stm32_analyzer import _find_stm32_components
from mcp_server.stm32_db import lookup_stm32_mcu

_PIN_RE = re.compile(r"^(P[A-H])(\d{1,2})$", re.IGNORECASE)


def _sanitize_c_ident(name: str) -> str:
    ident = re.sub(r"[^A-Za-z0-9_]+", "_", name.strip().upper())
    if ident and ident[0].isdigit():
        ident = f"SIG_{ident}"
    return ident or "SIGNAL"


def _flatten_allocations(allocations: dict[str, Any] | None) -> dict[str, str]:
    """Convert allocate_stm32_pins output into {signal_name: pin_name}."""
    flat: dict[str, str] = {}
    if not allocations:
        return flat
    for name, info in allocations.items():
        if isinstance(info, str):
            flat[name] = info.upper()
            continue
        if not isinstance(info, dict):
            continue
        if "pin" in info:
            flat[name] = str(info["pin"]).upper()
        elif "pins" in info and isinstance(info["pins"], dict):
            bus = str(info.get("bus") or name).upper()
            for role, pin in info["pins"].items():
                flat[f"{bus}_{role.upper()}"] = str(pin).upper()
    return flat


def generate_board_pins_header(
    project_path: str | Path,
    mcu_name: str | None = None,
    pin_allocations: dict[str, Any] | None = None,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Generate a C header (board_pins.h) synchronized with the .eprj3 schematic."""
    summary = inspect_eprj3_project(project_path)
    if summary.errors:
        return {"ok": False, "errors": summary.errors}

    resolved_mcu = mcu_name
    if not resolved_mcu:
        stm32_comps = _find_stm32_components(summary.components)
        if stm32_comps:
            raw = str(stm32_comps[0].get("value") or stm32_comps[0].get("part_id") or "")
            res = lookup_stm32_mcu(raw)
            if res.get("ok"):
                resolved_mcu = res["mcu"]

    if not resolved_mcu:
        resolved_mcu = "STM32F103C8T6"

    mcu_res = lookup_stm32_mcu(resolved_mcu)
    if not mcu_res.get("ok"):
        return mcu_res
    mcu_canonical = mcu_res["mcu"]
    spec = mcu_res["spec"]

    signal_to_pin = _flatten_allocations(pin_allocations)
    # Always include SWD pins if SWDIO/SWCLK nets exist in schematic
    nets_upper = {n.upper() for n in summary.nets}
    if "SWDIO" in nets_upper and "SWDIO" not in signal_to_pin:
        signal_to_pin["SWDIO"] = spec["peripherals"]["SWD"][0]["SWDIO"]
    if "SWCLK" in nets_upper and "SWCLK" not in signal_to_pin:
        signal_to_pin["SWCLK"] = spec["peripherals"]["SWD"][0]["SWCLK"]

    lines = [
        "/**",
        f" * @file board_pins.h",
        f" * @brief Auto-generated STM32 pinout header synced from .eprj3 schematic",
        f" * @mcu {mcu_canonical} ({spec['package']})",
        " */",
        "",
        "#ifndef BOARD_PINS_H",
        "#define BOARD_PINS_H",
        "",
        f'#define BOARD_MCU_NAME "{mcu_canonical}"',
        f'#define BOARD_MCU_FAMILY "{spec["family"]}"',
        f"#define BOARD_VDD_MV {int(spec['nominal_vdd'] * 1000)}",
        "",
        "/* Schematic detected feature flags */",
        f"#define BOARD_HAS_SWD {1 if ('SWDIO' in nets_upper and 'SWCLK' in nets_upper) else 0}",
        f"#define BOARD_HAS_I2C {1 if any('SCL' in n or 'I2C' in n for n in nets_upper) else 0}",
        f"#define BOARD_HAS_UART {1 if any('TX' in n or 'UART' in n or 'USART' in n for n in nets_upper) else 0}",
        f"#define BOARD_HAS_SPI {1 if any('SCK' in n or 'SPI' in n for n in nets_upper) else 0}",
        "",
        "/* Signal-to-GPIO pin mappings */",
    ]

    pin_count = 0
    for sig, pin in sorted(signal_to_pin.items()):
        m = _PIN_RE.match(pin.strip())
        if not m:
            continue
        port_letter = m.group(1).upper()[1]
        pin_num = m.group(2)
        ident = _sanitize_c_ident(sig)
        lines.append(f"#define PIN_{ident}_PORT GPIO{port_letter}")
        lines.append(f"#define PIN_{ident}_PIN  GPIO_PIN_{pin_num}")
        lines.append(f'#define PIN_{ident}_NAME "{pin.upper()}"')
        pin_count += 1

    lines.extend(["", "#endif /* BOARD_PINS_H */", ""])
    header_content = "\n".join(lines)

    written_path: str | None = None
    if output_path is not None:
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(header_content, encoding="utf-8")
        written_path = str(out.resolve())

    return {
        "ok": True,
        "mcu": mcu_canonical,
        "pin_count": pin_count,
        "output_path": written_path,
        "header_content": header_content,
    }
