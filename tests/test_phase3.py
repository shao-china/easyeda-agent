"""Phase 3 tests: Check-Fix auto-repair loop, board_pins.h codegen, and create_stm32_project."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from mcp_server.server import handle_message

ROOT = Path(__file__).resolve().parent.parent
BUGGY_DEMO = ROOT / "examples" / "stm32f103_buggy_demo"


def _call_tool(name: str, arguments: dict) -> dict:
    resp = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 300,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    return json.loads(resp["result"]["content"][0]["text"])


class Phase3Tests(unittest.TestCase):
    def test_auto_fix_loop_repairs_buggy_demo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_proj = Path(tmp) / "buggy_copy"
            shutil.copytree(BUGGY_DEMO, work_proj)

            fix_res = _call_tool("auto_fix_stm32_schematic", {"project_path": str(work_proj)})
            self.assertTrue(fix_res["ok"], fix_res)
            self.assertGreater(fix_res["before_summary"]["error_count"], 0)
            self.assertEqual(fix_res["after_summary"]["error_count"], 0)
            self.assertEqual(fix_res["after_summary"]["warning_count"], 0)
            self.assertGreaterEqual(len(fix_res["applied_fixes"]), 4)

    def test_create_stm32_project_and_sync_board_pins_header(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = _call_tool(
                "create_stm32_project",
                {
                    "target_dir": tmp,
                    "project_name": "stm32_sensor_node",
                    "mcu_name": "STM32F405RGT6",
                    "peripherals": ["I2C1", "USART1", "LED_STATUS"],
                },
            )
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["audit_summary"]["error_count"], 0)
            self.assertEqual(res["audit_summary"]["warning_count"], 0)

            header_path = Path(res["board_pins_header"])
            self.assertTrue(header_path.is_file())
            header_text = header_path.read_text(encoding="utf-8")
            self.assertIn('#define BOARD_MCU_NAME "STM32F405RGT6"', header_text)
            self.assertIn("#define BOARD_HAS_I2C 1", header_text)
            self.assertIn("#define BOARD_HAS_SWD 1", header_text)
            self.assertIn("#define PIN_I2C1_SCL_PORT GPIOB", header_text)
            self.assertIn("#define PIN_LED_STATUS_PORT GPIO", header_text)


if __name__ == "__main__":
    unittest.main()
