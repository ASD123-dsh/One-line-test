#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""显示联系二维码和可选的授权信息。"""

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import QDialog, QFrame, QLabel, QVBoxLayout

from app_paths import resource_path


class FeedbackDialog(QDialog):
    def __init__(
        self,
        parent=None,
        remaining_validity_text: str = "未激活",
        footer_text: Optional[str] = None,
    ):
        super().__init__(parent)
        self.remaining_validity_text = remaining_validity_text or "未激活"
        self.footer_text = footer_text
        self.setWindowTitle("扫码反馈")
        self.setFixedSize(440, 520)
        self.setModal(True)
        self._init_ui()

    def _build_footer_text(self) -> str:
        if self.footer_text:
            return self.footer_text
        return f"请扫描二维码联系作者反馈问题    剩余有效时长：{self.remaining_validity_text}"

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        qr_frame = QFrame()
        qr_frame.setObjectName("qrFrame")
        qr_layout = QVBoxLayout(qr_frame)
        qr_layout.setContentsMargins(14, 14, 14, 14)
        qr_layout.setSpacing(0)

        qr_label = QLabel()
        qr_label.setAlignment(Qt.AlignCenter)
        qr_label.setMinimumSize(380, 380)

        qr_path = resource_path("img", "联系我.jpg")
        qr_pixmap = QPixmap(qr_path)
        if qr_pixmap.isNull():
            qr_label.setText("未找到联系方式图片\nimg/联系我.jpg")
            qr_label.setStyleSheet(
                "color: #666666; font-size: 14px; background-color: white;"
            )
        else:
            qr_label.setPixmap(
                qr_pixmap.scaled(
                    380,
                    380,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            )

        tip_label = QLabel(self._build_footer_text())
        tip_label.setObjectName("tipLabel")
        tip_label.setAlignment(Qt.AlignCenter)
        tip_label.setWordWrap(False)

        qr_layout.addWidget(qr_label)
        layout.addWidget(qr_frame, 1)
        layout.addWidget(tip_label)

        # 从设置页进入时跟随主窗口风格，二维码始终保持白底，激活页沿用原有配色。
        colors = getattr(self.parentWidget(), "theme_colors", {})
        self.setStyleSheet(
            """
            QDialog {
                background-color: %s;
            }
            QFrame#qrFrame {
                background-color: white;
                border-radius: 4px;
            }
            QLabel#tipLabel {
                color: %s;
                font-size: 15px;
                padding-bottom: 6px;
            }
            """ % (colors.get("window", "#232831"), colors.get("data_text", "white"))
        )
