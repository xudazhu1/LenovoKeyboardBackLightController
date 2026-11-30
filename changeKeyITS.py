import clr
import os
import sys

import pythoncom


# 加载 DLL 所在路径

def get_base_path():
    if getattr(sys, 'frozen', False):  # 打包后
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))

def get_dll_path(*relative_parts):
    base = get_base_path()
    return os.path.join(base, *relative_parts)


# 加载 DLL
dll_path = get_dll_path("dll", "SmartEngine", "1.0.70.10091", "Views", "UIIntelligentThermalSystem.dll")
sys.path.append(os.path.dirname(dll_path))
# 初始化为 STA 模式
pythoncom.CoInitialize()  # 必须加！
# clr.AddReference(dll_path)
clr.AddReference("UIIntelligentThermalSystem")

# 导入命名空间
from UIIntelligentThermalSystem import UCIntelligentThermal
from UIIntelligentThermalSystem.Common import CPUMode,CmdType
from System import Type
from System.Reflection import BindingFlags

# 创建类的实例
thermal_control = UCIntelligentThermal()

# 获取类型信息
t = Type.GetType("UIIntelligentThermalSystem.UCIntelligentThermal")

if t is None:
    # 如果 GetType 返回 None，试试用实例获取 Type
    t = thermal_control.GetType()

# 获取私有方法 init_storyboard
init_storyboard = t.GetMethod(
    "init_storyboard",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)
init_storyboard.Invoke(thermal_control, None)

# 获取私有方法 SendSettingCmd
SendSettingCmd = t.GetMethod(
    "SendSettingCmd",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)

# 获取私有方法 SendGetITSModeCmd
SendGetITSModeCmd = t.GetMethod(
    "SendGetITSModeCmd",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)

# 获取私有方法 SetFirstGeek
SetFirstGeek = t.GetMethod(
    "SetFirstGeek",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)
# 获取私有方法 SetModeStoryboard
SetModeStoryboard = t.GetMethod(
    "SetModeStoryboard",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)
# 获取私有方法 GeekRadioButton_Checked(1,2)
GeekRadioButton_Checked = t.GetMethod(
    "GeekRadioButton_Checked",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)
# 获取私有方法 RadioButton_Checked(1,2)
RadioButton_Checked = t.GetMethod(
    "RadioButton_Checked",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)
# 获取私有方法 UCIntelligentThermal_Loaded(1,2)
UCIntelligentThermal_Loaded = t.GetMethod(
    "UCIntelligentThermal_Loaded",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)
# 获取私有方法 SendSettingItempBoxCmd()
SendSettingItempBoxCmd = t.GetMethod(
    "SendSettingItempBoxCmd",
    BindingFlags.Instance | BindingFlags.NonPublic  # 非 public 实例方法
)

# 获取私有字段 "_thermalModel"
_thermalModel = thermal_control.GetType().GetField(
    "_thermalModel",
    BindingFlags.NonPublic | BindingFlags.Instance
)

# 获取私有字段 "to_geek"
to_geek_field = thermal_control.GetType().GetField(
    "to_geek",
    BindingFlags.NonPublic | BindingFlags.Instance
)
# 获取私有字段 "geek"
geek_field = thermal_control.GetType().GetField(
    "geek",
    BindingFlags.NonPublic | BindingFlags.Instance
)

# 获取私有字段 "to_smart"
to_smart_field = thermal_control.GetType().GetField(
    "to_smart",
    BindingFlags.NonPublic | BindingFlags.Instance
)
# 获取私有字段 "geek"
smart_field = thermal_control.GetType().GetField(
    "smart",
    BindingFlags.NonPublic | BindingFlags.Instance
)

# 获取私有字段 "to_quiet"
to_quiet_field = thermal_control.GetType().GetField(
    "to_quiet",
    BindingFlags.NonPublic | BindingFlags.Instance
)
# 获取私有字段 "quiet"
quiet_field = thermal_control.GetType().GetField(
    "quiet",
    BindingFlags.NonPublic | BindingFlags.Instance
)
# 获取私有字段 "_OnChanging"
_OnChanging = thermal_control.GetType().GetField(
    "_OnChanging",
    BindingFlags.NonPublic | BindingFlags.Instance
)

_thermalModel_value = _thermalModel.GetValue(thermal_control)

# print(f'现在的性能模式: {_thermalModel_value.Mode}')
# print(f'ItsText: {_thermalModel_value.ItsText}')
# print(f'LastMode: {_thermalModel_value.LastMode}')
# print(f'IsYogaPro: {_thermalModel_value.IsYogaPro}')
# print(f'EnabledGeek: {_thermalModel_value.EnabledGeek}')
# print(f'ShowGeek: {_thermalModel_value.ShowGeek}')
# print(f'SceneMode: {_thermalModel_value.SceneMode}')



def get_mode_value(mode_name):
    # 映射模式名称到数值（从代码中推断）
    mode_map = {
        "Quiet": 1,
        "Smart": 3,
        "Monster": 2,
        "Geek": 4
    }
    return mode_map.get(mode_name, 2)  # 默认Smart模式


# _thermalModel_value.Mode = CPUMode.Quiet


if SendSettingCmd is None:
    print("❌ 无法找到 SendSettingCmd 方法")
else:
    # 调用该私有方法
    # RadioButton_Checked.Invoke(thermal_control, [None, None])


    # SetFirstGeek.Invoke(thermal_control, None)
    # SendSettingCmd.Invoke(thermal_control, [CPUMode.Quiet])
    # SetModeStoryboard.Invoke(thermal_control, None)

    _thermalModel_value.IsYogaPro = True
    _thermalModel_value.EnabledGeek = True
    _thermalModel_value.ShowGeek = True

    itsargs1 = "SendCmd"
    thermal_control.SetPluginStatus(itsargs1)


    # json_message = f'{{"Cmd":1,"ITS_Mode":{get_mode_value('Quiet')},"Check_Box_Show":1,"Check_Box_Iepm":0,"Geek_Show":1}}'
    itsargs2 = '{"check_box_iepm":0,"check_box_show":1,"cmd":"fnq_its_mode","geek_show":1,"its_mode":1}'
    thermal_control.SetPluginStatus(itsargs2)

    # print(f'现在的性能模式: {_thermalModel_value.Mode}')
    # print(f'ItsText: {_thermalModel_value.ItsText}')
    # print(f'LastMode: {_thermalModel_value.LastMode}')
    # print(f'IsYogaPro: {_thermalModel_value.IsYogaPro}')
    # print(f'EnabledGeek: {_thermalModel_value.EnabledGeek}')
    # print(f'ShowGeek: {_thermalModel_value.ShowGeek}')
    # print(f'SceneMode: {_thermalModel_value.SceneMode}')
    #
    # to_smart.Stop()
    # smart.Stop()
    # to_geek.Begin()
    # geek.Begin()

    # SendSettingItempBoxCmd.Invoke(thermal_control, None)

    # GeekRadioButton_Checked.Invoke(thermal_control, [None, None])


# 调用 SendSettingCmd 方法，传入枚举值 [None, Quiet, Monster, Smart, Geek]
# thermal_control.SendSettingCmd(CPUMode.Quiet)
