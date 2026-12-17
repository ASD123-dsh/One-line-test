#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原始帧字段映射的共用构件：只读取和替换明确归属于表单的位。"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class FrameField:
    """按从高到低的顺序组合字节中的掩码；其余位继续由原始帧持有。"""

    parts: tuple[tuple[int, int], ...]
    decode: Callable
    depends_on: tuple[str, ...] = ()

    def value(self, frame):
        """提取一个完整字段，支持跨字节或不连续的位段。"""
        value = 0
        for offset, mask in self.parts:
            shift = (mask & -mask).bit_length() - 1
            value = (value << (mask.bit_length() - shift)) | ((frame[offset] & mask) >> shift)
        return value

    def overlay(self, frame, encoded):
        """只替换该字段的所有位，不改同一字节内的其他字段。"""
        for offset, mask in self.parts:
            frame[offset] = (frame[offset] & ~mask) | (encoded[offset] & mask)


def field(name, *parts, convert=None):
    """声明一个普通数值字段，按需转换有符号值、比例等。"""
    def decode(value, _state):
        return {name: convert(value) if convert else value}

    return FrameField(parts, decode)


def flags(offset, names, *, top=7, prefix=""):
    """由高位到低位声明复选框；None 表示原始保留位。"""
    return tuple(
        field(prefix + name, (offset, 1 << (top - i)), convert=bool)
        for i, name in enumerate(names)
        if name is not None
    )


def byte(name, offset, *, convert=None):
    """声明拥有完整字节的表单字段。"""
    return field(name, (offset, 0xFF), convert=convert)


def word(name, offset, *, little=False, convert=None):
    """声明由连续两字节组成的表单字段。"""
    high, low = (offset + 1, offset) if little else (offset, offset + 1)
    return field(name, (high, 0xFF), (low, 0xFF), convert=convert)


def signed_byte(value):
    """将八位补码还原为有符号整数。"""
    return value - 256 if value & 0x80 else value


def sign_magnitude(value, sign=0x80):
    """还原符号位加绝对值编码。"""
    return -(value & (sign - 1)) if value & sign else value
