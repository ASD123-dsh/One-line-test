#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""所有协议共用的数据自定义与帧配置入口。"""

from PyQt5.QtCore import pyqtSlot
from PyQt5.QtWidgets import QDialog, QMessageBox

from gui.frame_config_dialog import FrameConfigDialog
from gui.protocol_ui_registry import get_protocol_ui_spec
from protocol.frame_editing import FrameEdit, decode_frame_controls


class FrameEditing:
    """原始帧和协议参数共享一份可发送快照，仍兼容配置与 MCP 的原始帧入口。"""

    @property
    def custom_frame_data(self):
        """返回独立字节列表，保留现有配置导出格式。"""
        return list(self._frame_edit.frame) if self._frame_edit is not None else None

    def configuration_scenario_id(self):
        """有原始帧时继续导出旧场景编号 4，无需单独的场景按钮。"""
        return 4 if self._frame_edit is not None else self.scenario_group.checkedId()

    def _active_status(self):
        """单次、循环和预览统一读取当前实际选择的输入。"""
        return self.get_current_status_from_ui() if self.custom_radio.isChecked() else self.current_status

    def _update_frame_edit_controls(self):
        """原始帧无法反解时只停用表单，仍可打开帧配置进行测试。"""
        custom = self.custom_radio.isChecked()
        self.frame_config_btn.setEnabled(custom)
        self.status_tabs.set_editable(custom and not (self._frame_edit and self._frame_edit.payload is None))
        self._refresh_parameter_mode()

    def _edit_for_status(self, status):
        """试算其他报文格式时不把原始字节合到另一种长度的帧上。"""
        edit = self._frame_edit
        handler = self.protocol_handler
        if edit is None or not self.custom_radio.isChecked():
            return None
        if handler.resolve_protocol_name(status) != edit.protocol:
            return None
        length = handler.get_protocol_frame_length(edit.protocol, status)
        return edit if len(edit.frame) == length else None

    def _frame_from_edit(self, edit, status, *, remember):
        """按预览方式合并参数，不消耗流水号；原始帧本就按设置的字节发送。"""
        try:
            updated = edit.with_status(self.protocol_handler, status)
        except ValueError as exc:
            return False, [], str(exc)
        if remember and updated is not edit:
            self._frame_edit = updated
            self._refresh_parameter_mode()
        return True, list(updated.frame), ""

    def set_original_frame(self, frame_data, *, keep_checksum=None):
        """从对话框、配置或 MCP 应用原始帧，并一次性回填可表示的字段。"""
        protocol, handler = self.current_protocol, self.protocol_handler
        previous = self.get_current_status_from_ui()
        state, payload = decode_frame_controls(handler, protocol, frame_data, previous, self._frame_edit)
        writer = getattr(self, get_protocol_ui_spec(protocol).status_writer)
        old_status = self.current_status
        self._syncing_frame = True
        try:
            self.current_status = state
            writer()
            edit = FrameEdit.capture(
                handler, protocol, frame_data, payload, self.get_current_status_from_ui(),
                keep_checksum=keep_checksum,
            )
        except ValueError:
            self.current_status = previous
            writer()
            self.current_status = old_status
            raise
        finally:
            self._syncing_frame = False

        self.custom_radio.setChecked(True)
        self._frame_edit = edit
        self._update_frame_edit_controls()
        self.update_current_frame_display()

    @pyqtSlot(list)
    def on_custom_frame_changed(self, frame_data):
        """保留提交原始字节的兼容入口。"""
        self.set_original_frame(frame_data)

    @pyqtSlot()
    def open_frame_config(self):
        """从右侧待发帧开启编辑，未按应用或确定的改动不影响正在发送的数据。"""
        if not self.custom_radio.isChecked():
            return
        protocol = self.current_protocol
        status = self._active_status()
        try:
            initial = self.frame_preview.frame_snapshot(protocol)
        except ValueError as exc:
            QMessageBox.warning(self, "帧配置", str(exc))
            return

        handler = self.protocol_handler
        edit = self._frame_edit
        dialog = FrameConfigDialog(
            self, initial,
            byte_descriptions=handler.get_byte_descriptions(protocol, status),
            dialog_title=f"{protocol} 帧配置",
            checksum_mode=handler.get_protocol_checksum_mode(protocol),
            apply_on_edit=False,
            keep_checksum=edit.keep_checksum if edit is not None else False,
        )
        self.frame_config_dialog = dialog
        applied = (initial, dialog.keep_checksum)

        def apply_frame(frame):
            """忽略已切换协议、场景或帧长的旧窗口。"""
            nonlocal applied
            if self.current_protocol != protocol or not self.custom_radio.isChecked():
                return
            if len(initial) != handler.get_protocol_frame_length(protocol, self._active_status()):
                return
            if (frame, dialog.keep_checksum) == applied:
                return
            try:
                self._before_manual_control(stop=False)
                self.set_original_frame(frame, keep_checksum=dialog.keep_checksum)
                applied = (frame.copy(), dialog.keep_checksum)
            except ValueError as exc:
                QMessageBox.warning(self, "帧配置无效", str(exc))

        dialog.frameChanged.connect(apply_frame)
        try:
            if dialog.exec_() == QDialog.Accepted:
                apply_frame(dialog.get_frame_data())
        finally:
            self.frame_config_dialog = None
            dialog.deleteLater()
