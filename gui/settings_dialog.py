#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立设置页：外观即时预览，测试配置、诊断和更新沿用主窗口的动作。"""

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QRadioButton,
    QSizePolicy, QToolButton, QVBoxLayout,
)

from app_info import APP_VERSION
from gui.soft_theme import appearance_colors
from gui.ui_icons import theme_preview_icon, ui_icon


class ThemeChoice(QRadioButton):
    """整张预览卡均可点击，同时保留单选按钮的键盘操作。"""

    def hitButton(self, point):
        """将图标与留白纳入点击范围。"""
        return self.rect().contains(point)


class SettingsDialog(QDialog):
    """单页非模态设置，不阻挡主界面手动停止发送。"""

    def __init__(self, window):
        """只绑定已有动作，打开页面不触发导入、连接或检测更新。"""
        super().__init__(window)
        self.setObjectName("settingsDialog")
        self.setWindowTitle("设置")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(546)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(22, 18, 22, 18)
        self._layout.setSpacing(10)
        self._icons = []

        # 两组选择独立互斥。用 clicked 避免启动回显或同步时重复保存外观。
        layout_choices = QHBoxLayout()
        layout_group = QButtonGroup(self)
        self.layout_buttons = {}
        for key, label in (("modern", "新版界面"), ("classic", "经典界面")):
            choice = ThemeChoice(label)
            choice.setProperty("layoutChoice", True)
            choice.setCursor(Qt.PointingHandCursor)
            choice.clicked.connect(lambda checked, name=key: window.change_layout(name))
            layout_group.addButton(choice)
            self.layout_buttons[key] = choice
            layout_choices.addWidget(choice)
        self._section("界面布局", layout_choices)

        choices = QHBoxLayout()
        theme_group = QButtonGroup(self)
        self.theme_buttons = {}
        for key, label in (("light", "浅色模式"), ("dark", "深色模式")):
            choice = ThemeChoice(label)
            choice.setCursor(Qt.PointingHandCursor)
            theme_group.addButton(choice)
            choice.setIconSize(QSize(76, 46))
            choice.clicked.connect(lambda checked, name=key: window.change_theme(name))
            self.theme_buttons[key] = choice
            choices.addWidget(choice, 1)
        self._layout.addLayout(choices)

        remember = window.remember_settings_action
        self.remember_checkbox = QCheckBox(remember.text())
        self.remember_checkbox.setChecked(remember.isChecked())
        self.remember_checkbox.setToolTip("退出时保存测试配置；下次启动不会自动连接或发送")
        self.remember_checkbox.toggled.connect(remember.setChecked)
        remember.toggled.connect(self.remember_checkbox.setChecked)
        self._section("测试配置", self.remember_checkbox)
        self._actions((window.import_action, "import"), (window.export_action, "export"))

        self._section("诊断与连接")
        self._actions((window.diagnostic_action, "file"), (window.recovery_action, "recovery"),
                      (window.ai_interface_action, "robot"))

        version = QLabel(f"V{APP_VERSION}")
        version.setProperty("muted", True)
        self._section("更新与反馈", version)
        self._actions((window.check_update_action, "refresh"), (window.feedback_action, "qr"))

        self._layout.addStretch()
        close_button = QPushButton("完成")
        close_button.setAutoDefault(False)
        close_button.clicked.connect(self.accept)
        self._layout.addWidget(close_button, 0, Qt.AlignRight)
        self.set_theme(window.theme)

    def _section(self, title, trailing=None):
        """标题行右侧只放本组的选项或版本号。"""
        if self._layout.count():
            self._layout.addSpacing(3)
        row = QHBoxLayout()
        heading = QLabel(title)
        heading.setProperty("sectionTitle", True)
        row.addWidget(heading)
        row.addStretch()
        if isinstance(trailing, QHBoxLayout):
            row.addLayout(trailing)
        elif trailing is not None:
            row.addWidget(trailing)
        self._layout.addLayout(row)

    def _actions(self, *actions):
        """将同类动作等宽排列，按钮和原动作共享启用状态及提示。"""
        row = QHBoxLayout()
        row.setSpacing(10)
        row_width = 44 + (len(actions) - 1) * row.spacing()
        for action, icon_name in actions:
            button = QToolButton()
            button.setDefaultAction(action)
            button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            button.setCursor(Qt.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            # Qt 的工具按钮允许省略中间文本，大字号时须为完整动作名称和图标留位。
            button.setMinimumWidth(self.fontMetrics().horizontalAdvance(action.text()) + 55)
            row_width += button.minimumWidth()
            row.addWidget(button, 1)
            self._icons.append((action, icon_name))
        self.setMinimumWidth(max(self.minimumWidth(), row_width))
        self._layout.addLayout(row)

    def set_theme(self, theme):
        """同步选中项与图标，程序设置选中项不会触发用户点击。"""
        layout = self.parentWidget().ui_layout
        self.layout_buttons[layout].setChecked(True)
        for key, choice in self.theme_buttons.items():
            choice.setIcon(theme_preview_icon(appearance_colors(key, layout)))
        self.theme_buttons[theme].setChecked(True)
        for action, name in self._icons:
            action.setIcon(ui_icon(name, appearance_colors(theme, layout)["tool_icon"]))
