#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新版工作区专用色板和样式。继承通用对话框、输入框和状态提示规则。"""

from string import Template


MODERN_OVERRIDES = {
    "light": {
        "window": "#ffffff", "card": "#f3f6fb", "data_text": "#181d27", "data_secondary": "#545f70",
        "tool": "#ffffff", "tool_icon": "#4e596c", "accent_blue": "#2056ce",
        "primary": "#285ee2", "primary_hover": "#1d51d2", "primary_pressed": "#1743b6",
        "separator": "#dfe5ee", "input_border": "#ced6e2", "border": "#dce2eb",
        "tab": "#424c5d", "tab_hover": "#e8eef9", "check": "#285ee2", "muted": "#626e80",
        "disabled": "#e8edf4", "disabled_text": "#778397", "grip": "#b7c0cd",
        "changed_row": "#e5edff", "latest_row": "#eff4ff", "changed_border": "#94b5ff",
        "connected": "#37ba69", "hover": "#edf2fa", "pressed": "#dfe8f8",
    },
    "dark": {
        "window": "#151920", "data_background": "#151920", "card": "#202630",
        "tool": "#272e39", "tool_icon": "#bbc6d6", "data_text": "#edf1f8", "data_secondary": "#acb6c8",
        "accent_blue": "#94b6ff", "primary": "#3063dc", "primary_hover": "#3b6eeb",
        "primary_pressed": "#2753b8", "input_border": "#414b5a", "separator": "#343d4c",
        "tab": "#bac3d1", "check": "#598ef3", "changed_row": "#243a64", "changed_border": "#5276bb",
        "latest_row": "#202c41", "connected": "#5ad48a", "muted": "#a9b4c4",
    },
}

MODERN_STYLE = Template("""
    QFrame#windowActionBar {
        border-bottom: 1px solid $separator;
        background: $window;
    }
    QWidget#controlPanel, QScrollArea#controlPanelScroll {
        background: $card;
    }
    QWidget#monitorPanel {
        background: $window;
    }
    QGroupBox[card="true"] {
        background: transparent;
        border: none;
        padding: 0;
        margin: 0;
        font-weight: normal;
    }
    QWidget#workspace QLabel, QWidget#workspace QRadioButton, QWidget#workspace QCheckBox,
    QWidget#workspace QComboBox, QWidget#workspace QSpinBox, QWidget#workspace QDoubleSpinBox,
    QWidget#workspace QPushButton, QFrame#windowActionBar QPushButton {
        font-size: 10pt;
    }
    QWidget#workspace QLabel[paneTitle="true"] {
        font-size: 13pt;
        font-weight: bold;
    }
    QWidget#workspace QLabel#sendStatistics {
        font-size: 9pt;
        color: $data_secondary;
        border-top: 1px solid $separator;
        padding-top: 9px;
    }
    QFrame#windowActionBar QPushButton, QToolButton#toolsButton,
    QPushButton#clearHistoryButton:enabled, QPushButton#copyFrame, QPushButton#byteDetails {
        color: $tool_icon;
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px 8px;
    }
    QFrame#windowActionBar QPushButton#connectButton[visualRole="secondary"] {
        background: transparent;
        border: 1px solid transparent;
        color: $data_text;
        font-weight: normal;
    }
    QFrame#windowActionBar QPushButton#connectButton[visualRole="primary"] {
        color: $accent_blue;
        background: $running_bg;
        border: 1px solid transparent;
    }
    QFrame#windowActionBar QPushButton:hover, QToolButton#toolsButton:hover,
    QFrame#windowActionBar QPushButton#connectButton[visualRole]:hover,
    QPushButton#clearHistoryButton:hover, QPushButton#copyFrame:hover, QPushButton#byteDetails:hover {
        background: $hover;
        border-color: $border;
    }
    QWidget#controlPanel QPushButton, QGroupBox#serialFields QPushButton {
        background: $tool;
        color: $data_text;
        border: 1px solid $input_border;
        border-radius: 6px;
        padding: 6px 10px;
        min-height: 21px;
    }
    QWidget#controlPanel QPushButton:hover, QGroupBox#serialFields QPushButton:hover {
        background: $hover;
        border-color: $indicator_border;
    }
    QWidget#controlPanel QPushButton:pressed {
        background: $pressed;
    }
    QWidget#controlPanel QPushButton[visualRole="primary"] {
        color: $button_icon;
        background: $primary;
        border-color: $primary;
    }
    QWidget#controlPanel QPushButton[visualRole="primary"]:hover {
        background: $primary_hover;
    }
    QWidget#controlPanel QPushButton[visualRole="primary"]:pressed {
        background: $primary_pressed;
    }
    QWidget#controlPanel QPushButton:disabled, QWidget#controlPanel QPushButton[visualRole]:disabled {
        color: $disabled_text;
        background: $disabled;
        border-color: $separator;
    }
    QWidget#controlPanel QComboBox, QWidget#controlPanel QSpinBox, QWidget#controlPanel QDoubleSpinBox {
        min-height: 22px;
        background: $tool;
        border-radius: 5px;
    }
    QWidget#controlPanel QComboBox:disabled, QWidget#controlPanel QSpinBox:disabled,
    QWidget#controlPanel QDoubleSpinBox:disabled {
        background: $disabled;
    }
    QRadioButton[segment="true"] {
        color: $tab;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 6px 5px;
        spacing: 0;
    }
    QRadioButton[segment="true"]::indicator {
        width: 0;
        height: 0;
        border: none;
        image: none;
    }
    QRadioButton[segment="true"]:hover {
        background: $tab_hover;
    }
    QRadioButton[segment="true"]:checked {
        background: $tool;
        color: $accent_blue;
        border-color: $separator;
    }
    QWidget#controlPanel QTabBar {
        font-size: 10pt;
    }
    QWidget#controlPanel QTabBar::tab {
        padding: 9px 3px;
        margin: 0;
    }
    QTabBar QToolButton {
        background: $tool;
        color: $data_text;
        border: 1px solid $border;
    }
    QWidget#controlPanel QTabWidget::pane {
        border-top: 1px solid $separator;
    }
    QWidget#controlPanel QTabWidget::tab-bar {
        alignment: left;
    }
    QWidget#controlPanel QTabBar::tab:selected {
        color: $data_text;
    }
    QWidget#controlPanel QPushButton:focus, QRadioButton[segment="true"]:focus,
    QPushButton#byteDetails:focus, QPushButton#serialSummary:focus {
        border-color: $accent_blue;
    }
    QTableView#sendHistoryTable {
        border: none;
        background: $window;
        font-size: 10pt;
    }
    QWidget#monitorPanel QSplitter::handle:vertical {
        background: $window;
        border-top: 1px solid $separator;
    }
    QStatusBar {
        color: $data_secondary;
        background: $window;
        border: none;
    }
    QStatusBar QLabel {
        color: $muted;
    }
""")
