"""STM32 hardware rule auditor and conflict-free peripheral pin allocator."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from mcp_server.eprj3_parser import inspect_eprj3_project
from mcp_server.stm32_db import STM32_MCUS, lookup_stm32_mcu

_DECOUPLING_RE = re.compile(r"(100n|0\.1u|104|4\.7u|10u|1u)", re.IGNORECASE)
_I2C_PULLUP_RE = re.compile(r"(2\.2k|3\.3k|4\.7k|4k7|10k)", re.IGNORECASE)
_CRYSTAL_RE = re.compile(r"(8m|12m|16m|25m|32\.768k|xtal|osc)", re.IGNORECASE)


def _find_stm32_components(components: list[dict[str, Any]]) -> list[dict[str, Any]]:
    matched: list[dict[str, Any]] = []
    for comp in components:
        text = " ".join(
            str(comp.get(k) or "") for k in ("value", "part_id", "designator")
        ).upper()
        if "STM32" in text:
            matched.append(comp)
    return matched


def audit_stm32_schematic(
    project_path: str | Path,
    pin_mappings: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Audit an .eprj3 STM32 schematic for common hardware design pitfalls."""
    summary = inspect_eprj3_project(project_path)
    if summary.errors:
        return {"ok": False, "errors": summary.errors}

    stm32_comps = _find_stm32_components(summary.components)
    if not stm32_comps:
        return {
            "ok": True,
            "detected_mcus": [],
            "issues": [
                {
                    "severity": "info",
                    "code": "NO_STM32_DETECTED",
                    "message": "工程中未检测到 STM32 主控器件，跳过 STM32 专项规则审查。",
                }
            ],
        }

    issues: list[dict[str, Any]] = []
    detected_mcus: list[dict[str, Any]] = []

    nets_upper = {n.upper(): n for n in summary.nets}
    caps = [
        c for c in summary.components
        if str(c.get("designator") or "").upper().startswith("C")
    ]
    resistors = [
        c for c in summary.components
        if str(c.get("designator") or "").upper().startswith("R")
    ]
    decoupling_caps = [
        c for c in caps if _DECOUPLING_RE.search(str(c.get("value") or ""))
    ]

    for comp in stm32_comps:
        raw_val = str(comp.get("value") or comp.get("part_id") or "")
        mcu_res = lookup_stm32_mcu(raw_val)
        if not mcu_res.get("ok"):
            detected_mcus.append({"designator": comp.get("designator"), "raw": raw_val, "known": False})
            continue

        mcu_name = mcu_res["mcu"]
        spec = mcu_res["spec"]
        detected_mcus.append({"designator": comp.get("designator"), "mcu": mcu_name, "known": True})

        # 1. Power net check
        if not any(k in nets_upper for k in ("3V3", "VDD", "+3V3", "VCC_3V3")):
            issues.append(
                {
                    "severity": "error",
                    "code": "MISSING_3V3_NET",
                    "message": f"{comp.get('designator')} ({mcu_name}) 未检测到 3V3/VDD 供电网络。",
                    "suggested_fix": "添加 3V3 与 GND 网络标签并连接至 MCU VDD/VSS 引脚。",
                }
            )

        # 2. Decoupling capacitor check
        min_caps = spec["min_decoupling_caps"]
        if len(decoupling_caps) < min_caps:
            issues.append(
                {
                    "severity": "warning",
                    "code": "INSUFFICIENT_DECOUPLING_CAPS",
                    "message": (
                        f"{mcu_name} 建议至少配置 {min_caps} 颗 100nF 去耦电容，"
                        f"当前仅检测到 {len(decoupling_caps)} 颗。"
                    ),
                    "suggested_fix": f"在每对 VDD/VSS 及 VDDA 引脚附近补齐至至少 {min_caps} 颗 100nF 电容。",
                }
            )

        # 3. F4 VCAP check
        if spec.get("requires_vcap"):
            has_vcap_net = any("VCAP" in n for n in nets_upper)
            has_2u2 = any("2.2U" in str(c.get("value") or "").upper() for c in caps)
            if not (has_vcap_net or has_2u2):
                issues.append(
                    {
                        "severity": "error",
                        "code": "F4_MISSING_VCAP",
                        "message": f"{mcu_name} 缺少 VCAP 稳压电容：{spec['vcap_spec']}",
                        "suggested_fix": "为 VCAP_1 / VCAP_2 添加 2.2uF 电容到 GND。",
                    }
                )

        # 4. BOOT0 pull-down check
        if "BOOT0" in nets_upper and not resistors:
            issues.append(
                {
                    "severity": "warning",
                    "code": "BOOT0_NO_PULLDOWN",
                    "message": "检测到 BOOT0 网络，但原理图中未发现下拉电阻（建议 10kΩ 到 GND）。",
                    "suggested_fix": "在 BOOT0 与 GND 之间串联/下拉一颗 10kΩ 电阻，避免启动模式不确定。",
                }
            )
        elif "BOOT0" not in nets_upper and spec["family"] != "STM32G0":
            issues.append(
                {
                    "severity": "warning",
                    "code": "BOOT0_UNCONNECTED",
                    "message": f"{mcu_name} 未检测到 BOOT0 网络标签，请确认 BOOT0 已通过 10kΩ 电阻下拉至 GND。",
                    "suggested_fix": "添加 BOOT0 网络并通过 10kΩ 下拉到 GND。",
                }
            )

        # 5. NRST check
        if not any(k in nets_upper for k in ("NRST", "RESET", "RST")):
            issues.append(
                {
                    "severity": "warning",
                    "code": "MISSING_NRST_NET",
                    "message": f"{mcu_name} 未检测到 NRST 复位网络，建议至少配置 100nF 对地电容（及复位按键）。",
                    "suggested_fix": "添加 NRST 网络并接 100nF 电容到 GND。",
                }
            )

        # 6. SWD check
        if not ("SWDIO" in nets_upper and "SWCLK" in nets_upper):
            issues.append(
                {
                    "severity": "warning",
                    "code": "MISSING_SWD_DEBUG",
                    "message": "未同时检测到 SWDIO 与 SWCLK 网络，可能无法通过 ST-Link/DAP-Link 烧录调试。",
                    "suggested_fix": f"从 {spec['peripherals']['SWD'][0]['SWDIO']}/{spec['peripherals']['SWD'][0]['SWCLK']} 引出 SWD 接口。",
                }
            )

        # 7. I2C pull-up check
        i2c_nets = [n for n in nets_upper if "SCL" in n or "SDA" in n or "I2C" in n]
        if i2c_nets:
            has_pullup = any(_I2C_PULLUP_RE.search(str(r.get("value") or "")) for r in resistors)
            if not has_pullup:
                issues.append(
                    {
                        "severity": "error",
                        "code": "I2C_MISSING_PULLUP",
                        "message": f"检测到 I2C 网络 ({', '.join(i2c_nets)})，但未发现 2.2k~10k 上拉电阻。",
                        "suggested_fix": "在 SCL 与 SDA 线上分别添加 4.7kΩ 上拉电阻至 3V3。",
                    }
                )

        # 8. Optional explicit pin mapping conflict check
        if pin_mappings:
            for pin, signal in pin_mappings.items():
                p_up = pin.upper()
                sig_up = signal.upper()
                if p_up in spec["reserved_pins"] and "SWD" not in sig_up and "OSC" not in sig_up:
                    issues.append(
                        {
                            "severity": "error",
                            "code": "RESERVED_PIN_CONFLICT",
                            "message": f"引脚 {p_up} ({spec['reserved_pins'][p_up]}) 被普通信号 '{signal}' 占用，将导致无法调试或晶振失效。",
                            "suggested_fix": f"将信号 '{signal}' 改派到空闲 GPIO。",
                        }
                    )
                if p_up in spec["low_drive_pins"] and any(k in sig_up for k in ("LED", "BUZZER", "MOTOR", "RELAY")):
                    issues.append(
                        {
                            "severity": "warning",
                            "code": "LOW_DRIVE_PIN_WARNING",
                            "message": f"引脚 {p_up} 属于 RTC 电源域低驱动引脚（最大约 3mA），不建议直接灌/拉电流驱动 '{signal}'。",
                            "suggested_fix": "仅作低电流信号或改用普通 PA/PB GPIO 驱动。",
                        }
                    )

    # 9. Optional crystal note
    has_crystal = any(_CRYSTAL_RE.search(str(c.get("value") or "")) for c in summary.components)
    if not has_crystal:
        issues.append(
            {
                "severity": "info",
                "code": "NO_EXTERNAL_CRYSTAL",
                "message": "未检测到外部晶振，若使用内部 HSI 时钟可忽略；若需高精度串口/USB 请补齐 HSE 晶振与负载电容。",
            }
        )

    return {
        "ok": True,
        "detected_mcus": detected_mcus,
        "summary": {
            "component_count": len(summary.components),
            "net_count": len(summary.nets),
            "decoupling_cap_count": len(decoupling_caps),
            "error_count": sum(1 for i in issues if i["severity"] == "error"),
            "warning_count": sum(1 for i in issues if i["severity"] == "warning"),
        },
        "issues": issues,
    }


def allocate_stm32_pins(
    mcu_name: str,
    used_pins: list[str] | None = None,
    requested_peripherals: list[str] | None = None,
) -> dict[str, Any]:
    """Allocate conflict-free STM32 pins for requested peripherals and GPIOs."""
    mcu_res = lookup_stm32_mcu(mcu_name)
    if not mcu_res.get("ok"):
        return mcu_res

    spec = mcu_res["spec"]
    occupied = {p.strip().upper() for p in (used_pins or []) if p.strip()}
    # Protect reserved debug/oscillator pins by default
    occupied.update(spec["reserved_pins"].keys())

    allocations: dict[str, Any] = {}
    warnings: list[str] = []

    for req in requested_peripherals or []:
        req_key = req.strip().upper()

        # 1. Fixed peripheral bus match (I2C1, USART1, SPI1, etc.)
        if req_key in spec["peripherals"]:
            chosen = None
            for candidate in spec["peripherals"][req_key]:
                if not any(pin in occupied for pin in candidate.values()):
                    chosen = candidate
                    break
            if chosen is None:
                return {
                    "ok": False,
                    "error": f"外设 {req_key} 的所有可选引脚组均与已占用引脚冲突。",
                    "occupied_pins": sorted(occupied),
                }
            occupied.update(chosen.values())
            allocations[req] = {"type": "peripheral", "bus": req_key, "pins": chosen}
            continue

        # 2. ADC channel request
        if req_key.startswith("ADC"):
            adc_pin = next((p for p in spec["adc_pins"] if p not in occupied), None)
            if not adc_pin:
                return {"ok": False, "error": f"没有可用的 ADC 引脚供 {req} 分配。"}
            occupied.add(adc_pin)
            allocations[req] = {"type": "adc", "pin": adc_pin}
            continue

        # 3. Generic GPIO / LED / KEY / CS
        pool = [p for p in spec["gpio_pool"] if p not in occupied]
        # Prefer non-low-drive pins first
        preferred = [p for p in pool if p not in spec["low_drive_pins"]]
        chosen_pin = preferred[0] if preferred else (pool[0] if pool else None)
        if not chosen_pin:
            return {"ok": False, "error": f"没有空闲 GPIO 引脚可分配给 {req}。"}
        if chosen_pin in spec["low_drive_pins"]:
            warnings.append(f"{req} 分配到了低驱动引脚 {chosen_pin}，请注意驱动电流限制。")
        occupied.add(chosen_pin)
        allocations[req] = {"type": "gpio", "pin": chosen_pin}

    return {
        "ok": True,
        "mcu": mcu_res["mcu"],
        "allocations": allocations,
        "warnings": warnings,
        "remaining_free_gpios": [p for p in spec["gpio_pool"] if p not in occupied],
    }
