import sys
import os
import threading
import ctypes
import time
from gc import enable

import win32api
import win32con
import win32gui
from PyQt5 import QtWidgets, QtGui, QtCore
import pystray
from PyQt5.QtCore import pyqtSlot, pyqtSignal
from adodbapi.apibase import changeNamedToQmark
from PyQt5.QtWidgets import QSystemTrayIcon, QMenu, QAction
from pystray import MenuItem as item, Menu
from PIL import Image
import winreg

import DisplayUtils
import changeKeyBoardUtils
import config
import cpuPower
import fnLock
import performanceMode
import deviceTools

APP_NAME = "KeyboardBacklightController"
EXE_PATH = os.path.realpath(sys.argv[0])

CONFIG = config.load_config()


# 设置开机启动（计划任务 + 最高权限，避免每次开机弹 UAC）
def set_startup(enable: bool):
    ok, msg = cpuPower.set_startup(enable, APP_NAME)
    print(f"设置开机启动: {enable} -> {msg}")
    if ok:
        CONFIG["startup"] = enable
        config.save_config(CONFIG)
    return ok


buttons = ['OFF', 'LOW', 'HIGH', 'AUTO']
display_mode = ['Optimus', 'NVIDIA']
performance_mode = ['节能', '智能', '野兽']
fn_mode = ['功能键(关)','F键(开)']


# 主窗口
def set_mode(idx: int):
    print(f"选择了模式 {buttons[idx]}")
    changeKeyBoardUtils.set_status(buttons[idx])
    # 设置之后 保存给配置文件
    CONFIG["last_mode"] = buttons[idx]
    config.save_config(CONFIG)


class MainWindow(QtWidgets.QWidget):
    show_window_signal = QtCore.pyqtSignal()
    apply_finished_signal = QtCore.pyqtSignal(bool, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("YOGA PRO14s 至尊版配置器")
        self.setWindowFlags(QtCore.Qt.WindowCloseButtonHint | QtCore.Qt.WindowTitleHint)
        self.setFixedSize(420, 575)
        # 设置窗口图标
        self.setWindowIcon(QtGui.QIcon(changeKeyBoardUtils.get_dll_path("Icon.ico")))
        self.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 1px solid #d9d9d9;
                border-radius: 6px;
                margin-top: 12px;
                padding-top: 6px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 4px;
            }
            QRadioButton, QCheckBox { spacing: 6px; }
            QPushButton { padding: 4px 14px; }
        """)

        self._syncing = False
        self._applying = False
        self._pending_apply = False
        self._ac_online = cpuPower.is_ac_online()
        self._cpu_widgets = {}

        self.button_groups = {}

        # 配置保存防抖（先创建，UI 初始化时可能会触发）
        self._save_timer = QtCore.QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(lambda: config.save_config(CONFIG))

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        root.addWidget(self._radio_group_box("显示模式", display_mode, current_display_mode_idx))
        root.addWidget(self._radio_group_box("键盘背光", buttons, current_mode_idx, "apply_backlight_on_start"))
        root.addWidget(self._radio_group_box("FN-LOCK", fn_mode, 1, "apply_fnlock_on_start"))
        root.addWidget(self._build_performance_group())
        root.addWidget(self._build_cpu_group())

        self.status_label = QtWidgets.QLabel("就绪")
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet("color: #555;")
        root.addWidget(self.status_label)

        # 功耗应用防抖
        self._apply_timer = QtCore.QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.timeout.connect(self.apply_current)

        self.apply_finished_signal.connect(self._on_apply_finished)

        # # 定时刷新传感器值
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.update_sensor_status)
        self.timer.start(1000)  # 每1秒刷新

        # 电源状态监听
        self._power_timer = QtCore.QTimer(self)
        self._power_timer.timeout.connect(self._poll_power)
        self._power_timer.start(1000)

        # 连接信号到槽
        self.show_window_signal.connect(self.show_and_raise)
        self.show_window_signal.connect(self.slot_close)

        self._update_power_label()
        self._load_cpu_values()
        self._perf_tick = 0
        supported, fn_on = fnLock.get_state()
        if supported:
            self.set_selected_option("FN-LOCK", "F键(开)" if fn_on else "功能键(关)")

        if CONFIG.get("cpu_power", {}).get("apply_on_start", True):
            QtCore.QTimer.singleShot(3000, self.apply_current)

    def _radio_group_box(self, title, options, default_index=0, startup_key=None):
        box = QtWidgets.QGroupBox(title)
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(12, 8, 12, 8)
        row.setSpacing(10)

        group = QtWidgets.QButtonGroup(self)
        self.button_groups[title] = group
        for i, text in enumerate(options):
            radio = QtWidgets.QRadioButton(text)
            group.addButton(radio, i)
            row.addWidget(radio, 1, QtCore.Qt.AlignCenter)
            if i == default_index:
                radio.setChecked(True)

        if startup_key:
            cb = QtWidgets.QCheckBox("启动时应用")
            cb.setChecked(bool(CONFIG.get(startup_key, True)))
            cb.toggled.connect(
                lambda checked, key=startup_key: self._on_startup_toggle(key, checked)
            )
            row.addWidget(cb)

        group.buttonClicked.connect(lambda btn, t=title: self.on_radio_selected(t, btn.text()))
        return box

    def _on_startup_toggle(self, key, value):
        CONFIG[key] = bool(value)
        self._save_timer.start(300)

    # ------------------------------------------------------------------ #
    # 性能模式（电源 / 电池 两套）
    # ------------------------------------------------------------------ #
    def _perf_value(self, source):
        return CONFIG.setdefault("performance", {}).get(source, "智能")

    def _build_performance_group(self):
        box = QtWidgets.QGroupBox("性能模式")
        grid = QtWidgets.QGridLayout(box)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)

        self._perf_groups = {}
        for row, (src, label) in enumerate((("ac", "电源"), ("battery", "电池"))):
            grid.addWidget(QtWidgets.QLabel(label), row, 0)

            row_layout = QtWidgets.QHBoxLayout()
            row_layout.setSpacing(14)
            bg = QtWidgets.QButtonGroup(self)
            current = self._perf_value(src)
            for opt in performance_mode:
                rb = QtWidgets.QRadioButton(opt)
                bg.addButton(rb)
                row_layout.addWidget(rb, 1, QtCore.Qt.AlignCenter)
                if opt == current:
                    rb.setChecked(True)
            bg.buttonClicked.connect(
                lambda btn, s=src: self._on_perf_selected(s, btn.text())
            )
            grid.addLayout(row_layout, row, 1)
            self._perf_groups[src] = bg

        startup_cb = QtWidgets.QCheckBox("自动应用（启动 / 切换电源）")
        startup_cb.setChecked(bool(CONFIG.get("apply_performance_on_start", True)))
        startup_cb.toggled.connect(self._on_perf_startup_toggle)
        grid.addWidget(startup_cb, 2, 0, 1, 2)

        return box

    def _on_perf_selected(self, source, text):
        CONFIG.setdefault("performance", {})[source] = text
        self._save_timer.start(300)
        if source == self._current_source():
            ok, msg = performanceMode.set_mode(text)
            if ok:
                self._set_status("性能模式：%s" % text)
            else:
                self._set_status("性能模式设置失败：%s" % msg, error=True)

    def _on_perf_startup_toggle(self, checked):
        CONFIG["apply_performance_on_start"] = bool(checked)
        self._save_timer.start(300)

    def apply_performance_for_current_source(self):
        source = self._current_source()
        text = self._perf_value(source)
        ok, msg = performanceMode.set_mode(text)
        if ok:
            self._set_perf_selection(source, text)
            self._set_status("性能模式：%s" % text)
        else:
            self._set_status("性能模式设置失败：%s" % msg, error=True)

    def _set_perf_selection(self, source, text):
        group = getattr(self, "_perf_groups", {}).get(source)
        if not group:
            return
        for btn in group.buttons():
            if btn.text() == text:
                btn.setChecked(True)
                return

    def on_radio_selected(self, group_title, option_text):
        if group_title == "显示模式":
            if option_text == "NVIDIA":
                DisplayUtils.switch_NVIDIA_LaunchGPU()
            else:
                DisplayUtils.switch_Optimus()
        if group_title == "键盘背光":
            changeKeyBoardUtils.set_status(option_text)
            # 设置之后 保存给配置文件
            CONFIG["last_mode"] = option_text
            config.save_config(CONFIG)
        if group_title == "FN-LOCK":
            enable = (option_text == "F键(开)")
            ok, msg = fnLock.set_enabled(enable)
            if ok:
                CONFIG["last_fnlock"] = option_text
                self._save_timer.start(300)
                self._set_status("FnLock：%s" % msg)
            else:
                self._set_status("FnLock 设置失败：%s" % msg, error=True)
        if group_title == "性能模式":
            ok, msg = performanceMode.set_mode(option_text)
            if ok:
                self._set_status("性能模式：%s" % option_text)
            else:
                self._set_status("性能模式设置失败：%s" % msg, error=True)

    def get_selected_option(self, group_title):
        group = self.button_groups.get(group_title)
        if group:
            checked = group.checkedButton()
            if checked:
                return checked.text()
        return None

    def set_selected_option(self, group_title, option_text):
        """
        程序设置指定组的选中按钮
        """
        group = self.button_groups.get(group_title)
        if not group:
            print(f"⚠️ 未找到分组：{group_title}")
            return False

        for button in group.buttons():
            if button.text() == option_text:
                button.setChecked(True)
                return True

        print(f"⚠️ 未找到选项：{option_text} in {group_title}")
        return False

    @pyqtSlot()
    def show_and_raise(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def update_sensor_status(self):
        if not (self.isVisible() and not self.isMinimized()):
            return
        try:
            refresh_mode()
            self.set_selected_option("键盘背光", buttons[current_mode_idx])
            self.set_selected_option("显示模式", current_display_mode)

            # 每 3 秒同步一次性能模式和 FnLock（兼容 Fn+Q / Fn+Esc 切换）
            self._perf_tick += 1
            if self._perf_tick % 3 == 0:
                source = self._current_source()
                mode = performanceMode.get_mode(self._perf_value(source))
                if mode:
                    self._set_perf_selection(source, mode)
                supported, fn_on = fnLock.get_state()
                if supported:
                    self.set_selected_option("FN-LOCK", "F键(开)" if fn_on else "功能键(关)")

        except Exception as e:
            self.status_label.setText("读取失败")
            print("传感器读取异常:", e)

    @pyqtSlot()
    def slot_close(self):
        self.close()

    # ------------------------------------------------------------------ #
    # CPU 功耗（PL1 / PL2）
    # ------------------------------------------------------------------ #
    def _cpu_cfg(self):
        return CONFIG.setdefault("cpu_power", {})

    def _profile(self, source):
        return self._cpu_cfg().setdefault(source, {})

    def _build_cpu_group(self):
        box = QtWidgets.QGroupBox("CPU 功耗（PL1 / PL2）")
        grid = QtWidgets.QGridLayout(box)
        grid.setContentsMargins(12, 8, 12, 8)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)

        self.power_source_label = QtWidgets.QLabel("当前电源：未知")
        grid.addWidget(self.power_source_label, 0, 0, 1, 3)

        rows = [
            ("ac", "pl1", "电源 PL1"),
            ("ac", "pl2", "电源 PL2"),
            ("battery", "pl1", "电池 PL1"),
            ("battery", "pl2", "电池 PL2"),
        ]
        for r, (src, key, text) in enumerate(rows, start=1):
            grid.addWidget(QtWidgets.QLabel(text), r, 0)

            slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
            slider.setRange(8, 1600)  # 1W ~ 200W，步进 0.125W
            slider.setPageStep(8)
            slider.setMinimumWidth(220)

            spin = QtWidgets.QDoubleSpinBox()
            spin.setRange(1.0, 200.0)
            spin.setDecimals(3)
            spin.setSingleStep(0.125)
            spin.setSuffix(" W")
            spin.setFixedWidth(96)
            spin.setKeyboardTracking(False)

            grid.addWidget(slider, r, 1)
            grid.addWidget(spin, r, 2)
            self._cpu_widgets[(src, key)] = (slider, spin)
            self._bind_cpu_pair(src, key, slider, spin)

        bottom = QtWidgets.QHBoxLayout()
        bottom.setSpacing(14)
        self.auto_apply_check = QtWidgets.QCheckBox("切换电源时应用")
        self.auto_apply_check.setChecked(bool(self._cpu_cfg().get("auto_apply", True)))
        self.auto_apply_check.toggled.connect(self._on_auto_apply_toggled)
        bottom.addWidget(self.auto_apply_check)

        self.cpu_startup_check = QtWidgets.QCheckBox("启动时应用")
        self.cpu_startup_check.setChecked(bool(self._cpu_cfg().get("apply_on_start", True)))
        self.cpu_startup_check.toggled.connect(self._on_cpu_startup_toggled)
        bottom.addWidget(self.cpu_startup_check)

        bottom.addStretch(1)
        self.apply_btn = QtWidgets.QPushButton("应用当前")
        self.apply_btn.clicked.connect(lambda: self.apply_current())
        bottom.addWidget(self.apply_btn)
        grid.addLayout(bottom, len(rows) + 1, 0, 1, 3)

        return box

    def _bind_cpu_pair(self, src, key, slider, spin):
        def on_slider(value):
            if self._syncing:
                return
            self._syncing = True
            spin.setValue(value / 8.0)
            self._syncing = False
            self._on_cpu_value_changed(src, key, value / 8.0)

        def on_spin(value):
            if self._syncing:
                return
            self._syncing = True
            slider.setValue(int(round(float(value) * 8)))
            self._syncing = False
            self._on_cpu_value_changed(src, key, float(value))

        slider.valueChanged.connect(on_slider)
        slider.sliderReleased.connect(self._schedule_apply)
        spin.valueChanged.connect(on_spin)
        spin.editingFinished.connect(self._schedule_apply)

    def _load_cpu_values(self):
        for (src, key), (slider, spin) in self._cpu_widgets.items():
            value = float(self._profile(src).get(key, 0) or 0)
            if value <= 0:
                value = 45.0 if src == "battery" else 68.0
            self._syncing = True
            spin.setValue(value)
            slider.setValue(int(round(value * 8)))
            self._syncing = False

    def _on_cpu_value_changed(self, src, key, value):
        self._profile(src)[key] = round(float(value), 3)
        self._save_timer.start(800)
        if src == self._current_source():
            self._schedule_apply()

    def _schedule_apply(self):
        self._apply_timer.start(600)

    def _on_auto_apply_toggled(self, checked):
        self._cpu_cfg()["auto_apply"] = bool(checked)
        self._save_timer.start(300)

    def _on_cpu_startup_toggled(self, checked):
        self._cpu_cfg()["apply_on_start"] = bool(checked)
        self._save_timer.start(300)

    def _current_source(self):
        return "battery" if self._ac_online is False else "ac"

    def _update_power_label(self):
        if self._ac_online is True:
            text = "当前电源：电源适配器"
        elif self._ac_online is False:
            text = "当前电源：电池"
        else:
            text = "当前电源：未知"
        self.power_source_label.setText(text)

    def _poll_power(self):
        current = cpuPower.is_ac_online()
        if current is None:
            return
        if self._ac_online is None:
            self._ac_online = current
            self._update_power_label()
            return
        if current != self._ac_online:
            self._ac_online = current
            self._update_power_label()
            self._set_status("检测到电源变化，2 秒后应用…")
            if self._cpu_cfg().get("auto_apply", True):
                QtCore.QTimer.singleShot(2000, self.apply_current)
            if CONFIG.get("apply_performance_on_start", True):
                QtCore.QTimer.singleShot(2000, self.apply_performance_for_current_source)

    def _set_status(self, text, error=False):
        self.status_label.setText(text)
        self.status_label.setStyleSheet("color: #c0392b;" if error else "color: #2c7a3f;")

    def apply_current(self):
        cfg = self._cpu_cfg()
        if not cfg.get("enabled", True):
            return
        if self._applying:
            # 正在写入时又来了新请求，等这次结束后补一次
            self._pending_apply = True
            return

        src = self._current_source()
        prof = self._profile(src)
        pl1 = float(prof.get("pl1", 0) or 0)
        pl2 = float(prof.get("pl2", 0) or 0)
        if pl1 <= 0 or pl2 <= 0:
            self._set_status("PL1/PL2 未设置", error=True)
            return
        if pl1 > pl2:
            self._set_status("PL1 不能大于 PL2", error=True)
            return
        if not cpuPower.is_admin():
            self._set_status("需要管理员权限", error=True)
            return
        if not cpuPower.xtu_available():
            self._set_status("未找到 Intel XTU", error=True)
            return

        self._applying = True
        self.apply_btn.setEnabled(False)
        self._set_status("正在应用 %s：PL1=%.3f W，PL2=%.3f W …" % (src, pl1, pl2))
        tau = float(cfg.get("tau", 0) or 0)
        threading.Thread(
            target=self._apply_worker, args=(src, pl1, pl2, tau), daemon=True
        ).start()

    def _apply_worker(self, src, pl1, pl2, tau):
        ok, msg = cpuPower.apply_limits(pl1, pl2, tau)
        if not ok:
            time.sleep(4)
            ok2, msg2 = cpuPower.apply_limits(pl1, pl2, tau)
            ok = ok2
            msg = msg2 if ok2 else (msg + " | " + msg2)
        self.apply_finished_signal.emit(ok, msg)

    def _on_apply_finished(self, ok, msg):
        self._applying = False
        self.apply_btn.setEnabled(True)
        if ok:
            self._set_status("已应用：%s" % msg)
        else:
            self._set_status("应用失败：%s" % msg, error=True)
        if self._pending_apply:
            self._pending_apply = False
            QtCore.QTimer.singleShot(500, self.apply_current)

    def closeEvent(self, event):
        behavior = CONFIG.get("close_behavior", "ask")

        if behavior == "exit":
            event.accept()
        elif behavior == "minimize":
            event.ignore()
            self.hide()
        else:
            reply = QtWidgets.QMessageBox.question(
                self,
                "退出选项",
                "最小化到托盘？",
                QtWidgets.QMessageBox.Cancel | QtWidgets.QMessageBox.Apply,
                QtWidgets.QMessageBox.Apply
            )
            if reply == QtWidgets.QMessageBox.Cancel:
                CONFIG["close_behavior"] = "exit"
                config.save_config(CONFIG)
                event.accept()
            else:
                CONFIG["close_behavior"] = "minimize"
                config.save_config(CONFIG)
                event.ignore()
                self.hide()


def is_tray_icon_actually_visible(tray_icon: QtWidgets.QSystemTrayIcon) -> bool:
    try:
        rect = tray_icon.geometry()
        return rect.isValid() and not rect.isNull()
    except Exception:
        return False


current_mode_idx = changeKeyBoardUtils.get_status()
current_display_mode = "Optimus"
current_display_mode_idx = 0
is_gpu = DisplayUtils.is_nvidia_gpu()
if is_gpu:
    current_display_mode = "NVIDIA"
    current_display_mode_idx = 1


def refresh_mode():
    global current_mode_idx
    global current_display_mode
    global current_display_mode_idx
    current_mode_idx = changeKeyBoardUtils.get_status()

    is_nvidia_gpu = DisplayUtils.is_nvidia_gpu()
    if is_nvidia_gpu:
        current_display_mode = "NVIDIA"
        current_display_mode_idx = 1
    else:
        current_display_mode = "Optimus"
        current_display_mode_idx = 0


# 系统托盘逻辑
class PystrayTrayIcon:
    def __init__(self, window):
        self.window = window
        self.icon = None

        self.startup_enabled = CONFIG["startup"]  # 这里你可以绑定配置的开机启动状态

        # 创建托盘图标的PIL Image，自己替换成你的icon路径即可
        self.icon_image = self.load_icon_image(changeKeyBoardUtils.get_dll_path("Icon.ico"))

        # 启动托盘线程
        self.icon = pystray.Icon("KeyboardBacklightController", self.icon_image, "键盘背光控制器")
        # self.icon.menu = self._build_menu  # 设置为方法（注意：不要加括号）
        self.icon.menu = Menu(self._build_menu)
        self.thread = threading.Thread(target=self.icon.run, daemon=True)
        self.thread.start()

    def _build_menu(self):
        print("1213")
        # 每次右键点击时，重新构建菜单
        refresh_mode()
        return Menu(
            item('打开主界面', self._show_window),
            item('开机自启动', self._toggle_startup, checked=lambda item: self.startup_enabled),
            item('-', None),
            *[
                item(
                    f"模式 {btn}",
                    self._make_select_mode_cb(i),
                    checked=lambda item, idx=i: idx == current_mode_idx,
                    radio=True
                ) for i, btn in enumerate(buttons)
            ],
            item('-', None),
            *[
                item(
                    f"显卡 {btn}",
                    self._make_select_display_mode_cb(i),
                    checked=lambda item, idx=i: current_display_mode in item.text,
                    radio=True
                ) for i, btn in enumerate(display_mode)
            ],
            item('-', None),
            item('退出程序', self._exit_app)
        )

    def load_icon_image(self, icon_path):
        if os.path.exists(icon_path):
            return Image.open(icon_path)
        # 默认画个蓝色方块代替
        from PIL import ImageDraw
        img = Image.new('RGBA', (64, 64), (0, 0, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle((16, 16, 48, 48), fill=(255, 255, 255, 255))
        return img

    def _show_window(self, icon, item):
        # 交给 Qt 主线程去显示窗口
        QtCore.QMetaObject.invokeMethod(self.window, "show_and_raise", QtCore.Qt.QueuedConnection)

    def _toggle_startup(self, icon, item):
        self.startup_enabled = not self.startup_enabled
        # 这里你需要调用之前的设置开机启动函数
        set_startup(self.startup_enabled)
        # 并保存配置文件
        # CONFIG["startup"] = self.startup_enabled
        # config.save_config(CONFIG)

        # 更新菜单勾选状态
        self.icon.update_menu()

    def _make_select_mode_cb(self, idx):
        def callback(icon, item):
            self.current_mode = idx
            # 通知主窗口切换模式 不用通知呗 主窗口自己获取值的时候判断
            # QtCore.QMetaObject.invokeMethod(
            #     self.window,
            #     "handle_button",
            #     QtCore.Qt.QueuedConnection,
            #     QtCore.Q_ARG(int, idx)
            # )
            # 调用设置状态函数
            changeKeyBoardUtils.set_status(buttons[idx])
            # 更新菜单勾选状态
            self.icon.update_menu()

        return callback

    def _make_select_display_mode_cb(self, idx):
        def callback(icon, item):
            self.current_mode = idx
            # 调用设置状态函数
            # win32api.MessageBox(0, display_mode[idx], "显卡模式", win32con.MB_OK)
            if display_mode[idx] == "Optimus":
                DisplayUtils.switch_Optimus()
            if display_mode[idx] == "NVIDIA":
                DisplayUtils.switch_NVIDIA_LaunchGPU()

            # 更新菜单勾选状态
            self.icon.update_menu()

        return callback

    def _exit_app(self, icon, item):
        self.icon.stop()
        QtCore.QMetaObject.invokeMethod(
            self.window,
            "slot_close",
            QtCore.Qt.QueuedConnection
        )
        QtCore.QCoreApplication.quit()  # 退出 Qt 事件循环，结束程序


class TrayIcon:
    def __init__(self, window):
        self.window = window
        self.startup_enabled = CONFIG["startup"]
        self.tray_icon = QSystemTrayIcon(QtGui.QIcon(changeKeyBoardUtils.get_dll_path("Icon.ico")), window)
        self.menu = QMenu()
        self.build_menu()
        self.tray_icon.setContextMenu(self.menu)
        self.tray_icon.setToolTip("键盘背光控制器")
        self.tray_icon.activated.connect(self.on_tray_icon_activated)
        self.tray_icon.show()

    def build_menu(self):
        self.menu.clear()
        # 刷新传感器的值
        refresh_mode()
        # 打开主界面
        open_action = QAction("打开主界面", self.menu)
        open_action.triggered.connect(self.window.show)
        self.menu.addAction(open_action)

        # 开机自启动
        self.startup_action = QAction("开机自启动", self.menu, checkable=True)
        self.startup_action.setChecked(self.startup_enabled)
        self.startup_action.triggered.connect(self.toggle_startup)
        self.menu.addAction(self.startup_action)

        self.menu.addSeparator()

        # 模式选择（radio）
        self.mode_group = []
        for i, btn in enumerate(buttons):
            action = QAction(f"模式 {btn}", self.menu, checkable=True)
            action.setChecked(i == current_mode_idx)
            action.triggered.connect(self.make_select_mode_cb(i))
            self.menu.addAction(action)
            self.mode_group.append(action)

        self.menu.addSeparator()

        # 显卡模式选择（radio）
        self.display_mode_group = []
        for i, btn in enumerate(display_mode):
            action = QAction(f"显卡 {btn}", self.menu, checkable=True)
            action.setChecked(btn in current_display_mode)
            action.triggered.connect(self.make_select_display_mode_cb(i))
            self.menu.addAction(action)
            self.display_mode_group.append(action)

        self.menu.addSeparator()

        # 退出程序
        exit_action = QAction("退出程序", self.menu)
        exit_action.triggered.connect(self.exit_app)
        self.menu.addAction(exit_action)

    def toggle_startup(self):
        target = not self.startup_enabled
        if not set_startup(target):
            QtWidgets.QMessageBox.warning(self.window, "提示", "设置开机启动失败，请确认以管理员身份运行。")
            self.startup_action.setChecked(self.startup_enabled)
            return
        self.startup_enabled = target
        self.startup_action.setChecked(target)

    def make_select_mode_cb(self, idx):
        def cb():
            global current_mode_idx
            current_mode_idx = idx
            set_mode(idx)
            self.build_menu()  # 刷新菜单以更新勾选状态
        return cb

    def make_select_display_mode_cb(self, idx):
        def cb():
            global current_display_mode
            current_display_mode = display_mode[idx]
            # set_display_mode(idx)
            if current_display_mode == "Optimus":
                DisplayUtils.switch_Optimus()
            else:
                DisplayUtils.switch_NVIDIA_LaunchGPU()
            self.build_menu()
        return cb

    def exit_app(self):
        QtWidgets.qApp.quit()

    def on_tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.Context:
            self.build_menu()
        elif reason == QSystemTrayIcon.Trigger:
            self.window.show()


# 是否是开机启动静默模式
def is_silent_start():
    return "--silent" in sys.argv


def run_app():
    app = QtWidgets.QApplication(sys.argv)
    window = MainWindow()
    if not is_silent_start():
        window.show()

    # tray = PystrayTrayIcon(window)
    tray = TrayIcon(window)
    tray.backlight_on = True  # 默认初始状态
    # tray.show()

    sys.exit(app.exec_())


# 打包命令 进入python目录
# cd .\venv\Scripts\
# 打包成exe（--uac-admin：exe 清单声明需要管理员，双击直接弹 UAC）
# .\pyinstaller --noconfirm --noconsole --uac-admin --icon=../../Icon.ico --add-data "../../Icon.ico;." ../../LenovoKeyboardBackLightTool.py
# 说明：cpuPower.py 会被自动打包；apply_xtu.ps1 / startup_task.ps1 运行时生成到 %LOCALAPPDATA%\PyLenovoKeyboard
if __name__ == "__main__":
    # CPU 功耗调节依赖 XTU 的调优互斥体，必须管理员权限
    if not cpuPower.is_admin():
        if "--apply-now" in sys.argv:
            print("需要管理员权限")
            sys.exit(1)
        if cpuPower.relaunch_as_admin():
            sys.exit(0)
        ctypes.windll.user32.MessageBoxW(0, "本工具需要管理员权限运行。", "提示", 0x10)
        sys.exit(1)

    # 单实例
    if cpuPower.acquire_single_instance("PyLenovoKeyboardTool") is None:
        sys.exit(0)

    # 命令行：立即应用当前电源对应的功耗（调试用）
    if "--apply-now" in sys.argv:
        cpu_cfg = CONFIG.get("cpu_power", {})
        src = "battery" if cpuPower.is_ac_online() is False else "ac"
        prof = cpu_cfg.get(src, {})
        ok, msg = cpuPower.apply_limits(
            float(prof.get("pl1", 0) or 0),
            float(prof.get("pl2", 0) or 0),
            float(cpu_cfg.get("tau", 0) or 0),
        )
        print(("OK " if ok else "FAIL ") + msg)
        sys.exit(0 if ok else 1)

    # # 第一次运行时可启用自动启动
    if CONFIG["startup"]:
        cpuPower.ensure_startup(APP_NAME)

    # # 如果要求刷新某设备
    # print(CONFIG)
    # if CONFIG["needRefreshDevice"]:
    #     deviceTools.disable_enable_device(CONFIG["refreshDevice"])
    # 启动时自动应用
    if CONFIG.get("apply_backlight_on_start", True) and CONFIG.get("last_mode"):
        changeKeyBoardUtils.set_status(CONFIG["last_mode"])

    if CONFIG.get("apply_fnlock_on_start", True) and CONFIG.get("last_fnlock"):
        fnLock.set_enabled(CONFIG["last_fnlock"] == "F键(开)")

    if CONFIG.get("apply_performance_on_start", True):
        _source = "battery" if cpuPower.is_ac_online() is False else "ac"
        performanceMode.set_mode(CONFIG.get("performance", {}).get(_source, "智能"))

    run_app()
