import json
import os
import sys


if getattr(sys, 'frozen', False):
    # 如果是 PyInstaller 打包后的程序
    exe_path = sys.executable
else:
    # 否则是脚本运行
    exe_path = os.path.abspath(__file__)

CONFIG_PATH = os.path.join(os.path.dirname(exe_path), "config.json")


def _deep_merge(base: dict, override: dict) -> dict:
    """递归合并配置，保证新增的嵌套项也有默认值。"""
    result = dict(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config():
    default_config = {
        "startup": False,
        "close_behavior": "ask",  # 可为 ask / exit / minimize
        "last_mode": "HIGH",
        "last_fnlock": "F键(开)",
        "apply_backlight_on_start": True,
        "apply_fnlock_on_start": True,
        "apply_performance_on_start": True,
        "performance": {"ac": "智能", "battery": "智能"},
        "needRefreshDevice": False,  # 刷新声卡驱动 修复声卡异常的问题
        "refreshDevice": r"ACPI\VEN_TIAS&DEV_2781&SUBSYS_17AA38BE",  # 刷新声卡驱动 修复声卡异常的问题
        "cpu_power": {
            "enabled": True,
            "auto_apply": True,       # 电源切换时自动应用
            "apply_on_start": True,   # 启动后应用一次
            "tau": 128,               # 短时功耗时间窗（秒），0 表示不改
            "ac": {"pl1": 68.25, "pl2": 75.375},
            "battery": {"pl1": 45.0, "pl2": 60.0},
        },
    }
    if not os.path.exists(CONFIG_PATH):
        save_config(default_config)
        return default_config
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            config = json.load(f)
        return _deep_merge(default_config, config)
    except Exception as e:
        print(e)
        return default_config


def save_config(config: dict):
    try:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"保存配置失败: {e}")
