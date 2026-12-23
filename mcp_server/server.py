"""Zero-dependency stdio MCP server for EasyEDA STM32 Hardware Assistant."""

from __future__ import annotations

import json
import sys
from typing import Any

from mcp_server.cli_bridge import (
    check_environment,
    invoke_script,
    list_sessions,
    open_project,
    validate_project,
)
from mcp_server.eprj3_parser import inspect_eprj3_project
from mcp_server.pinout_codegen import generate_board_pins_header
from mcp_server.schematic_editor import update_component_attr
from mcp_server.schematic_fixer import auto_fix_stm32_schematic, create_stm32_project
from mcp_server.snapshot_manager import (
    backup_snapshot,
    list_snapshots,
    rollback_snapshot,
)
from mcp_server.stm32_analyzer import allocate_stm32_pins, audit_stm32_schematic
from mcp_server.stm32_db import lookup_stm32_mcu

SERVER_INFO = {
    "name": "easyeda-stm32",
    "version": "0.4.0",
}

TOOLS = [
    {
        "name": "check_environment",
        "description": "检测 Python 环境、嘉立创EDA专业版 CLI (easyeda-pro) 路径及本地编辑器连接状态。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "inspect_eprj3",
        "description": "解析嘉立创EDA专业版 .eprj3 工程目录，返回工程索引、原理图/PCB 文件列表、器件与网络摘要。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {
                    "type": "string",
                    "description": ".eprj3 工程文件夹路径或 .eprj3 索引文件路径",
                }
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "backup_snapshot",
        "description": "在修改 .eprj3 工程前创建安全快照备份，返回 snapshot_id。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
                "label": {"type": "string", "description": "快照标签（可选）"},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_snapshots",
        "description": "列出指定 .eprj3 工程的所有历史快照。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "rollback_snapshot",
        "description": "将 .eprj3 工程回滚到指定的 snapshot_id 状态。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
                "snapshot_id": {"type": "string", "description": "要恢复的快照 ID"},
            },
            "required": ["project_path", "snapshot_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "update_component_attr",
        "description": "安全修改原理图中已放置元件的属性（如 Value/Footprint/Designator），自动创建快照并返回 Diff。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
                "designator_or_id": {"type": "string", "description": "元件位号（如 D1、U1）或元件 ID"},
                "key": {"type": "string", "description": "属性名（如 Value、Footprint）"},
                "new_value": {"type": "string", "description": "新属性值"},
                "sheet_name": {"type": "string", "description": "目标图页名（可选，默认第一页）"},
            },
            "required": ["project_path", "designator_or_id", "key", "new_value"],
            "additionalProperties": False,
        },
    },
    {
        "name": "validate_project",
        "description": "校验 .eprj3 工程结构完整性（结合本地解析器与 lceda-pro format validate）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cli_session_action",
        "description": "通过 lceda-pro CLI 管理编辑器会话（open / session_list / invoke）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["open", "session_list", "invoke"],
                    "description": "CLI 会话动作",
                },
                "project_path": {"type": "string", "description": "action=open 时的工程路径"},
                "session_id": {"type": "string", "description": "action=invoke 时的会话 ID"},
                "script_code": {"type": "string", "description": "action=invoke 时执行的 JS 代码"},
            },
            "required": ["action"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lookup_stm32_mcu",
        "description": "查询内置 STM32 型号（STM32F103C8T6/F405RGT6/G030F6P6）的引脚复用、保留引脚、FT 5V 耐压与最小系统规范。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "MCU 型号，如 STM32F103C8T6"}
            },
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_stm32_schematic",
        "description": "对 .eprj3 工程执行 STM32 专项硬件规则审查（供电、去耦电容、BOOT0、NRST、SWD、I2C 上拉及引脚冲突）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
                "pin_mappings": {
                    "type": "object",
                    "description": "可选的显式引脚映射（如 {\"PA13\": \"LED1\"}）用于冲突核查",
                    "additionalProperties": {"type": "string"},
                },
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "allocate_stm32_pins",
        "description": "为 STM32 工程智能分配无冲突的外设总线（I2C/USART/SPI/ADC）与 GPIO 引脚。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "mcu_name": {"type": "string", "description": "目标 STM32 型号"},
                "used_pins": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "已被占用的引脚列表（如 [\"PA9\", \"PA10\"]）",
                },
                "requested_peripherals": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "待分配的外设或 GPIO 名称列表（如 [\"I2C1\", \"SPI1\", \"LED_STATUS\"]）",
                },
            },
            "required": ["mcu_name", "requested_peripherals"],
            "additionalProperties": False,
        },
    },
    {
        "name": "auto_fix_stm32_schematic",
        "description": "执行 Check-Fix 自愈闭环：自动备份快照，补齐缺失的去耦电容、BOOT0下拉、NRST、SWD、I2C上拉等并复检至通过。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
                "max_rounds": {"type": "integer", "description": "最大修复复检轮数（默认 2）"},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_board_pins_header",
        "description": "根据 .eprj3 原理图网表与 STM32 引脚分配结果，同步生成固件引脚头文件 board_pins.h。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project_path": {"type": "string", "description": ".eprj3 工程路径"},
                "mcu_name": {"type": "string", "description": "STM32 型号（可选，自动识别）"},
                "pin_allocations": {
                    "type": "object",
                    "description": "allocate_stm32_pins 返回的 allocations 对象（可选）",
                },
                "output_path": {"type": "string", "description": "输出 .h 文件路径（可选）"},
            },
            "required": ["project_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_stm32_project",
        "description": "从零创建一个通过 STM32 最小系统审查的 .eprj3 工程，并同步生成 firmware/board_pins.h。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target_dir": {"type": "string", "description": "父目录路径"},
                "project_name": {"type": "string", "description": "工程名称"},
                "mcu_name": {"type": "string", "description": "目标 STM32 型号（默认 STM32F103C8T6）"},
                "peripherals": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "需要集成的外设列表（如 [\"I2C1\", \"USART1\", \"LED_STATUS\"]）",
                },
            },
            "required": ["target_dir", "project_name"],
            "additionalProperties": False,
        },
    },
]


def _handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "check_environment":
        data = check_environment()
    elif name == "inspect_eprj3":
        data = inspect_eprj3_project(arguments.get("project_path", "")).to_dict()
    elif name == "backup_snapshot":
        data = backup_snapshot(
            arguments.get("project_path", ""),
            arguments.get("label", "manual"),
        )
    elif name == "list_snapshots":
        data = list_snapshots(arguments.get("project_path", ""))
    elif name == "rollback_snapshot":
        data = rollback_snapshot(
            arguments.get("project_path", ""),
            arguments.get("snapshot_id", ""),
        )
    elif name == "update_component_attr":
        data = update_component_attr(
            arguments.get("project_path", ""),
            arguments.get("designator_or_id", ""),
            arguments.get("key", ""),
            arguments.get("new_value", ""),
            arguments.get("sheet_name"),
        )
    elif name == "validate_project":
        data = validate_project(arguments.get("project_path", ""))
    elif name == "cli_session_action":
        action = arguments.get("action")
        if action == "open":
            data = open_project(arguments.get("project_path", ""))
        elif action == "session_list":
            data = list_sessions()
        elif action == "invoke":
            data = invoke_script(
                arguments.get("session_id", ""),
                arguments.get("script_code", ""),
            )
        else:
            data = {"ok": False, "error": f"Unknown cli_session_action: {action}"}
    elif name == "lookup_stm32_mcu":
        data = lookup_stm32_mcu(arguments.get("query", ""))
    elif name == "audit_stm32_schematic":
        data = audit_stm32_schematic(
            arguments.get("project_path", ""),
            arguments.get("pin_mappings"),
        )
    elif name == "allocate_stm32_pins":
        data = allocate_stm32_pins(
            arguments.get("mcu_name", ""),
            arguments.get("used_pins"),
            arguments.get("requested_peripherals"),
        )
    elif name == "auto_fix_stm32_schematic":
        data = auto_fix_stm32_schematic(
            arguments.get("project_path", ""),
            arguments.get("max_rounds", 2),
        )
    elif name == "generate_board_pins_header":
        data = generate_board_pins_header(
            arguments.get("project_path", ""),
            arguments.get("mcu_name"),
            arguments.get("pin_allocations"),
            arguments.get("output_path"),
        )
    elif name == "create_stm32_project":
        data = create_stm32_project(
            arguments.get("target_dir", ""),
            arguments.get("project_name", ""),
            arguments.get("mcu_name", "STM32F103C8T6"),
            arguments.get("peripherals"),
        )
    else:
        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
        }

    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(data, ensure_ascii=False, indent=2),
            }
        ]
    }


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP request."""
    req_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    # Notifications have no id and require no response
    if req_id is None:
        return None

    if method == "initialize":
        result = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = _handle_tool_call(
            params.get("name", ""),
            params.get("arguments") or {},
        )
    else:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def main() -> None:
    """Run stdio JSON-RPC loop."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue

        resp = handle_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
