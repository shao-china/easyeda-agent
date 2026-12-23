"""Phase 0 smoke tests for easyeda-stm32-agent."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from mcp_server.server import handle_message

ROOT = Path(__file__).resolve().parent.parent


class Phase0SmokeTests(unittest.TestCase):
    def test_manifests_are_valid_json(self) -> None:
        plugin = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
        mcp_cfg = json.loads((ROOT / "mcp_config.json").read_text(encoding="utf-8"))
        self.assertEqual(plugin["name"], "easyeda-stm32-agent")
        self.assertIn("easyeda-stm32", mcp_cfg["mcpServers"])

    def test_mcp_initialize_and_tools_list(self) -> None:
        init_resp = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertIsNotNone(init_resp)
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "easyeda-stm32")

        list_resp = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        tool_names = [t["name"] for t in list_resp["result"]["tools"]]
        self.assertIn("check_environment", tool_names)
        self.assertIn("inspect_eprj3", tool_names)

    def test_inspect_eprj3_parses_sample_project(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "demo_stm32"
            sch_dir = proj / "sch" / "Main"
            pcb_dir = proj / "pcb"
            sch_dir.mkdir(parents=True)
            pcb_dir.mkdir(parents=True)

            (proj / "demo_stm32.eprj3").write_text('{"version":3}', encoding="utf-8")
            (pcb_dir / "Board.epcb2").write_text("", encoding="utf-8")
            (sch_dir / "Sheet1.esch2").write_text(
                '\n'.join(
                    [
                        '{"type":"COMPONENT","id":"c1","ticket":1}||{"partId":"STM32.1","x":100,"y":200,"attrs":{}}|',
                        '{"type":"ATTR","id":"a1","ticket":2}||{"parentId":"c1","key":"Designator","value":"U1"}|',
                        '{"type":"ATTR","id":"a2","ticket":3}||{"parentId":"c1","key":"Value","value":"STM32F103C8T6"}|',
                        '{"type":"ATTR","id":"a3","ticket":4}||{"parentId":"n1","key":"Net","value":"3V3"}|',
                    ]
                )
                + "\n",
                encoding="utf-8",
            )

            resp = handle_message(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "inspect_eprj3",
                        "arguments": {"project_path": str(proj)},
                    },
                }
            )
            payload = json.loads(resp["result"]["content"][0]["text"])
            self.assertEqual(payload["errors"], [])
            self.assertEqual(len(payload["components"]), 1)
            self.assertEqual(payload["components"][0]["value"], "STM32F103C8T6")
            self.assertEqual(payload["nets"], ["3V3"])
            self.assertEqual(payload["pcb_files"], [str(Path("pcb") / "Board.epcb2")])


if __name__ == "__main__":
    unittest.main()
