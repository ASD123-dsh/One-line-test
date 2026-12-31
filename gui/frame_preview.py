#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读帧预览及复制组件，显示独立字节快照，不调用编码或发送接口。"""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont
from PyQt5.QtWidgets import (
    QAbstractItemView, QApplication, QHeaderView, QHBoxLayout, QLabel, QLineEdit,
    QAction, QPushButton, QScrollArea, QTabWidget, QTableWidget, QTableWidgetItem, QTextEdit, QVBoxLayout, QWidget,
)

from protocol.frame_utils import normalize_frame
from protocol.definitions import PROTOCOL_LISHEN_BMS
from gui.ui_icons import button_icon
from gui.byte_matrix import ByteMatrix
from gui.soft_theme import PALETTE


class FramePreview(QWidget):
    """把预览与历史中的实际写入帧区分开，保留原始文本视图兼容原有调用。"""

    def __init__(self, parent=None):
        """建立轻量表格，不启动额外计时器或动画。"""
        super().__init__(parent)
        self.setObjectName("framePreview")
        self._last_protocol = None
        self._last_frame = None
        self._last_descriptions = ()
        self._colors = PALETTE
        self._changed_rows = set()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        controls = QHBoxLayout()
        self.title = QLabel("当前待发送帧")
        self.title.setProperty("paneTitle", True)
        self.title.hide()
        controls.addWidget(self.title)
        self.byte_count = QLabel("-- 字节")
        controls.addWidget(self.byte_count)
        controls.addStretch()
        self.details = QPushButton("字节详情")
        self.details.setObjectName("byteDetails")
        self.details.setToolTip("切换横向预览和字节表格；右键可查看原始说明")
        self.details.clicked.connect(self._toggle_details)
        self.details.hide()
        controls.addWidget(self.details)
        self.copy_button = QPushButton("复制整帧")
        self.copy_button.setObjectName("copyFrame")
        self.copy_button.setIcon(button_icon("copy"))
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self.copy_frame)
        controls.addWidget(self.copy_button)
        layout.addLayout(controls)

        self.hex_text = QLineEdit()
        self.hex_text.setObjectName("frameHex")
        self.hex_text.setReadOnly(True)
        self.hex_text.setPlaceholderText("当前无可用帧")
        self.hex_text.setFont(QFont("Consolas", 11))
        layout.addWidget(self.hex_text)

        self.views = QTabWidget()
        self.views.setDocumentMode(True)
        self.views.tabBar().hide()
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["字节", "十六进制", "十进制", "含义"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setShowGrid(True)
        self.table.setWordWrap(False)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(24)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Fixed)
        header.resizeSection(0, 80)
        for column in (1, 2, 3):
            header.setSectionResizeMode(column, QHeaderView.Stretch)
        self.table.setMinimumHeight(110)
        self.views.addTab(self.table, "字节详情")
        # 兼容原 current_frame_text.toPlainText()，原格式仍由 ProtocolHandler 提供。
        self.legacy_text = QTextEdit()
        self.legacy_text.setReadOnly(True)
        self.legacy_text.setFont(QFont("Consolas", 9))
        self.views.addTab(self.legacy_text, "原始说明")
        self.matrix = ByteMatrix()
        self.matrix_scroll = QScrollArea()
        self.matrix_scroll.setObjectName("byteScroll")
        self.matrix_scroll.setWidgetResizable(True)
        self.matrix_scroll.setWidget(self.matrix)
        self.matrix_scroll.setMinimumHeight(100)
        self.views.addTab(self.matrix_scroll, "横向预览")
        self._modern = False
        self._modern_view = 2
        self.views.currentChanged.connect(self._refresh_view)
        layout.addWidget(self.views, 1)
        # 参考图不额外占用一行预览页签，原格式仍可从表格右键打开并返回。
        raw_action = QAction("查看原始说明", self.table)
        raw_action.triggered.connect(lambda: self.views.setCurrentIndex(1))
        self.table.addAction(raw_action)
        self.table.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.matrix.addAction(raw_action)
        self.matrix.setContextMenuPolicy(Qt.ActionsContextMenu)
        back_action = QAction("返回字节表格", self.legacy_text)
        back_action.triggered.connect(lambda: self.views.setCurrentIndex(0))
        self.legacy_text.addAction(back_action)
        self.legacy_text.setContextMenuPolicy(Qt.ActionsContextMenu)
        self.table.setToolTip("右键可查看原始说明；复制整帧不会消耗协议流水号")

        legend = QHBoxLayout()
        legend.addStretch()
        self.change_swatch = QLabel()
        self.change_swatch.setObjectName("changeSwatch")
        self.change_swatch.setFixedSize(13, 13)
        legend.addWidget(self.change_swatch)
        self.change_hint = QLabel("本次变化")
        self.change_hint.setToolTip("高亮行表示与上次预览不同，不等于已写入硬件；实际写入见发送历史")
        legend.addWidget(self.change_hint)
        self.change_hint.hide()
        self.change_swatch.hide()
        layout.addLayout(legend)

    def set_modern(self, modern):
        """重排预览区，保留现有表格、说明文本、选中行和复制来源。"""
        if self._modern:
            self._modern_view = self.views.currentIndex()
        self._modern = modern
        self.title.setVisible(modern)
        self.details.setVisible(modern)
        self.byte_count.setProperty("muted", modern)
        self.views.setCurrentIndex(self._modern_view if modern else 0)
        self._refresh_view()

    def showing_matrix(self):
        """表格页、原始说明页与横向预览分别适配高度。"""
        return self.views.currentWidget() is self.matrix_scroll

    def _toggle_details(self):
        """在相同快照的横向、纵向视图之间切换。"""
        self.views.setCurrentIndex(0 if self.showing_matrix() else 2)

    def _refresh_view(self):
        """横向视图省去重复的整帧字符串，异常消息在所有视图均显示。"""
        matrix = self.showing_matrix()
        self.hex_text.setVisible(not matrix)
        self.details.setText("字节详情 ﹀" if matrix else "横向预览")
        self.change_swatch.setVisible(bool(self._changed_rows) and not matrix)
        self.change_hint.setVisible((bool(self._changed_rows) and not matrix)
                                    or (self._last_frame is None and self.change_hint.text() != "本次变化"))

    def _meaning(self, protocol, snapshot, row, description):
        """只把锂神已知字段显示为易读值，不参与编码或修改原始字节说明。"""
        if protocol != PROTOCOL_LISHEN_BMS or len(snapshot) != 6:
            return description
        temperature = snapshot[3] if snapshot[3] < 128 else snapshot[3] - 256
        return ("保留", f"SOC {snapshot[1]}%", f"总电压 {snapshot[2]}V", f"温度 {temperature}℃", "保留", "累加校验")[row]

    def set_colors(self, colors):
        """直接重绘已有单元格，保留变化行、当前选择和协议流水号。"""
        self._colors = colors
        self.matrix.colors = colors
        self.matrix.update()
        for row in range(self.table.rowCount()):
            self._color_row(row)

    def _color_row(self, row):
        """使用同一套颜色绘制新帧与换色前已有的帧。"""
        background = QColor(self._colors["changed_row"]) if row in self._changed_rows else QColor(Qt.transparent)
        for column in range(self.table.columnCount()):
            item = self.table.item(row, column)
            item.setBackground(background)
            item.setForeground(QColor(self._colors["data_secondary" if column in (0, 3) else "data_text"]))

    def set_frame(self, protocol, frame, descriptions):
        """显示经校验的独立快照，仅协议相同且值发生变化时更新单元格。"""
        try:
            snapshot = tuple(normalize_frame(frame))
        except ValueError as exc:
            self.show_error(str(exc))
            return False
        descriptions = tuple(descriptions)
        if (protocol, snapshot, descriptions) == (self._last_protocol, self._last_frame, self._last_descriptions):
            return False
        previous = self._last_frame if self._last_protocol == protocol else None
        same_length = previous is not None and len(previous) == len(snapshot)
        if self._last_protocol != protocol:
            self.table.setColumnHidden(3, protocol != PROTOCOL_LISHEN_BMS)
            self.table.horizontalHeader().resizeSection(0, 60 if protocol == PROTOCOL_LISHEN_BMS else 80)
            self.table.verticalHeader().setDefaultSectionSize(30 if protocol == PROTOCOL_LISHEN_BMS else 24)
        self.table.setUpdatesEnabled(False)
        try:
            if self.table.rowCount() != len(snapshot):
                self.table.setRowCount(len(snapshot))
            self._changed_rows.clear()
            for row, value in enumerate(snapshot):
                description = descriptions[row] if row < len(descriptions) else ""
                values = (str(row), f"{value:02X}", str(value), self._meaning(protocol, snapshot, row, description))
                if same_length and previous[row] != value:
                    self._changed_rows.add(row)
                for column, text in enumerate(values):
                    item = self.table.item(row, column)
                    if item is None:
                        item = QTableWidgetItem()
                        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                        self.table.setItem(row, column, item)
                    if item.text() != text:
                        item.setText(text)
                    item.setToolTip(f"DATA{row}: {value:02X} ({value})\n{description}")
                    item.setTextAlignment(Qt.AlignVCenter | Qt.AlignHCenter)
                self._color_row(row)
        finally:
            self.table.setUpdatesEnabled(True)
        self._last_protocol = protocol
        self._last_frame = snapshot
        self._last_descriptions = descriptions
        self.hex_text.setText(" ".join(f"{value:02X}" for value in snapshot))
        self.hex_text.setCursorPosition(0)
        self.byte_count.setText(f"{len(snapshot)} 字节")
        self.copy_button.setEnabled(True)
        tips = tuple(self.table.item(row, 1).toolTip() for row in range(len(snapshot)))
        self.matrix.set_snapshot(snapshot, self._changed_rows, tips)
        self.change_hint.setText("本次变化")
        self._refresh_view()
        return True

    def show_error(self, message):
        """无效预览时清除旧字节和复制入口，避免误把旧帧当作当前数据。"""
        self._last_protocol = None
        self._last_frame = None
        self._last_descriptions = ()
        self._changed_rows.clear()
        self.table.setRowCount(0)
        self.matrix.set_snapshot((), (), ())
        self.hex_text.clear()
        self.byte_count.setText("-- 字节")
        self.copy_button.setEnabled(False)
        self.legacy_text.setPlainText(message)
        self.change_hint.setText(message)
        self.change_hint.show()
        self.change_swatch.hide()

    def copy_frame(self):
        """只复制已经展示的字节，不再次编码、不推进序号，也不触发串口写入。"""
        if self._last_frame is not None:
            QApplication.clipboard().setText(self.hex_text.text())

    def frame_snapshot(self, protocol):
        """复制当前协议已显示的完整帧，供切换模式和包组收集使用。"""
        if self._last_protocol != protocol or self._last_frame is None:
            raise ValueError("当前没有可用的待发送帧，请检查帧配置")
        return list(self._last_frame)
