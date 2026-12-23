# EasyEDA STM32 Agent (`easyeda-stm32-agent`)

面向 **嘉立创EDA专业版（V4.1.70+ / `.eprj3` / `easyeda-pro` CLI）** 的 **STM32 嵌入式硬件开发 AI 助手**，以标准 **MCP Server + Agent Skill + Antigravity Plugin** 形态交付，实现从需求理解、工程读取与安全修改、STM32 引脚与最小系统校验到 `board_pins.h` 软硬同步的工程闭环。

## 目录结构

```text
easyeda-stm32-agent/
├── plugin.json                     # Antigravity 插件清单
├── mcp_config.json                 # MCP 服务配置 (stdio)
├── skills/
│   └── stm32-hardware-design/
│       └── SKILL.md                # STM32 硬件设计与审查工作流 Skill
├── mcp_server/                     # 零外部依赖 Python 3.12 MCP Server
│   ├── server.py                   # stdio JSON-RPC 2.0 MCP 入口
│   ├── cli_bridge.py               # 嘉立创EDA专业版 CLI 桥接
│   └── eprj3_parser.py             # .eprj3 / .esch2 纯文本工程解析器
├── tests/                          # 自动化测试与复现脚本
├── ACCEPTANCE.md                   # 目标验收表
└── README.md                       # 本说明文档
```

## 环境要求

* **嘉立创EDA专业版**：V4.1.70 及以上（已验证 V4.1.128）
* **Python**：3.10+（推荐 3.12，零第三方依赖即可运行 MCP Server）

## 快速验证（阶段 0）

在 `easyeda-stm32-agent` 目录下运行：

```powershell
python -m unittest discover -s tests -v
```

## 开发路线图

* [x] **阶段 0**：环境对齐、Antigravity 插件骨架与 `.eprj3` 解析 / CLI 探测原型
* [x] **阶段 1**：最小闭环 MVP（工程快照备份/回滚、基础原理图安全修改与 CLI 校验）
* [x] **阶段 2**：STM32 领域核心（F103/F405/G030 引脚规则库、最小系统审查、无冲突引脚分配）
* [x] **阶段 3**：Check-Fix 自愈闭环与 `board_pins.h` 软硬协同生成
* [ ] **阶段 4**：3 个标准可复现测试案例、演示视频与最终交付
