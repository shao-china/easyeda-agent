"""Phase 2 tests: STM32 MCU DB, schematic rule auditor, and pin allocator."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from mcp_server.server import handle_message

ROOT = Path(__file__).resolve().parent.parent
BUGGY_DEMO = ROOT / "examples" / "stm32f103_buggy_demo"


def _call_tool(name: str, arguments: dict) -> dict:
    resp = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 200,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    return json.loads(resp["result"]["content"][0]["text"])


class Phase2Tests(unittest.TestCase):
    def test_lookup_stm32_mcu(self) -> None:
        res = _call_tool("lookup_stm32_mcu", {"query": "STM32F103C8T6"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["spec"]["package"], "LQFP48")
        self.assertEqual(res["spec"]["min_decoupling_caps"], 3)

        f4_res = _call_tool("lookup_stm32_mcu", {"query": "STM32F405"})
        self.assertTrue(f4_res["ok"])
        self.assertTrue(f4_res["spec"]["requires_vcap"])

    def test_audit_stm32_buggy_demo_detects_pitfalls(self) -> None:
        res = _call_tool(
            "audit_stm32_schematic",
            {
                "project_path": str(BUGGY_DEMO),
                "pin_mappings": {"PA13": "LED_RED", "PC13": "MOTOR_EN"},
            },
        )
        self.assertTrue(res["ok"])
        codes = {issue["code"] for issue in res["issues"]}
        self.assertIn("INSUFFICIENT_DECOUPLING_CAPS", codes)
        self.assertIn("BOOT0_UNCONNECTED", codes)
        self.assertIn("MISSING_NRST_NET", codes)
        self.assertIn("MISSING_SWD_DEBUG", codes)
        self.assertIn("I2C_MISSING_PULLUP", codes)
        self.assertIn("RESERVED_PIN_CONFLICT", codes)
        self.assertIn("LOW_DRIVE_PIN_WARNING", codes)

    def test_allocate_stm32_pins_avoids_conflicts(self) -> None:
        res = _call_tool(
            "allocate_stm32_pins",
            {
                "mcu_name": "STM32F103C8T6",
                "used_pins": ["PB6", "PB7", "PA9", "PA10"],
                "requested_peripherals": ["I2C1", "SPI1", "ADC_VBAT", "LED_STATUS"],
            },
        )
        self.assertTrue(res["ok"], res)
        alloc = res["allocations"]
        # PB6/PB7 are occupied, so I2C1 should automatically remap to PB8/PB9
        self.assertEqual(alloc["I2C1"]["pins"], {"SCL": "PB8", "SDA": "PB9"})
        # SPI1 uses PA4~PA7
        self.assertEqual(alloc["SPI1"]["pins"]["SCK"], "PA5")
        # ADC_VBAT should pick an unoccupied ADC pin (not PA4~PA7)
        self.assertNotIn(alloc["ADC_VBAT"]["pin"], {"PA4", "PA5", "PA6", "PA7"})
        # LED_STATUS should not take reserved PA13/PA14 or low-drive PC13 when PA/PB free
        self.assertNotIn(alloc["LED_STATUS"]["pin"], {"PA13", "PA14", "PC13"})


if __name__ == "__main__":
    unittest.main()
