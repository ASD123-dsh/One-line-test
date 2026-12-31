#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用真实 Qt 控件和模拟串口验证新版/经典版切换，不读取客户凭据。"""

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt, QPoint, QSignalBlocker
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from app_settings import SettingsStore
from gui.main_window import MainWindow
from protocol.definitions import PROTOCOL_BATTERY_SINGLE_WIRE, PROTOCOL_YADEA, PROTOCOL_XINGHENG_BMS
from protocol.protocol_handler import SUPPORTED_PROTOCOLS
from protocol.xingheng import XINGHENG_PUBLIC
from serial_comm.serial_manager import SerialManager, SerialPortDetector

_APP = QApplication.instance() or QApplication([])


class WorkspaceTests(unittest.TestCase):
    """两种布局仅影响展示，不会更换控件和在途任务。"""

    def setUp(self):
        """使用内存配置并隔离真实端口、升级恢复探测。"""
        for target, name, result in ((SerialPortDetector, "start_detection", None),
                                     (SerialManager, "scan_ports", []),
                                     (MainWindow, "refresh_recovery_notice", None)):
            stub = patch.object(target, name, return_value=result)
            stub.start()
            self.addCleanup(stub.stop)
        self.window = self._open(SettingsStore())

    def _open(self, store):
        """显示测试窗口并确保退出时关闭定时器。"""
        window = MainWindow(settings_store=store)
        self.addCleanup(window.close)
        window.resize(1200, 800)
        window.show()
        _APP.processEvents()
        return window

    def test_appearance_is_local_independent_and_backwards_compatible(self):
        """旧配色首次默认新版；关闭记忆也保留布局，协议配置不带任何外观字段。"""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            appearance = path.with_suffix(".appearance.json")
            appearance.write_text('{"theme":"dark"}', encoding="utf-8")
            window = self._open(SettingsStore(path))
            self.assertEqual((window.theme, window.ui_layout), ("dark", "modern"))
            window.tools_btn.click()
            dialog = window.settings_dialog
            dialog.layout_buttons["classic"].click()
            self.assertTrue(dialog.theme_buttons["dark"].isChecked())
            dialog.theme_buttons["light"].click()
            self.assertTrue(dialog.layout_buttons["classic"].isChecked())
            window.close()
            self.assertFalse(path.exists())
            restored = self._open(SettingsStore(path))
            self.assertEqual((restored.theme, restored.ui_layout), ("light", "classic"))
            self.assertFalse(restored.workspace_layout.summary.isVisible())
            self.assertTrue(restored.port_combo.isVisible())
            self.assertFalse(restored.serial_manager.is_connected)
            self.assertNotIn("layout", restored.capture_configuration())
            restored.close()

    def test_all_protocols_keep_frame_and_bindings_across_layouts(self):
        """所有协议应用原始帧后反复换肤，预览、原始帧和现有控件完全不变。"""
        w = self.window
        for name in SUPPORTED_PROTOCOLS:
            with self.subTest(protocol=name):
                w.protocol_combo.setCurrentText(name)
                w.custom_radio.click()
                raw = w.frame_preview.frame_snapshot(name)
                w.set_original_frame(raw)
                expect = w.capture_configuration()
                tab = w.status_tabs.currentWidget()
                with patch.object(w, "generate_protocol_frame_for_preview", side_effect=AssertionError("换肤重新组帧")):
                    for layout, theme in (("classic", "dark"), ("modern", "light")):
                        w.change_layout(layout)
                        w.change_theme(theme)
                        _APP.processEvents()
                        self.assertIs(w.status_tabs.currentWidget(), tab)
                        self.assertEqual(w.frame_preview.frame_snapshot(name), raw)
                        self.assertEqual(w.custom_frame_data, raw)
                        self.assertEqual(w.capture_configuration(), expect)
                        self.assertTrue(w.frame_config_btn.isEnabled())
                        self.assertEqual(w.frame_preview.showing_matrix(), layout == "modern")
                        self.assertEqual(w.frame_preview.matrix.accessibleDescription(), bytes(raw).hex(" ").upper())

    def test_switch_click_and_manual_frame_sync_both_ways(self):
        """实际点击旋钮修改 D5，手工帧回填后在经典版修改同一控件。"""
        w = self.window
        w.protocol_combo.setCurrentText(PROTOCOL_YADEA)
        w.custom_radio.click()
        w.status_tabs.setCurrentIndex(2)
        _APP.processEvents()
        field = w.brake_cb
        start = w.frame_preview.frame_snapshot(PROTOCOL_YADEA)
        QTest.mouseClick(field, Qt.LeftButton, pos=QPoint(field.width() - 16, field.height() // 2))
        self.assertEqual(w.frame_preview.frame_snapshot(PROTOCOL_YADEA)[4], start[4] ^ 0x20)
        w.set_original_frame(start)
        self.assertEqual(field.isChecked(), bool(start[4] & 0x20))
        w.change_layout("classic")
        self.assertIs(w.brake_cb, field)
        field.click()
        w.change_layout("modern")
        self.assertEqual(w.frame_preview.frame_snapshot(PROTOCOL_YADEA)[4], start[4] ^ 0x20)

    def test_send_buttons_keep_the_same_order_across_layouts_and_themes(self):
        """新旧界面的单次、循环发送在上排，包组配置、包组循环在下排。"""
        w = self.window
        for theme in ("light", "dark"):
            w.change_theme(theme)
            for layout in ("modern", "classic", "modern"):
                with self.subTest(theme=theme, layout=layout):
                    w.change_layout(layout)
                    _APP.processEvents()
                    # 不同字体下加粗按钮可能略矮，按实际网格位置和间距验证，不依赖上边缘像素相等。
                    grid = w.send_group.layout()
                    self.assertIs(grid.itemAtPosition(1, 0).widget(), w.single_send_btn)
                    self.assertIs(grid.itemAtPosition(1, 1).widget(), w.cyclic_send_btn)
                    self.assertIs(grid.itemAtPosition(2, 0).widget(), w.packet_sequence_btn)
                    self.assertIs(grid.itemAtPosition(2, 1).widget(), w.packet_sequence_send_btn)
                    single = w.single_send_btn.geometry()
                    cycle = w.cyclic_send_btn.geometry()
                    config = w.packet_sequence_btn.geometry()
                    group = w.packet_sequence_send_btn.geometry()
                    self.assertLess(single.right(), cycle.left())
                    self.assertLess(config.right(), group.left())
                    self.assertLess(max(single.bottom(), cycle.bottom()), min(config.top(), group.top()))

    def test_small_screen_shows_controls_and_all_matrix_bytes(self):
        """星恒 31/20 字节自适应，切换详情或收放串口区不消费快照。"""
        w = self.window
        w.resize(1000, 640)
        w.protocol_combo.setCurrentText(PROTOCOL_XINGHENG_BMS)
        w.custom_radio.click()
        preview = w.frame_preview
        for size in (31, 20):
            if size == 20:
                combo = w.xingheng_message_combo
                combo.setCurrentIndex(combo.findData(XINGHENG_PUBLIC))
            _APP.processEvents()
            matrix = preview.matrix
            frame = preview.frame_snapshot(w.current_protocol)
            self.assertEqual(len(frame), size)
            self.assertLess(matrix.columns_for_width(matrix.width()), size)
            self.assertEqual(matrix.accessibleDescription(), bytes(frame).hex(" ").upper())
            preview.details.click()
            self.assertTrue(preview.table.isVisible())
            self.assertEqual(preview.table.rowCount(), size)
            preview.details.click()
            self.assertTrue(matrix.isVisible())
            w.workspace_layout.summary.click()
            self.assertTrue(w.port_combo.isVisible())
            self.assertTrue(w.connect_btn.isVisible())
            self.assertTrue(w.packet_sequence_send_btn.isVisible())
            self.assertFalse(w.serial_manager.is_connected)
            w.workspace_layout.summary.click()
            self.assertEqual(frame, preview.frame_snapshot(w.current_protocol))

    def _tick(self, manager):
        """模拟串口仅写一个周期，屏蔽定时器的额外触发。"""
        manager.send_timer.timeout.emit()
        deadline = time.monotonic() + 2
        with QSignalBlocker(manager.send_timer):
            while manager.is_write_pending():
                self.assertLess(time.monotonic(), deadline)
                QTest.qWait(2)
        return manager.serial_port.write.call_args.args[0]

    def test_live_cycle_and_packet_order_survive_switch(self):
        """换布局不重启、不多发，不改变循环回调、包号与下一次实时编辑。"""
        w = self.window
        manager = w.serial_manager
        port = Mock(port="COM7", baudrate=9600, out_waiting=0)
        port.write.side_effect = len
        manager.serial_port = port
        manager.is_connected = True
        manager.tosc_us = 0
        w.on_port_connected("COM7")
        w.protocol_combo.setCurrentText(PROTOCOL_BATTERY_SINGLE_WIRE)
        w.custom_radio.click()
        w.interval_spin.setValue(5000)
        w.cyclic_send_btn.click()
        provider = manager.cyclic_frame_provider
        with patch.object(manager.send_timer, "start", wraps=manager.send_timer.start) as start:
            w.change_layout("classic")
            w.change_theme("dark")
            w.change_layout("modern")
            start.assert_not_called()
        self.assertIs(provider, manager.cyclic_frame_provider)
        port.write.assert_not_called()
        w.battery_single_wire_soc_spin.setValue(27)
        self.assertEqual(self._tick(manager)[1], 27)
        frames = [[0, 80, 1, 1, 1, 83], [0, 40, 1, 1, 1, 43]]
        w.packet_sequence_frames[w.current_protocol] = frames
        w.packet_sequence_send_btn.click()
        for layout, number in (("classic", 0), ("modern", 1), ("classic", 0)):
            w.change_layout(layout)
            self.assertEqual(w.packet_sequence_send_btn.text(), "停止包组")
            self.assertEqual(self._tick(manager), bytes(frames[number]))
        w.packet_sequence_send_btn.click()
        self.assertFalse(manager.is_cyclic_sending())
        self.assertEqual(port.write.call_count, 4)


if __name__ == "__main__":
    unittest.main()
