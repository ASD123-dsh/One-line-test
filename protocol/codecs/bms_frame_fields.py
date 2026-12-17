#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""电池协议的表单字段；固定头、保留位及未知字段由原始帧持有。"""

from ..definitions import (
    PROTOCOL_BATTERY_SINGLE_WIRE,
    PROTOCOL_LISHEN_BMS,
    PROTOCOL_LITHIUM_BMS,
    PROTOCOL_LUYUAN_BMS,
    PROTOCOL_XINCHI,
    PROTOCOL_XINGHENG_BMS,
)
from ..frame_fields import byte, field, flags, sign_magnitude, signed_byte, word


def _xingheng_measurements(start):
    """公有和实时两种报文共用的测量值，只是偏移不同。"""
    return (
        byte("xingheng_soc_percent", start, convert=lambda value: value / 2),
        word("xingheng_voltage_v", start + 1, little=True, convert=lambda value: value / 10),
        word("xingheng_current_a", start + 3, little=True, convert=lambda value: (value - 5000) / 10),
        byte("xingheng_max_temperature_c", start + 5, convert=lambda value: value - 40),
        byte("xingheng_min_temperature_c", start + 6, convert=lambda value: value - 40),
        byte("xingheng_mos_temperature_c", start + 7, convert=lambda value: value - 40),
        byte("xingheng_fault_code", start + 8),
    )


BMS_FRAME_FIELDS = {
    PROTOCOL_BATTERY_SINGLE_WIRE: (byte("soc_percent", 1),),
    PROTOCOL_LISHEN_BMS: (
        byte("soc_percent", 1),
        byte("lishen_total_voltage_v", 2),
        byte("lishen_temperature_c", 3, convert=signed_byte),
    ),
    PROTOCOL_LITHIUM_BMS: (
        *flags(2, ("alarm_enable", "high_temp_alarm", "low_temp_alarm", "soh_low", "mos_fault",
                   "short_circuit_fault"), prefix="lithium_bms_"),
        byte("lithium_bms_max_cell_voltage_v", 3, convert=lambda value: (value + 185) / 100),
        byte("soc_percent", 4),
        byte("lithium_bms_total_voltage_v", 5),
        byte("lithium_bms_max_temp_c", 6, convert=sign_magnitude),
        byte("lithium_bms_min_temp_c", 7, convert=sign_magnitude),
        word("lithium_bms_cycle_count", 8),
        byte("lithium_bms_min_cell_voltage_v", 10, convert=lambda value: (value + 185) / 100),
    ),
    PROTOCOL_LUYUAN_BMS: (
        *flags(1, ("charge_mos", "discharge_mos", "predischarge_mos", "charge_enable",
                   "charger_connected"), prefix="luyuan_"),
        byte("soc_percent", 2),
        word("luyuan_cycle_count", 3, little=True),
        byte("luyuan_temperature_c", 5, convert=signed_byte),
        word("luyuan_max_cell_voltage_mv", 6, little=True),
        word("luyuan_min_cell_voltage_mv", 8, little=True),
        word("luyuan_current_a", 10, little=True, convert=lambda value: sign_magnitude(value, 0x8000) / 100),
        byte("luyuan_total_voltage_v", 12),
        byte("luyuan_soh_percent", 13),
    ),
    PROTOCOL_XINCHI: (
        *flags(1, ("charge_mos", "discharge_mos", "high_temp_fault", "low_temp_fault",
                   "over_voltage_fault", "under_voltage_fault", None, "bms_fault"), prefix="xinchi_"),
        byte("soc_percent", 2),
        word("xinchi_cycle_count", 3, little=True),
        byte("xinchi_temperature_c", 5, convert=signed_byte),
        word("xinchi_total_voltage_v", 6, little=True, convert=lambda value: value / 10),
        byte("xinchi_total_current_a", 8),
    ),
    PROTOCOL_XINGHENG_BMS: {
        20: (
            byte("xingheng_version", 1),
            byte("xingheng_manufacturer", 2),
            byte("xingheng_model", 3),
            byte("xingheng_material", 4),
            word("xingheng_rated_voltage_v", 5, little=True, convert=lambda value: value / 10),
            word("xingheng_rated_capacity_ah", 7, little=True, convert=lambda value: value / 10),
            *_xingheng_measurements(9),
            byte("xingheng_work_state", 18),
        ),
        31: (
            byte("xingheng_version", 1),
            *_xingheng_measurements(3),
            field("xingheng_work_state", (12, 0x1F)),
            field("xingheng_response_device", (12, 0xE0)),
            byte("xingheng_bms_status_raw", 13),
            word("xingheng_cycle_count", 14, little=True),
            word("xingheng_max_cell_mv", 16, little=True),
            word("xingheng_min_cell_mv", 18, little=True),
            byte("xingheng_max_cell_index", 20),
            byte("xingheng_min_cell_index", 21),
            byte("xingheng_regen_current_a", 22, convert=lambda value: value / 10),
            word("xingheng_charge_voltage_v", 23, little=True, convert=lambda value: value / 10),
            byte("xingheng_charge_current_a", 25, convert=lambda value: value / 10),
            byte("xingheng_charge_state", 26),
            byte("xingheng_key_raw", 27),
            byte("xingheng_result0_raw", 28),
            byte("xingheng_result1_raw", 29),
        ),
    },
}
