# EasyEDA STM32 Agent (`easyeda-stm32-agent`)

面向 **嘉立创EDA专业版（V4.1.70+ / `.eprj3` / `lceda-pro` CLI）** 的 **STM32 嵌入式硬件开发 AI 助手**，以标准 **MCP Server + Agent Skill + Antigravity Plugin** 形态交付，实现从需求理解、工程读取与安全修改、STM32 最小系统与引脚冲突审查、Check-Fix 自愈闭环到 `board_pins.h` 软硬同步的完整工程闭环。

## 核心特性

* **零外部依赖标准 MCP Server**：基于 Python 3.10+ 标准库实现的 `stdio` JSON-RPC 2.0 服务端，无需繁琐依赖安装即可在 Antigravity、Cursor、Claude Code 或命令行脚本中复现。
* **安全护栏与一键回滚**：所有原理图修改与自动修复前自动创建 `.easyeda-agent-snapshots/` 快照，支持 `rollback_snapshot` 一键回滚与精确 Diff 输出。
* **STM32 领域规则引擎**：内置 `STM32F103C8T6`、`STM32F405RGT6`、`STM32G030F6P6` 引脚复用、保留调试口（SWD）、低驱动引脚（`PC13~PC15`）及最小系统规则库。
* **Check-Fix 自愈闭环 & 软硬协同**：自动诊断并修复去耦电容不足、F4 `VCAP` 缺失、BOOT0 未下拉、NRST/SWD 缺失、I2C 缺上拉等常见硬件坑，并同步生成 `board_pins.h`。

## 目录结构

```text
easyeda-stm32-agent/
├── plugin.json                     # Antigravity 插件清单
├── mcp_config.json                 # MCP 服务配置 (stdio)
├── skills/
│   └── stm32-hardware-design/
│       └── SKILL.md                # STM32 硬件设计与审查工作流 Skill
├── mcp_server/                     # 零外部依赖 Python MCP Server
│   ├── server.py                   # stdio JSON-RPC 2.0 MCP 入口 (11 个工具)
│   ├── cli_bridge.py               # 嘉立创EDA专业版 CLI 桥接 (lceda-pro / easyeda-pro)
│   ├── eprj3_parser.py             # .eprj3 / .esch2 纯文本工程解析器
│   ├── snapshot_manager.py         # 工程快照备份与回滚
│   ├── schematic_editor.py         # 原理图安全修改与 Diff
│   ├── stm32_db.py                 # STM32 引脚复用与规则数据库
│   ├── stm32_analyzer.py           # STM32 审查器与无冲突引脚分配器
│   ├── schematic_fixer.py          # Check-Fix 自愈修复与从零建板
│   └── pinout_codegen.py           # 软硬协同 board_pins.h 生成器
├── examples/
│   ├── run_all_cases.py            # 3 个标准赛事测试案例一键复现脚本
│   ├── stm32f103_buggy_demo/       # 案例 1 输入样本（含典型 STM32 硬件坑）
│   └── 示例工程_快速入门_copy/      # 官方 V4.1.128 导出的真实 .eprj3 示例
├── tests/                          # 分阶段单元测试与端到端测试
├── ACCEPTANCE.md                   # 目标验收表
└── README.md                       # 本说明文档
```

## 环境安装与使用

### 1. 环境要求
* **Python**：3.10 及以上（已验证 3.12.0，无第三方 pip 依赖）
* **嘉立创EDA专业版**：V4.1.70 及以上（已验证 V4.1.128，可通过环境变量 `LCEDA_PRO_PATH` 或 `EASYEDA_PRO_PATH` 指定可执行文件路径）

### 2. 在 Antigravity 中作为插件使用
将本目录放置或链接到 Antigravity 插件目录（例如 `%USERPROFILE%\.gemini\config\plugins\easyeda-stm32-agent`），在插件面板中启用 `easyeda-stm32-agent` 即可。

### 3. 一键运行全部单元测试
```powershell
cd easyeda-stm32-agent
python -m unittest discover -s tests -v
```

### 4. 一键复现 3 个标准测试案例（通过真实 `stdio` MCP 协议）
```powershell
cd easyeda-stm32-agent
python examples/run_all_cases.py
```

**预期输出**：
* `[Case 1 PASS]` 对 `examples/stm32f103_buggy_demo` 执行审查与 Check-Fix 自动修复，`error_count` 与 `warning_count` 归零。
* `[Case 2 PASS]` 在 `PB6/PB7` 已被占用的 `STM32F103C8T6` 工程上新增 `I2C1` / `SPI1` / `LED_STATUS`，自动将 `I2C1` 重映射至 `PB8/PB9` 并生成同步的 `board_pins.h`。
* `[Case 3 PASS]` 从零构建 `STM32F405RGT6` 最小系统工程（含 `VCAP`、去耦、SWD、BOOT0、NRST 与外设），结构校验通过并生成 `firmware/board_pins.h`。

## 目标验收表与开发路线图

详细量化验收指标见 [ACCEPTANCE.md](./ACCEPTANCE.md)。

* [x] **阶段 0**：环境对齐、Antigravity 插件骨架与 `.eprj3` 解析 / CLI 探测原型
* [x] **阶段 1**：最小闭环 MVP（工程快照备份/回滚、基础原理图安全修改与 CLI 校验）
* [x] **阶段 2**：STM32 领域核心（F103/F405/G030 引脚规则库、最小系统审查、无冲突引脚分配）
* [x] **阶段 3**：Check-Fix 自愈闭环与 `board_pins.h` 软硬协同生成
* [x] **阶段 4**：3 个标准可复现测试案例、完整中文文档与验收交付
