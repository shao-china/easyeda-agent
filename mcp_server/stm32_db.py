"""Built-in STM32 MCU pinout, alternate function, and hardware rule database."""

from __future__ import annotations

from typing import Any

STM32_MCUS: dict[str, dict[str, Any]] = {
    "STM32F103C8T6": {
        "family": "STM32F1",
        "package": "LQFP48",
        "vdd_range": [2.0, 3.6],
        "nominal_vdd": 3.3,
        "min_decoupling_caps": 3,
        "requires_vcap": False,
        "reserved_pins": {
            "PA13": "SWDIO (Debug)",
            "PA14": "SWCLK (Debug)",
            "PD0": "OSC_IN (HSE 8MHz)",
            "PD1": "OSC_OUT (HSE 8MHz)",
        },
        "low_drive_pins": ["PC13", "PC14", "PC15"],
        "ft_5v_tolerant_pins": [
            "PA8", "PA9", "PA10", "PA11", "PA12", "PA13", "PA14", "PA15",
            "PB2", "PB3", "PB4", "PB6", "PB7", "PB8", "PB9", "PB10", "PB11",
            "PB12", "PB13", "PB14", "PB15",
        ],
        "peripherals": {
            "SWD": [{"SWDIO": "PA13", "SWCLK": "PA14"}],
            "USART1": [{"TX": "PA9", "RX": "PA10"}, {"TX": "PB6", "RX": "PB7"}],
            "USART2": [{"TX": "PA2", "RX": "PA3"}],
            "USART3": [{"TX": "PB10", "RX": "PB11"}],
            "I2C1": [{"SCL": "PB6", "SDA": "PB7"}, {"SCL": "PB8", "SDA": "PB9"}],
            "I2C2": [{"SCL": "PB10", "SDA": "PB11"}],
            "SPI1": [{"NSS": "PA4", "SCK": "PA5", "MISO": "PA6", "MOSI": "PA7"}],
            "SPI2": [{"NSS": "PB12", "SCK": "PB13", "MISO": "PB14", "MOSI": "PB15"}],
        },
        "gpio_pool": [
            "PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7",
            "PA8", "PA11", "PA12", "PA15",
            "PB0", "PB1", "PB3", "PB4", "PB5", "PB8", "PB9", "PB12", "PB13", "PB14", "PB15",
            "PC13",
        ],
        "adc_pins": ["PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PB0", "PB1"],
    },
    "STM32F405RGT6": {
        "family": "STM32F4",
        "package": "LQFP64",
        "vdd_range": [1.8, 3.6],
        "nominal_vdd": 3.3,
        "min_decoupling_caps": 4,
        "requires_vcap": True,
        "vcap_spec": "VCAP_1 与 VCAP_2 必须各接一颗 2.2uF 电容到 GND（不可悬空或直连 3.3V）",
        "reserved_pins": {
            "PA13": "SWDIO (Debug)",
            "PA14": "SWCLK (Debug)",
            "PH0": "OSC_IN (HSE)",
            "PH1": "OSC_OUT (HSE)",
        },
        "low_drive_pins": ["PC13", "PC14", "PC15"],
        "ft_5v_tolerant_pins": [
            "PA8", "PA9", "PA10", "PA11", "PA12", "PA13", "PA14", "PA15",
            "PB3", "PB4", "PB6", "PB7", "PB8", "PB9", "PB10", "PB11",
            "PB12", "PB13", "PB14", "PB15", "PC6", "PC7", "PC8", "PC9", "PC10", "PC11", "PC12",
        ],
        "peripherals": {
            "SWD": [{"SWDIO": "PA13", "SWCLK": "PA14"}],
            "USART1": [{"TX": "PA9", "RX": "PA10"}, {"TX": "PB6", "RX": "PB7"}],
            "USART2": [{"TX": "PA2", "RX": "PA3"}],
            "I2C1": [{"SCL": "PB6", "SDA": "PB7"}, {"SCL": "PB8", "SDA": "PB9"}],
            "I2C2": [{"SCL": "PB10", "SDA": "PB11"}],
            "SPI1": [{"NSS": "PA4", "SCK": "PA5", "MISO": "PA6", "MOSI": "PA7"}],
            "USB_FS": [{"DM": "PA11", "DP": "PA12"}],
        },
        "gpio_pool": [
            "PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PA8", "PA15",
            "PB0", "PB1", "PB3", "PB4", "PB5", "PB8", "PB9", "PB12", "PB13", "PB14", "PB15",
            "PC0", "PC1", "PC2", "PC3", "PC4", "PC5", "PC6", "PC7", "PC8", "PC9", "PC13",
        ],
        "adc_pins": ["PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PB0", "PB1", "PC0", "PC1"],
    },
    "STM32G030F6P6": {
        "family": "STM32G0",
        "package": "TSSOP20",
        "vdd_range": [2.0, 3.6],
        "nominal_vdd": 3.3,
        "min_decoupling_caps": 2,
        "requires_vcap": False,
        "reserved_pins": {
            "PA13": "SWDIO (Debug)",
            "PA14": "SWCLK / BOOT0 (Debug & Boot, 慎用上拉以免影响 SWCLK)",
        },
        "low_drive_pins": ["PC14", "PC15"],
        "ft_5v_tolerant_pins": ["PA8", "PA9", "PA11", "PA12", "PB6", "PB7"],
        "peripherals": {
            "SWD": [{"SWDIO": "PA13", "SWCLK": "PA14"}],
            "USART1": [{"TX": "PA9", "RX": "PA10"}, {"TX": "PB6", "RX": "PB7"}],
            "USART2": [{"TX": "PA2", "RX": "PA3"}],
            "I2C1": [{"SCL": "PB6", "SDA": "PB7"}, {"SCL": "PA9", "SDA": "PA10"}],
            "SPI1": [{"NSS": "PA4", "SCK": "PA5", "MISO": "PA6", "MOSI": "PA7"}],
        },
        "gpio_pool": [
            "PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7",
            "PA8", "PA11", "PA12", "PB0", "PB1", "PB6", "PB7",
        ],
        "adc_pins": ["PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PB0", "PB1"],
    },
}


def lookup_stm32_mcu(query: str) -> dict[str, Any]:
    """Look up an STM32 MCU specification by exact or prefix match."""
    q = query.strip().upper()
    if q in STM32_MCUS:
        return {"ok": True, "mcu": q, "spec": STM32_MCUS[q]}

    for name, spec in STM32_MCUS.items():
        if name in q or q in name:
            return {"ok": True, "mcu": name, "spec": spec}

    return {
        "ok": False,
        "error": f"Unsupported or unknown STM32 MCU: {query}",
        "supported_mcus": sorted(STM32_MCUS.keys()),
    }
