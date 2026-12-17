#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仪表协议明文布局：只登记现有表单有对应语义的字节和位。"""

from ..constants import VOLTAGE_OPTIONS
from ..definitions import (
    PROTOCOL_CHANGZHOU_XINSIWEI,
    PROTOCOL_DONGWEI_GTXH,
    PROTOCOL_FZ_SIF,
    PROTOCOL_HANGZHOU_ANXIAN,
    PROTOCOL_JINGXIAN,
    PROTOCOL_RUILUN,
    PROTOCOL_SHENZHOUXING,
    PROTOCOL_SXSY,
    PROTOCOL_TAILING_Y34B,
    PROTOCOL_TAILING_Y34F,
    PROTOCOL_WUXI_YIGE,
    PROTOCOL_XINRI,
    PROTOCOL_YADEA,
    PROTOCOL_YOUYIBAO,
)
from ..frame_fields import FrameField, byte, field, flags, sign_magnitude, signed_byte, word


STATUS2 = ("hall_fault", "throttle_fault", "controller_fault", "under_voltage", "cruise")
STATUS3 = ("motor_running", "brake", "controller_protect", "regen_charging", "anti_runaway")
STATUS4 = ("ekk_enable", "over_current", "stall_protect", "reverse", "electronic_brake", "speed_limit")
VOLTAGE_NAMES = tuple(name for name, _ in VOLTAGE_OPTIONS)


def _voltage_field(offset, options=VOLTAGE_OPTIONS, *, mask=0xFF):
    """电压单选互斥；组合值没有对应项，清空表单但不更改原字节。"""
    def decode(value, _state):
        chosen = next((name for name, code in options if value == code), None)
        return {name: name == chosen for name in VOLTAGE_NAMES}

    return FrameField(((offset, mask),), decode)


def _soc_field(*, flagged=False, fault=None, voltage=False):
    """按协议解释 SOC 故障值、有效标记和普通电压值。"""
    def decode(value, state):
        values = {"soc_fault": value == fault} if fault is not None else {}
        if value == fault:
            return values
        if flagged and not voltage and value and not 0x80 <= value <= 0xE4:
            return None
        if flagged:
            lithium = bool(value & 0x80)
            values["lithium_soc_mode"] = lithium
            if lithium:
                values["soc_percent"] = value & 0x7F
            elif voltage:
                values["shenzhouxing_real_time_voltage_v"] = value
        else:
            values["soc_percent"] = value
        return values

    return FrameField(((9, 0xFF),), decode)


def _decode_hall_count(value, _state):
    """原始字节只给出计数；修改该字时不猜测兼容车速。"""
    return {"hall_count": value, "speed_kmh": 0.0}


def _decode_tailing_speed(value, state):
    """台铃按 Status4.D6 区分实际车速和霍尔计数。"""
    if state.tailing_actual_speed_mode:
        return {"speed_kmh": value / 10}
    return _decode_hall_count(value, state)


def _status2(high=None, d1="assist", d0="motor_phase_loss"):
    """复用通用故障布局并为不同协议明确标出复用位。"""
    return flags(3, (high, *STATUS2, d1, d0))


def _status3(high="gear_four", names=STATUS3, *, wide=False):
    """高位是独立标志或档位的最高位，不能同时解释。"""
    speed_parts = ((4, 0x80), (4, 0x03)) if wide else ((4, 0x03),)
    return (
        *flags(4, (None if wide else high, *names)),
        field("speed_mode", *speed_parts),
    )


def _status4(high=None, d6="one_key_enable", *, names=STATUS4):
    """复用通用运行标志，协议占用不同位时显式替换。"""
    return flags(5, (high, d6, *names))


def _vehicle(
    status1, status2, status3, status4, data8=(), data9=(), extra=(), *,
    current=signed_byte, hall=_decode_hall_count, hall_dependencies=(),
):
    """按字节顺序组合仪表布局，先读状态位再解释有条件的数据字。"""
    return (
        *status1, *status2, *status3, *status4,
        byte("current_a", 6, convert=current),
        FrameField(((7, 0xFF), (8, 0xFF)), hall, hall_dependencies),
        *data8, *data9, *extra,
    )


_SIDE_STAND = flags(2, ("side_stand", None, "p_gear_protect"), top=3)
_VOLTAGE = (_voltage_field(10),)
_FZ_VOLTAGE = (_voltage_field(
    10,
    (("voltage_48v", 1), ("voltage_60v", 2), ("voltage_64v", 4),
     ("voltage_72v", 8), ("voltage_84v", 16), ("voltage_96v", 32)),
    mask=0x7E,
),)
_VOLTAGE_PERCENT = (byte("voltage_percentage", 9),)
_CURRENT_PERCENT = (byte("current_percentage", 10),)
_SOC = (_soc_field(),)
_LITHIUM_SOC = (_soc_field(flagged=True),)
_TAILING_STATUS1 = (*_SIDE_STAND, *flags(2, ("tailing_national_standard",), top=0))
_TAILING_STATUS11 = flags(11, (
    "dual_soc", "display_sleep", "speed_15kmh_warning", "brake_fault",
), top=3, prefix="tailing_")


VEHICLE_FRAME_FIELDS = {
    PROTOCOL_RUILUN: _vehicle(
        flags(2, ("distance_mode", "speed_alarm", "p_gear_protect", "tcs_status"), top=3),
        _status2(), _status3(), _status4("current_70_flag"),
        (_soc_field(flagged=True, fault=0xEE),), _VOLTAGE,
    ),
    PROTOCOL_YADEA: _vehicle(
        _SIDE_STAND, _status2(), _status3(wide=True), _status4("current_70_flag"),
        _SOC, _CURRENT_PERCENT,
    ),
    PROTOCOL_YOUYIBAO: _vehicle(
        flags(2, ("p_gear_protect", "side_stand"), top=3),
        _status2(), _status3(), _status4("current_70_flag"), _SOC, _CURRENT_PERCENT,
    ),
    PROTOCOL_FZ_SIF: _vehicle(
        flags(2, ("side_stand", "protocol_speed_limit", "p_gear_protect"), top=3),
        _status2("walk_mode"), _status3(), _status4("cloud_power_mode"),
        _VOLTAGE_PERCENT, _FZ_VOLTAGE,
    ),
    PROTOCOL_WUXI_YIGE: _vehicle(
        _SIDE_STAND, _status2("walk_mode"), _status3(), _status4("cloud_power_mode"),
        _LITHIUM_SOC, _VOLTAGE,
    ),
    PROTOCOL_HANGZHOU_ANXIAN: _vehicle(
        flags(2, ("protocol_speed_limit", "p_gear_protect"), top=2),
        _status2(), _status3(), _status4(), _VOLTAGE_PERCENT, _VOLTAGE,
    ),
    PROTOCOL_JINGXIAN: _vehicle(
        _SIDE_STAND, _status2("walk_mode"), _status3(wide=True), _status4("current_70_flag"),
        _VOLTAGE_PERCENT, _CURRENT_PERCENT,
    ),
    PROTOCOL_CHANGZHOU_XINSIWEI: _vehicle(
        flags(2, ("reserved_d3", "reserved_d2", "reserved_d1", "reserved_d0"), top=3, prefix="xinsiwei_"),
        _status2(), _status3(), _status4(), (_soc_field(fault=0xEE),), _VOLTAGE,
        hall=lambda value, _state: {"xinsiwei_hall_count": value},
    ),
    PROTOCOL_SXSY: _vehicle(
        (field("sxsy_p_gear_state", (2, 0x0F)),),
        _status2(), _status3("sxsy_three_speed"), _status4(), _VOLTAGE_PERCENT,
        (byte("soc_percent", 10),), current=sign_magnitude,
    ),
    PROTOCOL_TAILING_Y34B: _vehicle(
        _TAILING_STATUS1, _status2("walk_mode"), _status3(),
        _status4("cloud_power_mode", "tailing_actual_speed_mode", names=(*STATUS4[:-1], None)),
        _LITHIUM_SOC, _VOLTAGE, _TAILING_STATUS11,
        hall=_decode_tailing_speed, hall_dependencies=("tailing_actual_speed_mode",),
    ),
    PROTOCOL_TAILING_Y34F: _vehicle(
        _TAILING_STATUS1, _status2("walk_mode", "tailing_tire_pressure_low", None),
        _status3(names=("tailing_tcs_indicator", "brake", "tailing_hdc_indicator", "regen_charging", None)),
        (*_status4("cloud_power_mode", "tailing_actual_speed_mode",
                   names=("tailing_dual_undervoltage", "over_current", "stall_protect", "reverse")),
         field("tailing_seat_state", (5, 0x03))),
        _LITHIUM_SOC, _VOLTAGE,
        (*_TAILING_STATUS11, *flags(11, (
            "display_voltage_from_data", "battery_over_temp", "battery_over_current", "battery_over_voltage",
        ), prefix="tailing_"), word("tailing_real_time_voltage_v", 12, convert=lambda value: value / 10)),
        hall=_decode_tailing_speed, hall_dependencies=("tailing_actual_speed_mode",),
    ),
    PROTOCOL_SHENZHOUXING: _vehicle(
        flags(2, ("side_stand", "shenzhouxing_hdc", "p_gear_protect", "shenzhouxing_hhc"), top=3),
        _status2("shenzhouxing_tcs"),
        _status3(names=("motor_running", "shenzhouxing_brake_fault", *STATUS3[2:])),
        flags(5, (
            "shenzhouxing_bluetooth", "shenzhouxing_time_display", "shenzhouxing_4g_signal_indicator",
            "shenzhouxing_position_indicator", "stall_protect", "reverse", "brake", "speed_limit",
        )),
        (_soc_field(flagged=True, voltage=True),), _VOLTAGE,
        (
            field("shenzhouxing_signal_strength", (11, 0xF8)),
            field("shenzhouxing_time_hour", (11, 0x07), (12, 0xC0)),
            field("shenzhouxing_time_minute", (12, 0x3F)),
            *flags(13, ("push_assist", "p_blink"), prefix="shenzhouxing_"),
        ),
    ),
    PROTOCOL_DONGWEI_GTXH: _vehicle(
        (*flags(2, ("p_gear_protect",), top=3), _voltage_field(2, (
            ("voltage_48v", 2), ("voltage_60v", 1), ("voltage_72v", 3),
            ("voltage_80v", 4), ("voltage_96v", 5),
        ), mask=0x07)),
        _status2(), _status3(wide=True), _status4("current_70_flag", "side_stand"),
        _SOC, _CURRENT_PERCENT, current=lambda value: signed_byte(value) / 5,
    ),
    PROTOCOL_XINRI: _vehicle(
        flags(2, ("p_gear_protect", "low_voltage_alarm"), top=3),
        flags(3, ("hall_fault", "throttle_fault", "controller_fault", None, "cruise"), top=6),
        _status3(names=(None, "brake"), wide=True), flags(5, ("one_key_enable",), top=6),
        current=lambda value: value / 5,
    ),
}
