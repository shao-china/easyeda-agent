"""Phase 1 tests: snapshot backup/rollback, safe schematic edit + diff, and validation."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from mcp_server.eprj3_parser import inspect_eprj3_project
from mcp_server.server import handle_message

ROOT = Path(__file__).resolve().parent.parent
REAL_SAMPLE = ROOT / "examples" / "示例工程_快速入门_copy"


def _call_tool(name: str, arguments: dict) -> dict:
    resp = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 100,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    return json.loads(resp["result"]["content"][0]["text"])


class Phase1Tests(unittest.TestCase):
    def test_phase1_tools_registered(self) -> None:
        resp = handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = {t["name"] for t in resp["result"]["tools"]}
        for expected in (
            "backup_snapshot",
            "list_snapshots",
            "rollback_snapshot",
            "update_component_attr",
            "validate_project",
            "cli_session_action",
        ):
            self.assertIn(expected, names)

    def test_real_project_edit_snapshot_and_rollback(self) -> None:
        if not REAL_SAMPLE.exists():
            self.skipTest("Real sample project not present")

        with tempfile.TemporaryDirectory() as tmp:
            work_proj = Path(tmp) / "proj_copy"
            shutil.copytree(REAL_SAMPLE, work_proj)

            # 1. Edit D1 Value -> creates automatic pre-edit snapshot
            edit_res = _call_tool(
                "update_component_attr",
                {
                    "project_path": str(work_proj),
                    "designator_or_id": "D1",
                    "key": "Value",
                    "new_value": "1N4148WS_TEST",
                },
            )
            self.assertTrue(edit_res["ok"], edit_res)
            self.assertEqual(edit_res["diff"]["new_value"], "1N4148WS_TEST")
            snap_id = edit_res["snapshot_id"]

            # 2. Verify updated value is readable with 0 errors
            after_edit = inspect_eprj3_project(work_proj)
            self.assertEqual(after_edit.errors, [])
            d1 = next(c for c in after_edit.components if c["designator"] == "D1")
            self.assertEqual(d1["value"], "1N4148WS_TEST")

            # 3. Verify snapshot appears in list_snapshots
            snaps = _call_tool("list_snapshots", {"project_path": str(work_proj)})
            self.assertTrue(any(s["snapshot_id"] == snap_id for s in snaps["snapshots"]))

            # 4. Rollback to pre-edit snapshot
            rb_res = _call_tool(
                "rollback_snapshot",
                {"project_path": str(work_proj), "snapshot_id": snap_id},
            )
            self.assertTrue(rb_res["ok"], rb_res)

            after_rb = inspect_eprj3_project(work_proj)
            d1_restored = next(c for c in after_rb.components if c["designator"] == "D1")
            self.assertNotEqual(d1_restored["value"], "1N4148WS_TEST")

    def test_validate_project_on_real_sample(self) -> None:
        if not REAL_SAMPLE.exists():
            self.skipTest("Real sample project not present")
        res = _call_tool("validate_project", {"project_path": str(REAL_SAMPLE)})
        self.assertEqual(res["local_validation"]["errors"], [])
        self.assertEqual(res["local_validation"]["component_count"], 58)


if __name__ == "__main__":
    unittest.main()
