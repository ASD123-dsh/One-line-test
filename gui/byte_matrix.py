#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""横向字节矩阵只显示帧预览的只读快照；长帧按列宽分段并可纵向滚动。"""

from PyQt5.QtCore import QEvent, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QFontMetrics, QPainter
from PyQt5.QtWidgets import QToolTip, QWidget

from gui.soft_theme import PALETTE


class ByteMatrix(QWidget):
    """每个字节的编号、HEX、DEC 共用同一列，缩放或换肤不请求组帧。"""

    def __init__(self, parent=None):
        """使用单个绘制面，不为每次发送或调整大小创建子控件。"""
        super().__init__(parent)
        self._frame = ()
        self._tips = ()
        self._changes = set()
        self.colors = PALETTE
        self.setAccessibleName("当前帧字节、十六进制和十进制")
        self._small = QFont(self.font().family(), 10)
        self._large = QFont(self.font().family(), 17, QFont.DemiBold)
        self._offset = QFontMetrics(self._small).horizontalAdvance("HEX") + 15
        self._column = max(40, QFontMetrics(self._large).horizontalAdvance("FF") + 10,
                           QFontMetrics(self._small).horizontalAdvance("255") + 10)
        self._line = max(30, QFontMetrics(self._small).height() + 10)
        self._hex_height = QFontMetrics(self._large).height() + 10
        self._band = self._line * 2 + self._hex_height + 14

    def set_snapshot(self, frame, changes, tips):
        """只保存已校验的完整帧和每个字节的说明，高亮不跨协议。"""
        self._frame = frame
        self._tips = tips
        self._changes = frozenset(changes)
        self.setAccessibleDescription(bytes(frame).hex(" ").upper())
        self._adjust_height()
        self.update()

    def columns_for_width(self, width):
        """宽度不足时按连续字节折行，最后一行不拉伸、不错列。"""
        capacity = max(1, (width - self._offset) // self._column)
        return max(1, min(capacity, len(self._frame)))

    def height_for_width(self, width):
        """估算显示所有行需要的高度，外层另保留发送历史的最小高度。"""
        columns = self.columns_for_width(width)
        return max(1, (len(self._frame) + columns - 1) // columns) * self._band

    def _adjust_height(self):
        """仅在折行数变化时调整最小高度，避免重复触发布局。"""
        height = self.height_for_width(self.width())
        if self.minimumHeight() != height:
            self.setMinimumHeight(height)

    def resizeEvent(self, event):
        """跟随实际视口重排，兼容拖动分栏。"""
        super().resizeEvent(event)
        self._adjust_height()

    def sizeHint(self):
        """尺寸不受长帧总列数影响。"""
        return QSize(380, self._band)

    def _column_width(self):
        """很短的帧限制列宽，避免文字过度分散。"""
        return max(1, min(96, (self.width() - self._offset) / self.columns_for_width(self.width())))

    def _top(self):
        """短帧用适量留白与标题分隔，长帧直接从顶部排列。"""
        return min(24, max(0, (self.height() - self.minimumHeight()) // 3))

    def event(self, event):
        """提示与经典表格使用同一字节说明；空白位置不显示旧说明。"""
        if event.type() == QEvent.ToolTip:
            x, y = event.pos().x() - self._offset, event.pos().y() - self._top()
            column = int(x // self._column_width())
            columns = self.columns_for_width(self.width())
            index = (y // self._band) * columns + column
            if 0 <= column < columns and 0 <= index < len(self._tips):
                QToolTip.showText(event.globalPos(), self._tips[index], self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)

    def paintEvent(self, event):
        """以同一几何绘制索引、两种进制与本次变化，不修改表格或串口状态。"""
        painter = QPainter(self)
        painter.fillRect(event.rect(), QColor(self.colors["data_background"]))
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(self._small)
        columns = self.columns_for_width(self.width())
        width = self._column_width()
        subtle = QColor(self.colors["data_secondary"])
        for index, value in enumerate(self._frame):
            band, column = divmod(index, columns)
            y = band * self._band + 6 + self._top()
            x = self._offset + column * width
            decimal_y = y + self._line + self._hex_height
            painter.setPen(subtle)
            if column == 0:
                for top, height, name in ((y, self._line, "字节"), (y + self._line, self._hex_height, "HEX"),
                                          (decimal_y, self._line, "DEC")):
                    painter.drawText(QRectF(0, top, self._offset, height), Qt.AlignLeft | Qt.AlignVCenter, name)
            painter.drawText(QRectF(x, y, width, self._line), Qt.AlignCenter, str(index))
            painter.drawText(QRectF(x, decimal_y, width, self._line), Qt.AlignCenter, str(value))
            rect = QRectF(x, y + self._line, width, self._hex_height)
            if index in self._changes:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(self.colors["changed_row"]))
                painter.drawRoundedRect(rect.adjusted(3, 1, -3, -1), 6, 6)
                painter.setPen(QColor(self.colors["accent_blue"]))
            else:
                painter.setPen(QColor(self.colors["data_text"]))
            painter.setFont(self._large)
            painter.drawText(rect, Qt.AlignCenter, f"{value:02X}")
            painter.setFont(self._small)
        painter.end()
