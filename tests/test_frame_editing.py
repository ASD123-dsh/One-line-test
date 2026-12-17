#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离屏验证所有协议的表单/原始帧往返，不访问真实串口或硬件。"""

from dataclasses import replace
from functools import reduce
from operator import xor
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtWidgets import QApplication, QDialog

from app_settings import SettingsStore
from gui.main_window import MainWindow
from gui.protocol_ui_registry import get_protocol_ui_spec
from protocol import definitions as protocols
from protocol.frame_editing import FRAME_FIELDS, fields_for
from protocol.xingheng import XINGHENG_PUBLIC, XINGHENG_REALTIME
from serial_comm.serial_manager import SerialManager, SerialPortDetector


_APP = QApplication.instance() or QApplication([])
_EDITOR = "gui.protocol_pages.frame_editing.FrameConfigDialog.exec_"


class UnifiedFrameEditingTests(unittest.TestCase):
    """用协议编码结果和已知原始字节验证共享路径及特殊字段。"""

    def setUp(self):
        """创建不扫描串口、不读写客户配置的独立主窗口。"""
        with patch.object(SerialManager, "scan_ports", return_value=[]), patch.object(
            SerialPortDetector, "start_detection",
        ), patch.object(MainWindow, "refresh_recovery_notice"):
            self.window = MainWindow(settings_store=SettingsStore())
        self.addCleanup(self.window.close)
        self.handler = self.window.protocol_handler

    def select(self, protocol):
        """经协议选择和场景按钮进入实际的编辑入口。"""
        self.window.protocol_combo.setCurrentText(protocol)
        self.window.custom_radio.click()

    def snapshot(self):
        """读取当前界面待发数据，不用另一份临时编码替代预览。"""
        return self.window.frame_preview.frame_snapshot(self.window.current_protocol)

    def frame(self, state):
        """用原编码器生成对照字节，不调用编辑映射。"""
        success, frame, error = self.handler.generate_frame_for_preview(state)
        self.assertTrue(success, error)
        return frame

    def test_all_protocols_register_disjoint_fields_and_use_the_same_editor(self):
        """后续新增协议时必须同时提供双向映射，且界面只有一个自定义入口。"""
        self.assertEqual(set(FRAME_FIELDS), set(protocols.PROTOCOL_DEFINITIONS))
        for protocol, definition in protocols.PROTOCOL_DEFINITIONS.items():
            with self.subTest(protocol=protocol):
                self.select(protocol)
                self.assertIsNone(self.window.scenario_group.button(4))
                self.assertTrue(self.window.frame_config_btn.isEnabled())
                self.assertTrue(self.window.status_tabs.page_content(0).isEnabled())
                lengths = (20, 31) if protocol == protocols.PROTOCOL_XINGHENG_BMS else (definition.frame_length,)
                for length in lengths:
                    masks = [0] * length
                    for item in fields_for(protocol, length):
                        for offset, mask in item.parts:
                            self.assertGreater(mask, 0)
                            self.assertLessEqual(mask, 0xFF)
                            self.assertLess(offset, length - 1)
                            self.assertEqual(masks[offset] & mask, 0)
                            masks[offset] |= mask

                with patch(_EDITOR, new=lambda dialog: self.check_unmodified_dialog(dialog)):
                    self.window.frame_config_btn.click()
                self.assertIsNone(self.window.custom_frame_data)
                self.assertEqual(self.window.configuration_scenario_id(), 3)

    def check_unmodified_dialog(self, dialog):
        """打开时继承右侧待发帧，仅查看不会固定原始字节。"""
        self.assertEqual(dialog.get_frame_data(), self.snapshot())
        return QDialog.Accepted

    def test_all_protocols_round_trip_editable_parameters(self):
        """分别覆盖现有协议的状态位、位域、字节序、单位和变换字节。"""
        examples = {
            protocols.PROTOCOL_RUILUN: {"tcs_status": True, "speed_alarm": True},
            protocols.PROTOCOL_FZ_SIF: {"protocol_speed_limit": True, "walk_mode": True},
            protocols.PROTOCOL_XINRI: {"current_a": 12.6, "speed_mode": 6, "low_voltage_alarm": True},
            protocols.PROTOCOL_HANGZHOU_ANXIAN: {"voltage_percentage": 42, "hall_fault": True},
            protocols.PROTOCOL_SXSY: {"current_a": -17, "sxsy_p_gear_state": 0x0E},
            protocols.PROTOCOL_CHANGZHOU_XINSIWEI: {"xinsiwei_hall_count": 0x1234, "current_a": -17},
            protocols.PROTOCOL_WUXI_YIGE: {"walk_mode": True, "lithium_soc_mode": True, "soc_percent": 61},
            protocols.PROTOCOL_TAILING_Y34B: {"tailing_actual_speed_mode": True, "speed_kmh": 13.7},
            protocols.PROTOCOL_TAILING_Y34F: {"tailing_real_time_voltage_v": 66.4, "tailing_hdc_indicator": True},
            protocols.PROTOCOL_SHENZHOUXING: {
                "shenzhouxing_time_hour": 19, "shenzhouxing_time_minute": 36, "shenzhouxing_signal_strength": 25,
            },
            protocols.PROTOCOL_YADEA: {"speed_mode": 6, "current_70_flag": True},
            protocols.PROTOCOL_YOUYIBAO: {"side_stand": True, "current_percentage": 71},
            protocols.PROTOCOL_JINGXIAN: {"current_percentage": 42, "speed_mode": 7},
            protocols.PROTOCOL_DONGWEI_GTXH: {"current_a": -15.4, "side_stand": True},
            protocols.PROTOCOL_XINCHI: {"xinchi_total_current_a": 231, "xinchi_bms_fault": True},
            protocols.PROTOCOL_LUYUAN_BMS: {"luyuan_current_a": -18.76, "luyuan_cycle_count": 0x1234},
            protocols.PROTOCOL_LITHIUM_BMS: {"lithium_bms_max_cell_voltage_v": 4.16, "lithium_bms_max_temp_c": -14},
            protocols.PROTOCOL_BATTERY_SINGLE_WIRE: {"soc_percent": 63},
            protocols.PROTOCOL_LISHEN_BMS: {"lishen_temperature_c": -14},
            protocols.PROTOCOL_XINGHENG_BMS: {"xingheng_result0_raw": 0xF0, "xingheng_soc_percent": 50.5},
        }
        self.assertEqual(set(examples), set(protocols.PROTOCOL_DEFINITIONS))
        for protocol, values in examples.items():
            with self.subTest(protocol=protocol):
                self.select(protocol)
                self.assert_round_trip(values)

    def assert_round_trip(self, values):
        """先应用新字节并检查控件，然后从控件恢复原值并检查发送字节。"""
        window = self.window
        previous = window.get_current_status_from_ui()
        before = self.frame(previous)
        raw = self.frame(replace(previous, **values))
        self.assertNotEqual(raw, before)

        window.set_original_frame(raw)
        self.assertEqual(self.snapshot(), raw)
        self.assertEqual(window.configuration_scenario_id(), 4)
        actual = window.get_current_status_from_ui()
        for name, expected in values.items():
            self.assertEqual(getattr(actual, name), expected, name)
        self.assertEqual(window._frame_edit.notice(), "")

        window.current_status = previous
        getattr(window, get_protocol_ui_spec(window.current_protocol).status_writer)()
        window.update_current_frame_display()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(window._get_current_cyclic_frame(), before)

    def test_xingheng_public_fields_and_raw_frame_clear_on_format_change(self):
        """星恒公有报文同步自己的字段；切换到实时格式不会继承旧原始帧。"""
        self.select(protocols.PROTOCOL_XINGHENG_BMS)
        combo = self.window.xingheng_message_combo
        combo.setCurrentIndex(combo.findData(XINGHENG_PUBLIC))
        self.assert_round_trip({"xingheng_rated_capacity_ah": 32.1, "xingheng_current_a": -12.3})
        combo = self.window.xingheng_message_combo
        combo.setCurrentIndex(combo.findData(XINGHENG_REALTIME))
        self.assertIsNone(self.window.custom_frame_data)
        self.assertEqual(len(self.snapshot()), 31)
        self.assertTrue(self.window.frame_config_btn.isEnabled())

    def test_raw_reserved_bytes_manual_checksums_and_unrepresentable_values(self):
        """不能表示的 SOC、保留字节和坏校验都不能被正常字段编辑覆盖。"""
        self.select(protocols.PROTOCOL_LISHEN_BMS)
        raw = [0xA5, 255, 60, 0xEC, 0x9B, 0]
        self.window.set_original_frame(raw)
        self.assertIn("无法用参数表示", self.window.parameter_mode_label.toolTip())
        self.assertEqual(self.window.lishen_temperature_spin.value(), -20)
        self.window.lishen_temperature_spin.setValue(-19)
        self.assertEqual(self.snapshot(), [0xA5, 255, 60, 0xED, 0x9B, 0])
        self.window.lishen_soc_spin.setValue(65)
        self.assertEqual(self.snapshot(), [0xA5, 65, 60, 0xED, 0x9B, 0])
        self.window.normal_radio.click()
        self.assertIsNone(self.window.custom_frame_data)
        self.assertEqual(self.snapshot()[0], 0)

    def test_pluscode_uses_original_serial_number_and_preserves_reserved_bits(self):
        """安显的手写序号和保留位参与原组帧；参数改动不消耗自动流水号。"""
        self.select(protocols.PROTOCOL_HANGZHOU_ANXIAN)
        raw = self.snapshot()
        old_code = self.handler.hangzhou_pluscode_encrypt(raw[1] | ((raw[2] & 0xF0) << 4))
        new_code = self.handler.hangzhou_pluscode_encrypt(0x723)
        raw[1], raw[2] = 0x23, 0x70 | (raw[2] & 0x0F)
        for index in (3, 4, 5, 7, 8, 9, 10):
            raw[index] = (raw[index] - old_code + new_code) & 0xFF
        raw[3] = ((((raw[3] - new_code) & 0xFF) | 0x80) + new_code) & 0xFF
        raw[-1] = reduce(xor, raw[:-1])
        sequence = self.handler.get_current_hangzhou_sequence()

        self.window.set_original_frame(raw)
        self.window.soc_spin.setValue(42)
        raw[9] = (42 + new_code) & 0xFF
        raw[-1] = reduce(xor, raw[:-1])
        self.assertEqual(self.snapshot(), raw)
        self.assertEqual(self.window._get_current_cyclic_frame(), raw)
        self.assertEqual(self.handler.get_current_hangzhou_sequence(), sequence)
        self.window.normal_radio.click()
        self.window._get_current_cyclic_frame()
        self.assertNotEqual(self.handler.get_current_hangzhou_sequence(), sequence)

    def test_unresolved_xinsiwei_raw_frame_round_trips_without_guessing(self):
        """任意非标准 PlusCode 帧仍可查看、保存、发送，并可回到正常表单。"""
        self.select(protocols.PROTOCOL_CHANGZHOU_XINSIWEI)
        raw = [255] * 12
        self.window.set_original_frame(raw)
        self.assertIn("无法唯一反解", self.window.parameter_mode_label.toolTip())
        self.assertFalse(self.window.status_tabs.page_content(0).isEnabled())
        self.assertTrue(self.window.frame_config_btn.isEnabled())
        self.assertEqual(self.window._get_current_cyclic_frame(), raw)
        self.window.apply_configuration(self.window.capture_configuration())
        self.assertEqual(self.snapshot(), raw)
        self.window.normal_radio.click()
        self.window.custom_radio.click()
        self.assertNotEqual(self.snapshot(), raw)
        self.assertTrue(self.window.status_tabs.page_content(0).isEnabled())
