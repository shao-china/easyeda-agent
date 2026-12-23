---
name: stm32-hardware-design
description: 面向嘉立创EDA专业版（.eprj3 与 easyeda-pro CLI）的 STM32 嵌入式硬件设计与审查工作流。在读取、检查、修改 STM32 原理图或生成 board_pins.h 时使用。
---

# STM32 嵌入式硬件设计助手工作流

当用户请求检查、修改或生成嘉立创EDA专业版（`.eprj3`）中的 STM32 硬件工程时，遵循以下工程闭环原则：

1. **先探测、后操作**：
   - 使用 `check_environment` 确认本地 `easyeda-pro` CLI 与运行环境状态。
   - 使用 `inspect_eprj3` 读取目标 `.eprj3` 工程的目录结构、原理图页、器件与网络信息。
2. **安全护栏优先**：
   - 任何写操作前必须保留快照/Git 状态，确保出错可回滚。
3. **STM32 核心检查清单（阶段 2 起逐步启用）**：
   - 供电与去耦：VDD/VSS、VDDA/VSSA、去耦电容就近配置。
   - 最小系统：NRST 复位电路、BOOT0 下拉电阻、外部晶振与负载电容。
   - 调试与引脚冲突：SWDIO/SWCLK 保留检查、复用功能（AF）冲突、FT 5V 耐压核查。
4. **软硬协同**：
   - 原理图确认无误后，同步输出或更新 `board_pins.h`。
