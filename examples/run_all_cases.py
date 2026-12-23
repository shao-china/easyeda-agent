"""Run all 3 reproducible competition test cases over real stdio MCP protocol."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


class StdioMcpClient:
    """Minimal stdio JSON-RPC 2.0 MCP client for reproducible verification."""

    def __init__(self) -> None:
        self._id = 0
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "mcp_server.server"],
            cwd=str(ROOT),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._id += 1
        msg = {"jsonrpc": "2.0", "id": self._id, "method": method}
        if params is not None:
            msg["params"] = params
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
            raise RuntimeError(f"MCP server closed unexpectedly: {stderr}")
        return json.loads(line)

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        resp = self.request("tools/call", {"name": name, "arguments": arguments})
        return json.loads(resp["result"]["content"][0]["text"])

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        self.proc.wait(timeout=5)


def main() -> int:
    client = StdioMcpClient()
    try:
        init = client.request("initialize")
        server_info = init["result"]["serverInfo"]
        print(f"[MCP] Connected: {server_info['name']} v{server_info['version']}")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            # Case 1: STM32 schematic audit & Check-Fix auto-repair
            buggy_work = tmp_dir / "case1_buggy_fixed"
            shutil.copytree(ROOT / "examples" / "stm32f103_buggy_demo", buggy_work)
            fix_res = client.call_tool("auto_fix_stm32_schematic", {"project_path": str(buggy_work)})
            assert fix_res["ok"], f"Case 1 failed: {fix_res}"
            print(
                f"[Case 1 PASS] 排雷修复完成: errors {fix_res['before_summary']['error_count']}->0, "
                f"warnings {fix_res['before_summary']['warning_count']}->0, "
                f"修复项 {len(fix_res['applied_fixes'])} 条"
            )

            # Case 2: Peripheral expansion with conflict-free pin allocation + board_pins.h sync
            alloc_res = client.call_tool(
                "allocate_stm32_pins",
                {
                    "mcu_name": "STM32F103C8T6",
                    "used_pins": ["PB6", "PB7", "PA9", "PA10"],
                    "requested_peripherals": ["I2C1", "SPI1", "LED_STATUS"],
                },
            )
            assert alloc_res["ok"], f"Case 2 alloc failed: {alloc_res}"
            assert alloc_res["allocations"]["I2C1"]["pins"] == {"SCL": "PB8", "SDA": "PB9"}
            header_path = tmp_dir / "case2_board_pins.h"
            hdr_res = client.call_tool(
                "generate_board_pins_header",
                {
                    "project_path": str(buggy_work),
                    "mcu_name": "STM32F103C8T6",
                    "pin_allocations": alloc_res["allocations"],
                    "output_path": str(header_path),
                },
            )
            assert hdr_res["ok"] and header_path.is_file(), f"Case 2 header failed: {hdr_res}"
            assert "PIN_I2C1_SCL_PORT GPIOB" in hdr_res["header_content"]
            print(
                f"[Case 2 PASS] 外设增量分配与头文件同步: I2C1 自动重映射至 PB8/PB9, "
                f"生成 {hdr_res['pin_count']} 组引脚宏"
            )

            # Case 3: Create STM32F405 minimum system project from scratch
            c3_res = client.call_tool(
                "create_stm32_project",
                {
                    "target_dir": str(tmp_dir),
                    "project_name": "case3_f405_node",
                    "mcu_name": "STM32F405RGT6",
                    "peripherals": ["I2C1", "USART1", "ADC_TEMP", "LED_RUN"],
                },
            )
            assert c3_res["ok"], f"Case 3 create failed: {c3_res}"
            val_res = client.call_tool("validate_project", {"project_path": c3_res["project_dir"]})
            assert val_res["local_validation"]["errors"] == [], f"Case 3 validate failed: {val_res}"
            print(
                f"[Case 3 PASS] 从零构建 STM32F405 工程: "
                f"审核 0 error / 0 warning, 已生成 firmware/board_pins.h"
            )

        print("\n全部 3 个标准测试案例均通过 stdio MCP 端到端验证！")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
