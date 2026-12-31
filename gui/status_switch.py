#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""协议页开关与可逆单列布局；值、信号、可用状态仍由原协议页管理。"""

import re

from PyQt5.QtCore import QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QPainter
from PyQt5.QtWidgets import QCheckBox, QGridLayout, QLabel, QSpinBox

from gui.soft_theme import window_colors


class StatusSwitch(QCheckBox):
    """保留复选框的键盘、辅助功能和信号；只在新版单列页自绘。"""

    _row = False

    def set_row(self, enabled):
        """位号单独排版，不改写业务控件的原始文字。"""
        self._row = enabled
        if enabled:
            if not self.toolTip():
                self.setToolTip(self.text())
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()
        self.updateGeometry()
        self.update()

    def _labels(self):
        """分离 D 位索引，特殊协议的值域和复合含义保持原文。"""
        match = re.fullmatch(r"(.+?) \((D[0-7])\)(.*)", self.text())
        if not match:
            return self.text(), ""
        name, bit, detail = match.groups()
        if name == "电机运行状态" and detail == " - 1=运行/0=停止":
            name, detail = "电机运行", ""
        if name == "滑行充电" and detail == " - 1=能量回收":
            detail = ""
        return name + detail, bit

    def sizeHint(self):
        """按标签宽度保留可点击区域，长字段由原协议滚动区承载。"""
        if not self._row:
            return super().sizeHint()
        label, bit = self._labels()
        metrics = self.fontMetrics()
        return QSize(metrics.horizontalAdvance(label + bit) + 76, max(32, metrics.height() + 12))

    def hitButton(self, point):
        """新版整行响应，经典版沿用 Qt 原生范围。"""
        return self.rect().contains(point) if self._row else super().hitButton(point)

    def paintEvent(self, event):
        """开关位置同时表示开关值；禁用状态不改变位值。"""
        if not self._row:
            super().paintEvent(event)
            return
        colors = window_colors(self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.hasFocus() or (self.underMouse() and self.isEnabled()):
            painter.setPen(QColor(colors["accent_blue"]) if self.hasFocus() else Qt.NoPen)
            painter.setBrush(QColor(colors["hover"]))
            painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 5, 5)
        label, bit = self._labels()
        painter.setPen(QColor(colors["data_text" if self.isEnabled() else "disabled_text"]))
        painter.drawText(self.rect().adjusted(3, 0, -52, 0), Qt.AlignVCenter | Qt.AlignLeft, label)
        if bit:
            left = max(101, self.fontMetrics().horizontalAdvance(label) + 16)
            painter.setPen(QColor(colors["muted" if self.isEnabled() else "disabled_text"]))
            painter.drawText(self.rect().adjusted(left, 0, -44, 0), Qt.AlignVCenter | Qt.AlignLeft, bit)
        x, y = self.width() - 42, self.height() / 2 - 10
        if not self.isEnabled():
            painter.setOpacity(0.58)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(colors["check" if self.isChecked() else "indicator_border"]))
        painter.drawRoundedRect(QRectF(x, y, 38, 20), 10, 10)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(QRectF(x + (20 if self.isChecked() else 2), y + 2, 16, 16))
        painter.end()


def arrange_switches(page, modern):
    """仅重排纯状态页及末尾带档位的页；复杂数据表和互斥组保留各自布局。"""
    grid = page.layout()
    if not isinstance(grid, QGridLayout):
        return
    original = getattr(page, "_classic_rows", None)
    if modern == (original is not None):
        return
    if modern:
        cells = [(grid.itemAt(i).widget(), grid.getItemPosition(i)) for i in range(grid.count())]
        switches = [item for item, _ in cells if isinstance(item, StatusSwitch)]
        others = [item for item, _ in cells if not isinstance(item, StatusSwitch)]
        if not switches or (others and not (len(others) == 2 and isinstance(others[0], QLabel)
                                            and isinstance(others[1], QSpinBox))):
            return
        stretch = [grid.rowStretch(row) for row in range(grid.rowCount())]
        page._classic_rows = (cells, grid.alignment(), grid.contentsMargins(), grid.verticalSpacing(), stretch)
        for item, _ in cells:
            grid.removeWidget(item)
        for row, button in enumerate(switches):
            button.set_row(True)
            grid.addWidget(button, row, 0, 1, 2)
        for column, item in enumerate(others):
            grid.addWidget(item, len(switches), column, Qt.AlignRight if column else Qt.AlignLeft)
        grid.setAlignment(Qt.AlignTop)
        grid.setContentsMargins(0, 10, 2, 8)
        grid.setVerticalSpacing(10)
        for row in range(grid.rowCount()):
            grid.setRowStretch(row, 0)
    else:
        cells, alignment, margins, spacing, stretch = original
        for item, _ in cells:
            grid.removeWidget(item)
        for item, position in cells:
            if isinstance(item, StatusSwitch):
                item.set_row(False)
            grid.addWidget(item, *position)
        grid.setAlignment(alignment)
        grid.setContentsMargins(margins)
        grid.setVerticalSpacing(spacing)
        for row, value in enumerate(stretch):
            grid.setRowStretch(row, value)
        del page._classic_rows
