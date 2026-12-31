#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗口的两种排布共用一套控件。布局切换不调用协议或发送接口。"""

from PyQt5.QtCore import QSize, Qt
from PyQt5.QtGui import QFont, QFontMetrics
from PyQt5.QtWidgets import QLabel, QPushButton, QRadioButton

from app_info import APP_NAME, APP_VERSION
from gui.ui_icons import ui_icon


class ScenarioButton(QRadioButton):
    """新版整段可点；经典版保留原单选按钮的点击范围。"""

    def hitButton(self, point):
        """分段按钮的留白也应响应点击。"""
        if self.property("segment"):
            return self.rect().contains(point)
        return super().hitButton(point)


class WorkspaceLayout:
    """只挪动已有控件，保持选择、焦点状态、信号绑定和每个布局的分栏比例。"""

    def __init__(self, window, root, header, content):
        """在窗口构造完毕、加载本机偏好前记录经典版位置。"""
        self.window = window
        self.root = root
        self.header = header
        self.content = content
        self.modern = None
        self._splits = {}
        self._port = None
        self._baud = None
        self._groups = {group: group.title() for group in (
            window.serial_group, window.scenario_panel, window.parameter_group,
            window.send_group, window.current_frame_group, window.history_group,
        )}
        self._serial = window.serial_group.layout()
        self._serial_cells = [(self._serial.itemAt(i).widget(), self._serial.getItemPosition(i))
                              for i in range(self._serial.count())]

        row = header.layout()
        self.mark = QLabel(header)
        self.title = QLabel(APP_NAME, header)
        self.title.setObjectName("windowActionTitle")
        self.version = QLabel(f"V{APP_VERSION}", header)
        self.version.setProperty("muted", True)
        self.version.setToolTip(window.version_label.text())
        window.status_bar.messageChanged.connect(self._display_message)
        for i, widget in enumerate((self.mark, self.title, self.version)):
            row.insertWidget(i, widget)
        self.summary = QPushButton(header)
        self.summary.setObjectName("serialSummary")
        self.summary.setCheckable(True)
        self.summary.setAccessibleName("串口配置")
        self.summary.setCursor(Qt.PointingHandCursor)
        row.insertWidget(row.indexOf(window.tools_btn), self.summary)
        self.summary.toggled.connect(self._toggle_serial)
        window.port_combo.currentIndexChanged.connect(self.refresh_header)
        window.baud_combo.currentTextChanged.connect(self.refresh_header)
        window.tosc_spin.valueChanged.connect(self.refresh_header)

        self.history_title = QLabel("发送历史", window.history_group)
        self.history_title.setProperty("paneTitle", True)
        window.history_controls.insertWidget(0, self.history_title)
        window.send_statistics_label.setObjectName("sendStatistics")
        for button in (window.clear_history_btn, window.frame_preview.copy_button, window.tools_btn):
            button.setAccessibleName(button.text())
            button.setToolTip(button.toolTip() or button.text())

    def set_connected_port(self, name):
        """已连接时按实际端口显示，避免热插拔刷新候选列表导致摘要错位。"""
        self._port = name
        self._baud = getattr(self.window.serial_manager.serial_port, "baudrate", None) if name else None
        if name and self.modern:
            self.summary.setChecked(False)
        self.refresh_header()

    def _toggle_serial(self, expanded):
        """用顶部下拉区域容纳原有串口控件，不创建额外窗口或连接。"""
        self.window.serial_group.setVisible(not self.modern or expanded)
        self.refresh_header()

    def refresh_header(self, *_):
        """根据端口、当前配色和展开状态更新摘要，不扫描或操作串口。"""
        if not self.modern:
            return
        w = self.window
        colors = w.theme_colors
        port = self._port or w.port_combo.currentData() or "选择串口"
        baud = self._baud or w.baud_combo.currentText()
        arrow = "⌃" if self.summary.isChecked() else "⌄"
        self.summary.setText(f"{port}  ·  {baud}  ·  {w.tosc_spin.value()} μs   {arrow}")
        self.summary.setToolTip(f"{w.connection_status.text()} · 点击配置串口、波特率与 Tosc")
        self.summary.setIcon(ui_icon("dot", colors["connected" if self._port else "muted"]))
        self.mark.setPixmap(ui_icon("pulse", colors["accent_blue"], 23).pixmap(23, 23))

    def set_modern(self, modern):
        """切换布局时只重排一次；经典版恢复原卡片、串口区和垂直预览。"""
        if self.modern == modern:
            return
        w = self.window
        if self.modern is not None:
            self._splits[self.modern] = (w.main_splitter.sizes(), w.monitor_splitter.sizes(),
                                         w._monitor_user_sized)
        self.modern = modern
        self.header.setFixedHeight(50 if modern else 34)
        for item in (self.mark, self.title, self.version, self.summary, self.history_title):
            item.setVisible(modern)
        for group, title in self._groups.items():
            group.setTitle("" if modern else title)
            group.layout().setContentsMargins(*(0, 0, 0, 0) if modern else (12, 12, 12, 10))
        self.content.setContentsMargins(*(0, 0, 0, 0) if modern else (14, 10, 14, 10))
        w.control_panel.layout().setContentsMargins(*(22, 20, 22, 20) if modern else (0, 0, 0, 0))
        w.control_panel.layout().setSpacing(16 if modern else 10)
        w.main_splitter.setHandleWidth(5 if modern else 10)
        # 按新版控件实际字号预留宽度，防止大字体下“数据自定义”和毫秒时间戳被截断。
        font = QFont(w.font())
        font.setPointSize(10)
        metrics = QFontMetrics(font)
        widths = [metrics.horizontalAdvance(b.text()) + 14 for b in w.scenario_group.buttons()]
        for widget in (w.control_panel, w.control_scroll):
            widget.setMinimumWidth(max(415, sum(widths) + 64) if modern else 470)
        self._place_serial(modern)
        self._place_scenarios(modern, widths)
        self._place_send_buttons(modern)
        self._place_monitor(modern, metrics)
        w.status_tabs.apply_layout(modern)
        # 仅隐藏角标仍会占用 Qt 页签宽度。新版将手工帧提示留在参数页底部。
        if modern:
            w.status_tabs.setCornerWidget(None, Qt.TopRightCorner)
            w.parameter_group.layout().insertWidget(1, w.parameter_mode_label, 0, Qt.AlignLeft)
        else:
            w.parameter_group.layout().removeWidget(w.parameter_mode_label)
            w.status_tabs.setCornerWidget(w.parameter_mode_label, Qt.TopRightCorner)
            w.parameter_mode_label.show()
        w.parameter_hint.setVisible(False)
        w._refresh_parameter_mode()
        defaults = ([460, 740], [310, 440], False) if modern else ([570, 570], [470, 230], False)
        widths, heights, w._monitor_user_sized = self._splits.get(modern, defaults)
        w.main_splitter.setSizes(widths)
        w.monitor_splitter.setSizes(heights)
        w.measurement_hint.setVisible(not modern)
        w.version_label.setVisible(not modern)
        self._display_message(w.status_bar.currentMessage())

    def _display_message(self, text):
        """常态省去重复版本栏，仍显示校验、错误和更新恢复等提示。"""
        self.window.status_bar.setVisible(not self.modern or bool(text and text != "就绪"))

    def _place_serial(self, modern):
        """复用选择、刷新、波特率与 Tosc 控件，始终直接提供连接和断开按钮。"""
        w = self.window
        grid = self._serial
        for widget, _ in self._serial_cells:
            grid.removeWidget(widget)
        if modern:
            self.root.insertWidget(1, w.serial_group)
            row = self.header.layout()
            row.insertWidget(row.indexOf(w.tools_btn), w.connect_btn)
            grid.setContentsMargins(20, 9, 20, 9)
            grid.setColumnMinimumWidth(0, 0)
            grid.setColumnMinimumWidth(2, 0)
            for column, (widget, _) in enumerate(self._serial_cells):
                if widget not in (w.connect_btn, w.connection_status):
                    grid.addWidget(widget, 0, column)
        else:
            w.control_panel.layout().insertWidget(0, w.serial_group)
            grid.setColumnMinimumWidth(0, 96)
            grid.setColumnMinimumWidth(2, 88)
            for widget, position in self._serial_cells:
                grid.addWidget(widget, *position)
        w.connect_btn.show()
        w.connection_status.setVisible(not modern)
        w.serial_group.setVisible(not modern or self.summary.isChecked())

    def _place_scenarios(self, modern, widths):
        """保持原单选组和点击槽，只把帧配置入口移动到协议右侧。"""
        w = self.window
        w.protocol_row.itemAt(0).widget().setVisible(not modern)
        w.scenario_row.setSpacing(5 if modern else -1)
        for radio, width in zip(w.scenario_group.buttons(), widths):
            radio.setProperty("segment", modern)
            radio.setMinimumWidth(width if modern else 0)
        w.scenario_panel.layout().setSpacing(14 if modern else 8)
        w.frame_config_btn.setFixedWidth(92 if modern else 150)
        if modern:
            w.protocol_row.addWidget(w.frame_config_btn)
        else:
            w.frame_row.insertWidget(1, w.frame_config_btn)

    def _place_send_buttons(self, modern):
        """包组和单帧的按钮分别保留，进行中的停止操作不会收进菜单。"""
        w = self.window
        grid = w.send_group.layout()
        grid.setVerticalSpacing(12 if modern else 7)
        grid.setHorizontalSpacing(12 if modern else 8)
        pairs = ((w.single_send_btn, w.cyclic_send_btn), (w.packet_sequence_btn, w.packet_sequence_send_btn))
        for row, pair in enumerate(reversed(pairs) if modern else pairs, 1):
            for column, button in enumerate(pair):
                grid.addWidget(button, row, column)
        label = w.interval_row.itemAt(0).widget()
        label.setText("发送间隔" if modern else "发送间隔 (ms):")
        w.interval_spin.setFixedWidth(116 if modern else 175)
        w.interval_spin.setSuffix(" ms" if modern else "")
        if modern:
            w.interval_row.addWidget(w.interval_spin)
            w.history_group.layout().addWidget(w.send_statistics_label)
        else:
            w.interval_row.insertWidget(1, w.interval_spin)
            w.statistics_row.addWidget(w.send_statistics_label, 1)
        w.send_statistics_label.show()

    def _place_monitor(self, modern, metrics):
        """原表格模型始终保留，切换视图不会丢历史、复制内容和错误提示。"""
        w = self.window
        w.frame_preview.set_modern(modern)
        w.tools_btn.setToolButtonStyle(Qt.ToolButtonIconOnly if modern else Qt.ToolButtonTextBesideIcon)
        for button in (w.clear_history_btn, w.frame_preview.copy_button):
            button.setIconSize(QSize(19, 19) if modern else QSize(16, 16))
            button.setText("" if modern else button.accessibleName())
        if modern:
            w.history_controls.addWidget(w.clear_history_btn)
            w.current_frame_group.layout().setContentsMargins(16, 20, 22, 6)
            w.history_group.layout().setContentsMargins(16, 8, 22, 12)
        else:
            w.history_controls.insertWidget(1, w.clear_history_btn)
        w.history_view.horizontalHeader().setVisible(not modern)
        w.history_view.setShowGrid(not modern)
        timestamp_width = metrics.horizontalAdvance("00:00:00.000") + 16
        w.history_view.horizontalHeader().resizeSection(0, max(126, timestamp_width) if modern else 110)
        w.history_view.horizontalHeader().resizeSection(1, 85 if modern else 70)
        w.history_view.verticalHeader().setDefaultSectionSize(36 if modern else 28)
        w.history_view._refresh_empty_state()
