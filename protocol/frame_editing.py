#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""表单与原始帧的共享同步规则，不读取控件、不递增发送流水号。"""

from dataclasses import dataclass, replace
from typing import Optional

from .codecs.bms_frame_fields import BMS_FRAME_FIELDS
from .codecs.vehicle_frame_fields import VEHICLE_FRAME_FIELDS
from .constants import PLUSCODE_BYTE_OFFSETS, VOLTAGE_OPTIONS
from .definitions import (
    PROTOCOL_CHANGZHOU_XINSIWEI,
    PROTOCOL_HANGZHOU_ANXIAN,
    PROTOCOL_JINGXIAN,
    PROTOCOL_SXSY,
)
from .frame_utils import normalize_frame
from .models import StatusBits


FRAME_FIELDS = {**VEHICLE_FRAME_FIELDS, **BMS_FRAME_FIELDS}
_SEQUENCE_PLUSCODE = {
    PROTOCOL_HANGZHOU_ANXIAN: ("hangzhou_pluscode_encrypt", True),
    PROTOCOL_JINGXIAN: ("jingxian_pluscode_encrypt", False),
    PROTOCOL_SXSY: ("sxsy_pluscode_encrypt", True),
}
UNDECODABLE_FRAME = "PlusCode 无法唯一反解：保留原始帧；切换预设可恢复参数编辑。"
PARTIAL_FRAME = "部分数据无法用参数表示，未改动的原始字节仍保留。"


def fields_for(protocol, length):
    """按协议及帧长定位映射，例如星恒的公有帧和实时帧。"""
    layout = FRAME_FIELDS[protocol]
    return layout[length] if isinstance(layout, dict) else layout


def frame_checksum(handler, protocol, frame):
    """使用当前协议的校验规则计算最后一个字节。"""
    if handler.get_protocol_checksum_mode(protocol) == "sum":
        return handler._sum_checksum(frame[:-1])
    return handler._xor_checksum(frame[:-1])


def _offset_pluscode(frame, offset):
    """仅平移 PlusCode 涉及的数据字节，头和流水号原样保留。"""
    result = list(frame)
    for index in PLUSCODE_BYTE_OFFSETS:
        result[index] = (frame[index] + offset) & 0xFF
    return result


def _sequence_code(handler, protocol, frame):
    """用该帧自己的流水号计算字节偏移，不使用处理器的当前序号。"""
    method, has_high_nibble = _SEQUENCE_PLUSCODE[protocol]
    sequence = frame[1] | ((frame[2] & 0xF0) << 4 if has_high_nibble else 0)
    return getattr(handler, method)(sequence)


def _decode_xinsiwei_wire(handler, frame, references):
    """优先复用已知明文，任意外部帧只有唯一标准解才回填。"""
    for payload in references:
        if payload is not None:
            # 头、序号和电流未偏移；改变它们后仍需验证 PlusCode 是否吻合。
            candidate = list(payload)
            for index in (0, 1, 2, 6):
                candidate[index] = frame[index]
            if handler._encode_xinsiwei_wire_frame(candidate)[:-1] == frame[:-1]:
                return candidate

    voltage_codes = {0, *(mask for _, mask in VOLTAGE_OPTIONS)}
    match = None
    for code in range(256):
        candidate = _offset_pluscode(frame, -code)
        # 排除不符合现有协议编码的解，不以相近值猜测原始帧。
        if (candidate[3] | candidate[5]) & 0x80:
            continue
        if (candidate[9] > 100 and candidate[9] != 0xEE) or candidate[10] not in voltage_codes:
            continue
        candidate[-1] = handler._xor_checksum(candidate[:-1])
        if handler.xinsiwei_pluscode_encrypt(candidate) != code:
            continue
        if match is not None:
            return None
        match = candidate
    return match


def _form_payload(handler, protocol, status):
    """调用现有编码器建立明文对照，不用反解来猜测已知的表单值。"""
    if protocol == PROTOCOL_CHANGZHOU_XINSIWEI:
        success, error = handler.validate_status_bits(status)
        if not success:
            raise ValueError(error)
        return tuple(handler._build_xinsiwei_plain_frame(status))

    success, frame, error = handler.generate_frame_for_preview(status)
    if not success:
        raise ValueError(error)
    if protocol in _SEQUENCE_PLUSCODE:
        frame = _offset_pluscode(frame, -_sequence_code(handler, protocol, frame))
    return tuple(frame)


def decode_frame_controls(handler, protocol, frame, previous, previous_edit=None):
    """回填可表示字段；超范围或冲突值不夹取，仍留在原始帧。"""
    length = handler.get_protocol_frame_length(protocol, previous)
    raw = normalize_frame(frame, expected_length=length)
    if not handler.validate_status_bits(previous)[0]:
        previous = StatusBits(protocol_name=protocol, xingheng_message_id=previous.xingheng_message_id)
    baseline = _form_payload(handler, protocol, previous)
    if protocol == PROTOCOL_CHANGZHOU_XINSIWEI:
        reference = previous_edit.payload if previous_edit is not None else None
        payload = _decode_xinsiwei_wire(handler, raw, (reference, baseline))
    elif protocol in _SEQUENCE_PLUSCODE:
        payload = _offset_pluscode(raw, -_sequence_code(handler, protocol, raw))
    else:
        payload = raw

    layout = fields_for(protocol, length)
    fields = layout if payload is not None else tuple(
        item for item in layout if all(offset not in PLUSCODE_BYTE_OFFSETS for offset, _ in item.parts)
    )
    frame_to_read = raw if payload is None else payload
    state = _project_fields(handler, fields, frame_to_read, baseline, previous)
    return state, tuple(payload) if payload is not None else None


def _project_fields(handler, fields, frame, baseline, previous):
    """先按整组校验，避免最高/最低值同时变化时被顺序误拦截。"""
    state = replace(previous)
    changes = []
    for item in fields:
        # 未变的字段保留用户原先的表示，例如车速换算成了同一个霍尔计数。
        value = item.value(frame)
        same_context = all(getattr(state, name) == getattr(previous, name) for name in item.depends_on)
        if value == item.value(baseline) and same_context:
            continue
        values = item.decode(value, state)
        if values:
            for name, new_value in values.items():
                setattr(state, name, new_value)
            changes.append((item, value))

    if handler.validate_status_bits(state)[0]:
        return state

    # 任意测试帧可能带越界值。仍尝试回填其他可独立表示的字段。
    state = previous
    for item, value in changes:
        values = item.decode(value, state)
        if not values:
            continue
        candidate = replace(state, **values)
        if handler.validate_status_bits(candidate)[0]:
            state = candidate
    return state


@dataclass(frozen=True)
class FrameEdit:
    """保存一份原始帧和当前表单对照，便于预览试算、回滚和循环取帧。"""

    protocol: str
    frame: tuple[int, ...]
    payload: Optional[tuple[int, ...]]
    baseline: tuple[int, ...]
    keep_checksum: bool

    @classmethod
    def capture(cls, handler, protocol, frame, payload, status, *, keep_checksum=None):
        """用实际回填后的控件值建立对照，不把界面未能表示的字节覆盖掉。"""
        if keep_checksum is None:
            keep_checksum = frame[-1] != frame_checksum(handler, protocol, frame)
        return cls(protocol, tuple(frame), payload, _form_payload(handler, protocol, status), keep_checksum)

    def notice(self):
        """只在当前表单不能完整表达帧数据时提示。"""
        if self.payload is None:
            return UNDECODABLE_FRAME
        if any(
            item.value(self.payload) != item.value(self.baseline)
            for item in fields_for(self.protocol, len(self.frame))
        ):
            return PARTIAL_FRAME
        return ""

    def with_status(self, handler, status):
        """仅把表单实际改动的字段合入原始字节，其余字节不动。"""
        encoded = _form_payload(handler, self.protocol, status)
        fields = fields_for(self.protocol, len(self.frame))
        changed = [item for item in fields if item.value(self.baseline) != item.value(encoded)]
        if not changed:
            return self
        if self.payload is None:
            raise ValueError(UNDECODABLE_FRAME)

        payload = list(self.payload)
        for item in changed:
            item.overlay(payload, encoded)

        if self.protocol == PROTOCOL_CHANGZHOU_XINSIWEI:
            frame = handler._encode_xinsiwei_wire_frame(payload)
        elif self.protocol in _SEQUENCE_PLUSCODE:
            frame = _offset_pluscode(payload, _sequence_code(handler, self.protocol, payload))
        else:
            frame = payload.copy()
        frame[-1] = self.frame[-1] if self.keep_checksum else frame_checksum(handler, self.protocol, frame)
        return replace(self, frame=tuple(frame), payload=tuple(payload), baseline=encoded)
