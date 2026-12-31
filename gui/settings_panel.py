#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""统一配置、诊断、检测更新和扫码反馈入口，不改变各功能执行流程。"""

from dataclasses import asdict

from PyQt5.QtCore import QSignalBlocker
from PyQt5.QtWidgets import QAction, QFileDialog, QMessageBox, QToolButton

from app_info import APP_ID
from app_settings import DEFAULT_LAYOUT, DEFAULT_THEME, LAYOUTS, read_config, validate_config, write_config
from diagnostics import LOGGER, export_diagnostics
from gui.protocol_ui_registry import get_protocol_ui_spec
from gui.settings_dialog import SettingsDialog
from gui.soft_theme import appearance_colors, soft_glass_stylesheet
from gui.ui_icons import button_icon, ui_icon
from protocol.models import StatusBits


class SettingsPanel:
    """为主窗口提供可选配置记忆和脱敏导出，不自动连接串口或开始发送。"""

    def create_tools_button(self):
        """按钮只打开设置页，原有操作在用户点击对应按钮后才执行。"""
        self.settings_dialog = None
        button = QToolButton()
        button.setObjectName("toolsButton")
        button.setText("设置")
        button.setToolTip("界面风格、测试配置、诊断与连接、更新与反馈")
        button.clicked.connect(self.show_settings_dialog)
        self.import_action = QAction("导入配置", self, triggered=self.import_configuration)
        self.export_action = QAction("导出配置", self, triggered=self.export_configuration)
        self.remember_settings_action = QAction("记住本机配置", self)
        self.remember_settings_action.setCheckable(True)
        self.diagnostic_action = QAction("导出脱敏诊断", self, triggered=self.export_diagnostic_report)
        self.diagnostic_action.setToolTip("仅保存运行参数和统计到本地，不含授权信息、原始帧或完整日志")
        self.recovery_action = QAction("查看升级恢复指引", self, triggered=self.show_recovery_guidance)
        self.ai_interface_action = QAction("AI 本机接口", self, triggered=self.show_ai_control_dialog)
        self.check_update_action = QAction("检测更新", self, triggered=self.show_update_dialog)
        self.feedback_action = QAction("扫码反馈", self, triggered=self.show_feedback_dialog)
        return button

    def show_settings_dialog(self):
        """重复点击回到同一个窗口，不重复建立信号连接。"""
        if self.settings_dialog is None:
            self.settings_dialog = SettingsDialog(self)
        self.settings_dialog.showNormal()
        self.settings_dialog.raise_()
        self.settings_dialog.activateWindow()

    def load_theme(self):
        """外观设置损坏时使用默认外观，不覆盖原件或中断启动。"""
        try:
            theme, layout = self.settings_store.load_appearance()
        except (OSError, ValueError) as exc:
            LOGGER.warning("读取界面风格失败：%s", exc)
            theme, layout = DEFAULT_THEME, DEFAULT_LAYOUT
        self._apply_layout(layout, theme)

    def change_layout(self, layout):
        """切换同一个工作区的排布，不重建协议控件、串口和后台任务。"""
        if layout == self.ui_layout or layout not in LAYOUTS:
            return
        self._apply_layout(layout, self.theme)
        self._save_preference(self.settings_store.save_layout, layout)

    def _apply_layout(self, layout, theme):
        """在一次重绘中完成布局和色板切换，避免显示中间位置。"""
        was_enabled = self.updatesEnabled()
        self.setUpdatesEnabled(False)
        try:
            self.ui_layout = layout
            self.workspace_layout.set_modern(layout == "modern")
            self._apply_theme(theme)
            self._schedule_preview_fit()
        finally:
            self.setUpdatesEnabled(was_enabled)

    def change_theme(self, theme):
        """点击后立即生效；保存失败时仍可在本次运行中使用。"""
        if theme == self.theme:
            return
        self._apply_theme(theme)
        self._save_preference(self.settings_store.save_theme, theme)

    def _save_preference(self, save, value):
        """只在用户操作后写入偏好；只读环境保留会话内的选择。"""
        try:
            save(value)
        except (OSError, ValueError) as exc:
            LOGGER.warning("保存界面风格失败：%s", exc)
            self.status_bar.showMessage("界面风格未能保存，仅本次生效", 6000)

    def _apply_theme(self, theme):
        """只刷新显示层，不切换协议、重新生成帧或修改发送任务。"""
        self.theme_colors = colors = appearance_colors(theme, self.ui_layout)
        self.theme = theme
        # 首次显示前 Qt 会延后控件样式初始化；先完成旧样式，避免重排后沿用旧背景与边距。
        if not self.isVisible() and self.styleSheet():
            self.ensurePolished()
        self.setStyleSheet(soft_glass_stylesheet(theme, self.ui_layout))
        self.tools_btn.setIcon(ui_icon("settings", colors["tool_icon"]))
        if not self.ai_status_btn.isHidden():
            self._refresh_ai_status_icon()
        for button, name in (
            (self.refresh_ports_btn, "refresh"), (self.frame_config_btn, "file"),
            (self.clear_history_btn, "trash"), (self.frame_preview.copy_button, "copy"),
        ):
            icon = (ui_icon(name, colors["tool_icon"]) if self.ui_layout == "modern"
                    else button_icon(name, disabled_color=colors["button_icon_disabled"]))
            button.setIcon(icon)
        self.workspace_layout.refresh_header()
        self.frame_preview.set_colors(colors)
        self.history_view.history_model.set_colors(colors)
        if self.settings_dialog is not None:
            self.settings_dialog.set_theme(theme)

    def capture_configuration(self):
        """读取当前界面为独立配置，不保存串口身份、授权信息和自动发送开关。"""
        scenario = self.configuration_scenario_id()
        state = self._active_status()
        return validate_config({
            "schema": 1, "app_id": APP_ID,
            "remember": self.remember_settings_action.isChecked(),
            "protocol": self.current_protocol, "baud_rate": int(self.baud_combo.currentText()),
            "tosc_us": self.tosc_spin.value(), "interval_ms": self.interval_spin.value(),
            "scenario_id": scenario, "status": asdict(state),
            "custom_frame": self.custom_frame_data, "packet_sequences": self.packet_sequence_frames,
        })

    def apply_configuration(self, data):
        """先完整校验再应用配置；正在发送时拒绝导入，不影响在途协议帧。"""
        data = validate_config(data)
        if self.serial_manager.is_connected or self.serial_manager.is_cyclic_sending() or self.serial_manager.is_write_pending():
            raise ValueError("请先停止发送并断开串口，再导入配置；导入后不会自动重连")
        protocol = data["protocol"]
        # 恢复时同时更新协议下拉框，避免显示默认瑞轮、实际按保存协议组帧。
        with QSignalBlocker(self.protocol_combo):
            self.protocol_combo.setCurrentText(protocol)
        self.on_protocol_changed(protocol)
        self.baud_combo.setCurrentText(str(data["baud_rate"]))
        self.tosc_spin.setValue(data["tosc_us"])
        self.interval_spin.setValue(data["interval_ms"])
        self.current_status = StatusBits(**data["status"])
        spec = get_protocol_ui_spec(self.current_protocol)
        getattr(self, spec.status_writer)()
        self.packet_sequence_frames = data["packet_sequences"]
        if data["scenario_id"] == 4:
            self.set_original_frame(data["custom_frame"])
            return
        self.scenario_group.button(data["scenario_id"]).setChecked(True)
        self.on_scenario_changed()

    def load_remembered_configuration(self):
        """只恢复用户明确开启记忆的本机配置，损坏配置保留原件并回到默认值。"""
        self._settings_loaded = False
        try:
            data = self.settings_store.load()
            if data is not None:
                self._settings_loaded = True
                if data["remember"]:
                    self.apply_configuration(data)
                    self.remember_settings_action.setChecked(True)
        except (OSError, ValueError) as exc:
            LOGGER.warning("加载配置失败：%s", exc)
            self.status_bar.showMessage(f"本机配置未加载，使用默认设置：{exc}", 8000)

    def save_remembered_configuration(self):
        """关闭时保存用户选择，未开启记忆且没有旧配置时不新建文件。"""
        if not (self.remember_settings_action.isChecked() or self._settings_loaded):
            return
        try:
            self.settings_store.save(self.capture_configuration())
        except (OSError, ValueError) as exc:
            LOGGER.warning("保存配置失败：%s", exc)
            self.status_bar.showMessage(f"本机配置未保存：{exc}", 5000)

    def import_configuration(self):
        """由用户选择配置文件；验证失败时不改当前配置、不启动串口。"""
        path, _ = QFileDialog.getOpenFileName(self, "导入一线通配置", "", "配置文件 (*.json)")
        if not path:
            return
        try:
            self.apply_configuration(read_config(path))
            self.status_bar.showMessage("配置已导入；串口不会自动连接或开始发送", 5000)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "导入失败", str(exc))

    def export_configuration(self):
        """导出可复用参数，保存对话框负责确认已有目标文件的覆盖。"""
        path, _ = QFileDialog.getSaveFileName(self, "导出一线通配置", "一线通配置.json", "配置文件 (*.json)")
        if not path:
            return
        try:
            write_config(path, self.capture_configuration())
            self.status_bar.showMessage("配置已导出，不包含授权信息", 5000)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "导出失败", str(exc))

    def export_diagnostic_report(self):
        """仅导出参数和统计白名单，不导出机器标识、客户目录或原始日志。"""
        path, _ = QFileDialog.getSaveFileName(self, "导出脱敏诊断", "一线通诊断.json", "诊断文件 (*.json)")
        if not path:
            return
        try:
            export_diagnostics(path, self.current_protocol, self.serial_manager.get_port_status(), self._recovery_notice)
            self.status_bar.showMessage("脱敏诊断已导出，不含授权文件或客户目录", 5000)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "导出失败", str(exc))

    def show_recovery_guidance(self):
        """恢复只提供受验证记录的说明，绝不自动删除锁或恢复未知文件。"""
        self.refresh_recovery_notice()
        QMessageBox.information(self, "升级恢复指引", self._recovery_notice or "未检测到本工具的未完成升级记录。")
