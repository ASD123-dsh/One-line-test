#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""浅色与深色共用布局和语义颜色，按主窗口独立应用。"""

from string import Template

from PyQt5.QtWidgets import QGroupBox

from app_paths import resource_path
from app_settings import DEFAULT_THEME
from gui.modern_theme import MODERN_STYLE, MODERN_OVERRIDES

PALETTE = {
    "caption_start": "#f0f0f0", "caption_end": "#f0f0f0", "caption_text": "#202020",
    "data_background": "#ffffff", "data_text": "#202020", "data_secondary": "#404040",
    "changed_row": "#fff2cc", "latest_row": "#e9f5e9", "error_row": "#fdeaea",
    "error_text": "#a12622", "warning_text": "#7c5900", "accent_blue": "#1267c5",
    "connected": "#4caf50", "disconnected": "#e53935", "grip": "#a0a0a0",
    "badge_ready": "#2e7d32", "badge_running": "#1267c5", "badge_error": "#c62828",
    "badge_muted": "#666666",
    "button_icon": "#ffffff", "button_icon_disabled": "#707070",
    "window": "#f0f0f0", "card": "#f0f0f0", "separator": "#d0d0d0",
    "border": "#cccccc", "input_border": "#bdbdbd", "indicator_border": "#b0b0b0",
    "tool": "#fafafa", "tool_icon": "#263c4b", "hover": "#e8e8e8", "pressed": "#d8d8d8",
    "primary": "#4caf50", "primary_hover": "#45a049", "primary_pressed": "#388e3c",
    "danger": "#f44336", "disabled": "#cccccc", "disabled_text": "#808080",
    "muted": "#707070", "header": "#eeeeee", "selection": "#cce4f7", "grid": "#e5e5e5",
    "tab": "#606060", "tab_hover": "#e4e4e4", "divider": "#d5d5d5",
    "badge_warning": "#8a5700", "ready_bg": "#e8f5e9", "running_bg": "#e7f0fa",
    "warning_bg": "#fff3e0", "error_bg": "#ffebee", "changed_border": "#e0c878",
    "check": "#1267c5", "settings_bg": "#f5f6f8", "settings_surface": "#ffffff",
}

DARK_PALETTE = {
    "caption_start": "#232930", "caption_end": "#232930", "caption_text": "#e5e9ef",
    "data_background": "#191e25", "data_text": "#e5e9ef", "data_secondary": "#c0cad6",
    "changed_row": "#493a20", "latest_row": "#1c3a33", "error_row": "#48282f",
    "error_text": "#ffaca8", "warning_text": "#f8cc7a", "accent_blue": "#80baff",
    "connected": "#63d596", "disconnected": "#ff847d", "grip": "#758296",
    "badge_ready": "#82e0aa", "badge_running": "#91c6ff", "badge_error": "#ffaca8",
    "badge_muted": "#bac4d0", "button_icon": "#ffffff", "button_icon_disabled": "#9ba7b6",
    "window": "#191d23", "card": "#232930", "separator": "#3b434e",
    "border": "#3e4855", "input_border": "#505b6a", "indicator_border": "#728297",
    "tool": "#2b333e", "tool_icon": "#d5e1ed", "hover": "#343e4b", "pressed": "#414e5f",
    "primary": "#20734f", "primary_hover": "#27835b", "primary_pressed": "#175d42",
    "danger": "#ab393f", "disabled": "#343c47", "disabled_text": "#98a4b4",
    "muted": "#a5b1c1", "header": "#2b333e", "selection": "#305379", "grid": "#343f4d",
    "tab": "#b9c4d0", "tab_hover": "#303944", "divider": "#3a4553",
    "badge_warning": "#ffcf87", "ready_bg": "#203f33", "running_bg": "#233d5b",
    "warning_bg": "#473923", "error_bg": "#48282f", "changed_border": "#b28c40",
    "check": "#216dba", "settings_bg": "#1a1f26", "settings_surface": "#272f39",
}

THEME_COLORS = {"light": PALETTE, "dark": DARK_PALETTE}
MODERN_COLORS = {key: {**colors, **MODERN_OVERRIDES[key]} for key, colors in THEME_COLORS.items()}


def appearance_colors(theme, layout):
    """按布局选择配色，绝不改写经典版共享色板。"""
    return (MODERN_COLORS if layout == "modern" else THEME_COLORS)[theme]


def window_colors(widget):
    """自绘控件在绘制时获取所属窗口的配色，避免覆盖其他窗口或缓存。"""
    return getattr(widget.window(), "theme_colors", PALETTE)


class PaletteCard(QGroupBox):
    """保留现有分组入口与几何；恢复 Qt 标题绘制，不再叠加深色标题条。"""


def set_visual_property(widget, name, value):
    """按角色刷新样式；属性未变时不重复重绘，避免干扰高频发送界面。"""
    if widget.property(name) == value:
        return
    widget.setProperty(name, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


def set_badge_tone(widget, tone):
    """统一连接、只读与发送提示的状态色，保留原状态文本与行为。"""
    set_visual_property(widget, "badgeTone", tone)


def soft_glass_stylesheet(theme=DEFAULT_THEME, layout="classic"):
    """共用原有尺寸规则，资源路径最后代入，避免特殊路径被当作颜色变量。"""
    colors = appearance_colors(theme, layout)
    base = _STYLESHEET.substitute(
        colors,
        check_path=resource_path("img", "ui", "check.svg").replace("\\", "/"),
        radio_path=resource_path("img", "ui", "radio.svg").replace("\\", "/"),
        up_path=resource_path("img", "ui", "chevron-up.svg").replace("\\", "/"),
        down_path=resource_path("img", "ui", "chevron-down.svg").replace("\\", "/"),
    )
    return base + (MODERN_STYLE.substitute(colors) if layout == "modern" else "")


_STYLESHEET = Template("""
        QMainWindow, QDialog
        {
            background: $window;
            color: $data_text;
        }
        QWidget#workspace, QWidget#controlPanel, QWidget#monitorPanel,
        QWidget#protocolPage, QWidget#framePreview, QWidget#historyEmptyState,
        QScrollArea#protocolPageScroll,
        QScrollArea#protocolPageScroll > QWidget > QWidget,
        QScrollArea#controlPanelScroll, QScrollArea#controlPanelScroll > QWidget
        {
            background: transparent;
        }
        QFrame#windowActionBar
        {
            background: $window;
            border-bottom: 1px solid $separator;
        }
        QLabel#windowActionTitle
        {
            color: $data_text;
            font-size: 11pt;
            font-weight: bold;
        }
        QToolButton#aiStatusButton
        {
            color: $badge_muted;
            background: $hover;
            border: 1px solid transparent;
            border-radius: 5px;
            padding: 3px 8px;
            min-height: 18px;
        }
        QToolButton#aiStatusButton[badgeTone="ready"]
        {
            color: $badge_ready;
            background: $ready_bg;
        }
        QToolButton#aiStatusButton[badgeTone="running"]
        {
            color: $accent_blue;
            background: $running_bg;
        }
        QToolButton#aiStatusButton[badgeTone="warning"]
        {
            color: $badge_warning;
            background: $warning_bg;
        }
        QToolButton#aiStatusButton:hover
        {
            border-color: $indicator_border;
        }
        QLabel
        {
            color: $data_text;
            background: transparent;
        }
        QLabel[muted="true"]
        {
            color: $muted;
        }
        QGroupBox
        {
            background: transparent;
            border: none;
            margin-top: 11px;
            padding-top: 10px;
            font-weight: bold;
            color: $data_text;
        }
        QGroupBox[card="true"]
        {
            background: $card;
            border: 1px solid $border;
            border-radius: 7px;
            margin-top: 8px;
            padding-top: 10px;
        }
        QGroupBox::title
        {
            subcontrol-origin: margin;
            left: 13px;
            padding: 0 5px;
        }
        QGroupBox[card="true"]::title
        {
            color: $data_text;
            background: $card;
        }
        QPushButton, QToolButton#toolsButton
        {
            min-height: 18px;
            padding: 3px 12px;
            color: $button_icon;
            background: $primary;
            border: 1px solid $primary;
            border-radius: 5px;
        }
        QPushButton:hover, QToolButton#toolsButton:hover
        {
            background: $primary_hover;
            border-color: $primary_hover;
        }
        QPushButton:pressed, QToolButton#toolsButton:pressed
        {
            background: $primary_pressed;
        }
        QPushButton[visualRole="primary"]
        {
            color: $button_icon;
            background: $primary;
            border-color: $primary;
            font-weight: bold;
        }
        QPushButton[visualRole="primary"]:hover
        {
            background: $primary_hover;
        }
        QPushButton[visualRole="primary"]:pressed
        {
            background: $primary_pressed;
        }
        QPushButton:disabled, QPushButton[visualRole="primary"]:disabled
        {
            color: $button_icon_disabled;
            background: $disabled;
            border-color: $disabled;
        }
        QPushButton#connectButton
        {
            padding-top: 6px;
            padding-bottom: 6px;
            font-weight: bold;
        }
        QPushButton#connectButton[visualRole="primary"]
        {
            color: $button_icon;
            background: $primary;
            border-color: $primary;
        }
        QPushButton#connectButton[visualRole="secondary"]
        {
            color: $button_icon;
            background: $danger;
            border-color: $danger;
        }
        QPushButton#clearHistoryButton:enabled
        {
            color: $button_icon;
            background: $primary;
            border-color: $primary;
        }
        QToolButton#toolsButton
        {
            color: $data_text;
            background: $tool;
            border-color: $input_border;
        }
        QToolButton#toolsButton:hover
        {
            background: $hover;
            border-color: $grip;
        }
        QToolButton#toolsButton:pressed
        {
            background: $pressed;
        }
        QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox
        {
            color: $data_text;
            background: $data_background;
            border: 1px solid $input_border;
            border-radius: 4px;
            padding: 3px 7px;
            min-height: 17px;
            selection-background-color: $selection;
            selection-color: $data_text;
        }
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus
        {
            border-color: $accent_blue;
        }
        QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled
        {
            color: $disabled_text;
            background: $header;
            border-color: $separator;
        }
        QComboBox::drop-down
        {
            width: 22px;
            border: none;
        }
        QComboBox
        {
            padding-right: 25px;
        }
        QComboBox::down-arrow
        {
            image: url("$down_path");
            width: 11px;
            height: 11px;
        }
        QSpinBox::up-button, QDoubleSpinBox::up-button
        {
            subcontrol-origin: border;
            subcontrol-position: top right;
            width: 19px;
            border: none;
            border-left: 1px solid $separator;
            border-top-right-radius: 4px;
            background: $header;
        }
        QSpinBox::down-button, QDoubleSpinBox::down-button
        {
            subcontrol-origin: border;
            subcontrol-position: bottom right;
            width: 19px;
            border: none;
            border-left: 1px solid $separator;
            border-bottom-right-radius: 4px;
            background: $header;
        }
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow
        {
            image: url("$up_path");
            width: 9px;
            height: 9px;
        }
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow
        {
            image: url("$down_path");
            width: 9px;
            height: 9px;
        }
        QCheckBox, QRadioButton
        {
            color: $data_text;
            spacing: 7px;
            font-weight: normal;
        }
        QCheckBox:disabled, QRadioButton:disabled
        {
            color: $disabled_text;
        }
        QCheckBox::indicator, QRadioButton::indicator
        {
            width: 14px;
            height: 14px;
            background: $data_background;
            border: 1px solid $indicator_border;
        }
        QCheckBox::indicator
        {
            border-radius: 3px;
        }
        QRadioButton::indicator
        {
            border-radius: 7px;
        }
        QCheckBox::indicator:checked
        {
            background: $check;
            border-color: $check;
            image: url("$check_path");
        }
        QRadioButton::indicator:checked
        {
            border-color: $accent_blue;
            image: url("$radio_path");
        }
        QCheckBox::indicator:checked:disabled
        {
            background: $grip;
            border-color: $grip;
        }
        QTabWidget::pane
        {
            border: none;
            background: transparent;
        }
        QTabBar::tab
        {
            color: $tab;
            background: transparent;
            border: none;
            border-bottom: 2px solid transparent;
            padding: 6px 9px;
            margin-right: 2px;
            font-weight: normal;
        }
        QTabBar::tab:selected
        {
            color: $accent_blue;
            border-bottom-color: $accent_blue;
            /* 保持同一字重，避免 Qt 5 高缩放下选中页签按旧字宽裁切首字。 */
            font-weight: normal;
        }
        QTabBar::tab:hover
        {
            background: $tab_hover;
        }
        QScrollArea
        {
            border: none;
        }
        QScrollBar:vertical
        {
            width: 9px;
            background: transparent;
            margin: 0;
        }
        QScrollBar::handle:vertical
        {
            background: $indicator_border;
            border-radius: 4px;
            min-height: 24px;
        }
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical
        {
            height: 0;
        }
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical
        {
            background: transparent;
        }
        QSplitter::handle
        {
            background: transparent;
        }
        QSplitter::handle:hover
        {
            background: $divider;
        }
        QTextEdit, QTableView, QListWidget, QComboBox QAbstractItemView
        {
            color: $data_text;
            background: $data_background;
            border: 1px solid $border;
            border-radius: 4px;
            selection-background-color: $selection;
            selection-color: $data_text;
            gridline-color: $grid;
        }
        QHeaderView::section
        {
            color: $data_text;
            background: $header;
            border: none;
            border-bottom: 1px solid $separator;
            padding: 5px 8px;
            font-weight: bold;
        }
        QLineEdit#frameHex
        {
            color: $data_text;
            background: $data_background;
            padding: 8px;
            font-family: Consolas;
            font-size: 12pt;
        }
        QLabel[badgeTone]
        {
            padding: 5px 9px;
            border-radius: 5px;
            font-weight: normal;
        }
        QLabel[badgeTone="muted"]
        {
            color: $badge_muted;
            background: $hover;
        }
        QLabel[badgeTone="ready"]
        {
            color: $badge_ready;
            background: $ready_bg;
        }
        QLabel[badgeTone="running"]
        {
            color: $accent_blue;
            background: $running_bg;
        }
        QLabel[badgeTone="warning"]
        {
            color: $badge_warning;
            background: $warning_bg;
        }
        QLabel[badgeTone="error"]
        {
            color: $badge_error;
            background: $error_bg;
        }
        QStatusBar
        {
            color: $data_text;
            background: $window;
            border-top: 1px solid $separator;
        }
        QStatusBar QLabel
        {
            color: $data_text;
        }
        QStatusBar QLabel[muted="true"]
        {
            color: $muted;
        }
        QWidget#historyEmptyState QLabel[muted="true"]
        {
            color: $disabled_text;
        }
        QTableView QScrollBar:vertical, QTextEdit QScrollBar:vertical
        {
            background: $data_background;
        }
        QTableView QScrollBar::handle:vertical, QTextEdit QScrollBar::handle:vertical
        {
            background: $indicator_border;
        }
        QLabel[sectionTitle="true"]
        {
            color: $data_text;
            font-weight: bold;
        }
        QFrame#parameterSectionHeader
        {
            background: transparent;
            border-bottom: 1px solid $divider;
        }
        QLabel#changeSwatch
        {
            background: $changed_row;
            border: 1px solid $changed_border;
            border-radius: 3px;
        }
        QStatusBar::item
        {
            border: none;
        }
        QMenu
        {
            color: $data_text;
            background: $data_background;
            border: 1px solid $input_border;
            padding: 5px;
        }
        QMenu::item
        {
            padding: 7px 18px;
        }
        QMenu::item:selected
        {
            background: $selection;
            border-radius: 3px;
        }
        QMenu::separator
        {
            height: 1px;
            background: $separator;
            margin: 4px;
        }
        QFrame#protocolSearchPopup
        {
            background: $data_background;
            border: 1px solid $input_border;
        }
        QListWidget#protocolSearchList
        {
            color: $data_text;
            background: $data_background;
            border: none;
            outline: none;
        }
        QListWidget#protocolSearchList::item
        {
            padding: 7px;
        }
        QListWidget#protocolSearchList::item:selected
        {
            color: $data_text;
            background: $selection;
            border-radius: 3px;
        }
        QDialog QScrollArea, QDialog QScrollArea > QWidget > QWidget
        {
            background: $window;
        }
        QScrollBar:horizontal
        {
            height: 9px;
            background: transparent;
            margin: 0;
        }
        QScrollBar::handle:horizontal
        {
            background: $indicator_border;
            border-radius: 4px;
            min-width: 24px;
        }
        QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal
        {
            width: 0;
        }
        QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal
        {
            background: transparent;
        }
        QDialog ByteEditor
        {
            background: $card;
            border: 1px solid $border;
        }
        QProgressBar
        {
            color: $data_text;
            background: $header;
            border: 1px solid $border;
            border-radius: 4px;
            text-align: center;
        }
        QProgressBar::chunk
        {
            background: $primary;
        }
        QDialog#settingsDialog
        {
            background: $settings_bg;
        }
        QDialog#settingsDialog QLabel[sectionTitle="true"]
        {
            font-size: 10pt;
        }
        QDialog#settingsDialog QRadioButton, QDialog#settingsDialog QToolButton
        {
            background: $settings_surface;
            border: 1px solid $separator;
            border-radius: 7px;
            color: $data_text;
            padding: 8px 10px;
            min-height: 23px;
        }
        QDialog#settingsDialog QRadioButton
        {
            spacing: 12px;
            min-height: 46px;
            padding: 12px 16px;
        }
        QDialog#settingsDialog QToolButton:hover, QDialog#settingsDialog QRadioButton:hover
        {
            background: $running_bg;
            border-color: $input_border;
        }
        QDialog#settingsDialog QToolButton:pressed
        {
            background: $selection;
        }
        QDialog#settingsDialog QToolButton:focus, QDialog#settingsDialog QRadioButton:focus
        {
            border-color: $accent_blue;
        }
        QDialog#settingsDialog QRadioButton:checked
        {
            background: $running_bg;
            border-color: $accent_blue;
            color: $accent_blue;
        }
        QDialog#settingsDialog QRadioButton[layoutChoice="true"]
        {
            min-height: 20px;
            padding: 5px 12px;
            spacing: 6px;
        }
        QDialog#settingsDialog QPushButton
        {
            min-width: 64px;
            padding: 6px 14px;
        }
""")
