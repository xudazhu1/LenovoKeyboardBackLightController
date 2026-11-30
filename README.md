# 联想笔记本键盘背光控制程序（YOGA PRO14s 至尊版配置器）

> **初衷**：作者的工程机无法升级 BIOS，BIOS 记不住键盘背光设置。
> 一怒之下~~怒了一下~~，写了这个程序。
>
> 现在它已经不只是背光工具了：FnLock、性能模式、CPU 功耗限制都整合了进来，
> 目标是**开机静默恢复你上次使用的整套设置**。

适用机型：联想 YOGA / IdeaPad 系列（作者机器：YogaPro 14s IRP8D，2023 款）。
只要你的机器能用联想智能引擎控制背光，这个程序理论上也能用，**不依赖联想智能引擎**，驱动已内置。

下载：[Release](https://github.com/xudazhu1/LenovoKeyboardBackLightController/releases)

---

## 功能

### 键盘背光
- 4 档：`OFF` / `LOW` / `HIGH` / `AUTO`
- 可设置「启动时应用」，开机自动恢复上次选择
- 直接调用联想智能引擎内置的 `UIKeypadBacklight.dll`，走 `\\.\EnergyDrv` 驱动

### 显示模式
- `Optimus(自动/集显)` / `NVIDIA(独显直连)` 切换
- 切换独显是调用 `LaunchGPU.exe`，模拟启动一个游戏让英伟达控制面板误判后启动独显模式
- 切换回自动/集显是调用`[devcon.exe](devcon.exe)`的功能, 实测最高支持win11 23h2, 再高好像不行
- 需要在英伟达控制面板/NVIDIA APP把LaunchGPU.exe这个程序的自动显示切换改成开, 并且显卡显示模式的总开关应当是自动而不是独显直连或者集显
- 需要电脑本身支持独显直连, 也就是支持高级显示设置(Advanced Optimus)

### FnLock（新）
- `功能键(关)` / `F键(开)`
- 可设置「启动时应用」
- 界面每 3 秒从硬件回读一次，**用 Fn+Esc 手动切换后界面会自动跟上**

### 性能模式（新，电源 / 电池分开）
- 三档：`节能` / `智能` / `野兽`
- 电源、电池各保存一套
- 「自动应用（启动 / 切换电源）」：
  - 开机时按当前电源选择对应那套
  - 拔插电源时等 2 秒（让 EC 稳定）后自动切到对应那套
- 点当前电源那一行立即生效；点另一行只保存

### CPU 功耗 PL1 / PL2（新，电源 / 电池分开）
- 电源、电池各一套 PL1 / PL2
- 滑块 + 手动输入，步进 0.125W，支持 1W ~ 200W
- 「切换电源时应用」「启动时应用」两个开关
- 底层通过 Intel XTU 的 `ITuningLibrary` 写入，需要解锁功耗后安装 Intel XTU

### 其他
- **管理员权限自提权**：手动启动时弹一次 UAC
- **开机静默启动**：使用计划任务（最高权限），开机不弹 UAC
- 单实例运行
- 托盘常驻，关闭窗口默认最小化到托盘

---

## 环境要求

| 项目 | 要求 |
|---|---|
| 系统 | Windows 10 / 11 x64 |
| Python | **3.13 32 位**（背光 DLL 是 32 位，不能用 64 位 Python） |
| 依赖 | `PyQt5`、`pythonnet`、`pywin32`、`psutil`、`Pillow`、`pystray` |
| 可选 | Intel XTU（仅 CPU 功耗功能需要） |
| 可选 | 联想 Fn 驱动 `LenovoFnAndFunctionKeys`（FnLock 需要） |

安装依赖：

```bat
pip install PyQt5 pythonnet pywin32 psutil Pillow pystray
```

---

## 运行

```bat
python LenovoKeyboardBackLightTool.py
```

首次启动会请求管理员权限（UAC），同意后会弹出主界面。

静默启动（不显示窗口，只留托盘）：

```bat
python LenovoKeyboardBackLightTool.py --silent
```

调试：立即应用当前电源对应的 CPU 功耗配置

```bat
python LenovoKeyboardBackLightTool.py --apply-now
```

---

## 开机自启动

托盘菜单勾选「开机自启动」后，程序会：

1. 删除旧的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 启动项
2. 创建计划任务 `PyLenovoKeyboardTool`：
   - 触发器：当前用户登录时
   - 运行级别：最高权限
   - 参数：`--silent`

这样开机时**不会弹 UAC**，直接以管理员身份静默启动。

> 打包成 exe 后，exe 有自己的 `config.json`，需要在 exe 里重新勾选一次「开机自启动」。

---

## 配置文件

`config.json` 与主程序同目录（打包后与 exe 同目录），默认值如下：

```json
{
  "startup": true,
  "close_behavior": "minimize",
  "last_mode": "HIGH",
  "last_fnlock": "F键(开)",
  "apply_backlight_on_start": true,
  "apply_fnlock_on_start": true,
  "apply_performance_on_start": true,
  "performance": {
    "ac": "智能",
    "battery": "智能"
  },
  "cpu_power": {
    "enabled": true,
    "auto_apply": true,
    "apply_on_start": true,
    "tau": 128,
    "ac": {
      "pl1": 68.25,
      "pl2": 75.375
    },
    "battery": {
      "pl1": 45.0,
      "pl2": 60.0
    }
  }
}
```

| 字段 | 说明 |
|---|---|
| `close_behavior` | `ask` / `exit` / `minimize` |
| `last_mode` | 上次的背光档位 |
| `last_fnlock` | 上次的 FnLock 选择 |
| `apply_*_on_start` | 各功能是否在启动时应用 |
| `performance.ac` / `.battery` | 电源 / 电池对应的性能模式 |
| `cpu_power.auto_apply` | 切换电源时是否应用对应 PL |
| `cpu_power.apply_on_start` | 启动时是否应用 PL |
| `cpu_power.tau` | 短时功耗时间窗（秒），0 表示不改 |
| `cpu_power.ac` / `.battery` | 电源 / 电池对应的 PL1、PL2（瓦） |

---

## dll 目录最小依赖（重要）

如果你要精简仓库，**`dll` 目录下只需要保留以下文件**：

```
dll/
├─ DataPlugin.dll                              # 可选：遥测用，缺少只会在控制台报一条无害错误
└─ SmartEngine/
   └─ 1.0.70.10091/
      └─ Views/
         ├─ UIKeypadBacklight.dll              # 必需：背光控制
         └─ PluginAPI.dll                      # 必需：UIKeypadBacklight 的依赖
```

> 目录结构必须保持不变，因为 `changeKeyBoardUtils.py` 里写死了
> `dll/SmartEngine/1.0.70.10091/Views/UIKeypadBacklight.dll` 这个路径。

`dll` 下其余内容（`SEAgent.dll`、`WrapPlugin.dll`、`PowerBattery.dll`、
其他 `UI*.dll`、`plugins/`、`configs/` 等）**都可以删除**，本程序不会用到。

以下功能**完全不依赖 dll**：

- FnLock：`ctypes` 直接操作 `\\.\EnergyDrv`
- 性能模式：`ctypes` 调用 `ControlService` 向 `LITSSVC` 发控制码
- CPU 功耗：调用 PowerShell 加载 XTU 的 .NET 程序集

---

## 实现说明（给维护者）

| 功能 | 实现方式 |
|---|---|
| 键盘背光 | `pythonnet` 加载 `UIKeypadBacklight.dll`，调用 `KbdBackLightVM.SetKbdledMode` |
| FnLock | `IOCTL_ENERGYDRV_ALSCONTROL (0x831020E8)`：输入 `2` 读状态、`14` 开、`15` 关；状态位 `0x200`=支持、`0x400`=开启 |
| 性能模式（写） | `ControlService(LITSSVC, code)`：`146`=节能、`135`=智能、`148`=野兽、`193`=极客 |
| 性能模式（读） | `IOCTL_ENERGYDRV_ALSCONTROL` 之外的查询接口 `0x8310213C`，`cmd=7` 返回值高 16 位：`3`=节能、`15`=智能、`2`=野兽 |
| CPU 功耗 | 生成 `apply_xtu.ps1`，加载 XTU 的 `ClientLibrary` / `ITuningLibrary`，先 `RefreshActiveValuesFromHardwareAccess`，再“写差值 → 写目标值”两次提交 |
| 电源监听 | `GetSystemPowerStatus` 每 1 秒轮询 `ACLineStatus` |

> 说明：性能模式的「极客」在部分机型不存在，且 EC 层与「野兽」返回值相同，
> 所以 UI 只保留三档；代码里仍保留 `193` 的控制码，换到支持的机型可直接使用。

---

## 打包

```bat
cd .\venv\Scripts\
pyinstaller --noconfirm --noconsole --uac-admin --icon=../../Icon.ico --add-data "../../Icon.ico;." ../../LenovoKeyboardBackLightTool.py
```

- `--uac-admin`：exe 清单声明需要管理员权限，双击直接弹 UAC
- `cpuPower.py`、`fnLock.py`、`performanceMode.py` 会被自动打包
- `apply_xtu.ps1` / `startup_task.ps1` 在运行时生成到 `%LOCALAPPDATA%\PyLenovoKeyboard`
- 打包后记得在 exe 里重新勾选一次「开机自启动」，让计划任务指向 exe

---

## 已知限制

- 背光 DLL 是 32 位，必须使用 32 位 Python，不能用 64 位解释器
- CPU 功耗功能依赖 Intel XTU；未安装时界面会提示「未找到 Intel XTU」
- 性能模式的「极客」在部分机型不可用
- 手动启动会弹一次 UAC（计划任务启动不会）
- 背光、FnLock、性能模式的自动应用依赖 EC/驱动，不同机型取值可能不同

---

## 更新日志

### 2026-11-30

- **本次更新所有代码以及逆向工作由deepseek-v4.1-flash在opencode完成**
- **新增管理员启动**：启动时检测权限，非管理员自动 `ShellExecuteW("runas")` 重启自身
- **开机启动改为计划任务**：`AtLogOn` + `RunLevel Highest`，开机静默且不弹 UAC；自动清理旧的 Run 注册表项
- **新增 FnLock 控制**：`功能键(关)` / `F键(开)`，支持启动应用、硬件回读、Fn+Esc 同步
- **新增性能模式**：节能 / 智能 / 野兽，电源与电池分开保存
  - 启动时按当前电源自动应用
  - 拔插电源时自动切换到对应那套
  - 每 3 秒回读当前电源那一行
- **新增 CPU 功耗 PL1 / PL2**：电源与电池分开，滑块 + 手动输入，支持启动应用和切换电源应用
- **新增四个「自动应用」开关**：背光、FnLock、性能模式、CPU 功耗
- **UI 重构**：单页分组卡片布局，窗口 420 × 575，单选按钮等宽分布，状态栏移到底部
- **配置结构扩展**：新增 `performance`、`last_fnlock`、`apply_*_on_start` 等字段
- **dll 目录精简**：确认背光只需 `UIKeypadBacklight.dll` + `PluginAPI.dll`（可选 `DataPlugin.dll`）

---

## 致谢

- 背光控制基于联想智能引擎 1.0.70.10091 内置的 `UIKeypadBacklight.dll`
- 性能模式的 `ControlService` 控制码参考了 Lenovo Vantage 的 `PowerBattery.dll`
- FnLock 的 IOCTL 协议参考了 Lenovo Vantage 的 `KeyboardHandler`
- CPU 功耗写入参考了 Intel XTU 的 `ITuningLibrary` 行为
- OpenCode&Deepseek-V4.1-flash
