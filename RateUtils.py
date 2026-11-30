import time
import psutil
import ctypes
from win32api import GetSystemMetrics


# 使用 Windows API 来设置刷新率
def set_refresh_rate(hz):
    display = ctypes.windll.user32.EnumDisplaySettingsW(None, 0)
    display.dmDisplayFrequency = hz
    ctypes.windll.user32.ChangeDisplaySettingsW(ctypes.pointer(display), 0)


# 获取当前电源状态
def get_power_status():
    battery = psutil.sensors_battery()
    return battery.power_plugged


# 监控电源状态
def monitor_power():
    prev_status = None
    while True:
        current_status = get_power_status()

        if current_status != prev_status:
            if current_status:
                print("电源接入，设置刷新率为120Hz")
                # set_refresh_rate(120)
            else:
                print("电源拔出，设置刷新率为60Hz")
                # set_refresh_rate(60)
            prev_status = current_status

        time.sleep(2)


if __name__ == "__main__":
    monitor_power()
    # set_refresh_rate(60)
