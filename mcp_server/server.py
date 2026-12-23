"""Zero-dependency stdio MCP server for EasyEDA STM32 Hardware Assistant."""

from __future__ import annotations

import json
import sys
from typing import Any

from mcp_server.cli_bridge import check_environment
from mcp_server.eprj3_parser import inspect_eprj3_project

SERVER_INFO = {
    "name": "easyeda-stm32",
    "version": "0.1.0",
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
]


def _handle_tool_call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "check_environment":
        data = check_environment()
    elif name == "inspect_eprj3":
        project_path = arguments.get("project_path", "")
        data = inspect_eprj3_project(project_path).to_dict()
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
