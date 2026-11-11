# -*- coding: utf-8 -*-
"""
Python implementation of com.nankang.cati.nutil.utility.MsXmlConvert.
Matches CatiSurveyXMLWriter2 / CatiSurveyXMLReader2 character encoding and decoding.
"""
import re

try:
    from .char_ranges import START_NC_NAME_RANGES, NC_NAME_RANGES
except (ImportError, ValueError):
    from char_ranges import START_NC_NAME_RANGES, NC_NAME_RANGES

# Build fast lookup tables for BMP characters (0 to 65535)
_IS_START_NC_NAME = bytearray(65536)
for _start, _end in START_NC_NAME_RANGES:
    for _c in range(_start, _end + 1):
        _IS_START_NC_NAME[_c] = 1

_IS_NC_NAME = bytearray(65536)
for _start, _end in NC_NAME_RANGES:
    for _c in range(_start, _end + 1):
        _IS_NC_NAME[_c] = 1

_ENCODE_CHAR_PATTERN = re.compile(r"_[Xx](?:[0-9a-fA-F]{4}|[0-9a-fA-F]{8})_")
_DECODE_CHAR_PATTERN = re.compile(r"_[Xx]([0-9a-fA-F]{4}|[0-9a-fA-F]{8})_")


def is_start_nc_name_char(ch: str) -> bool:
    code = ord(ch)
    if code < 65536:
        return _IS_START_NC_NAME[code] == 1
    return False


def is_nc_name_char(ch: str) -> bool:
    code = ord(ch)
    if code < 65536:
        return _IS_NC_NAME[code] == 1
    return False


def encode_local_name(name: str) -> str:
    """
    Encodes a string using XML local name encoding rules (_xHHHH_).
    Matches MsXmlConvert.encodeLocalName(name).
    """
    if not name:
        return "" if name is not None else None

    # Find all occurrences of _[Xx]([0-9a-fA-F]{4}|[0-9a-fA-F]{8})_
    # In Java, any underscore starting such a sequence must be encoded as _x005f_
    encoded_token_starts = set(m.start() for m in _ENCODE_CHAR_PATTERN.finditer(name))

    buf = []
    i = 0
    n = len(name)

    while i < n:
        ch = name[i]
        code = ord(ch)

        # Check if this character is the start of an already encoded pattern
        if i in encoded_token_starts:
            # The underscore itself must be encoded
            buf.append("_x005f_")
            i += 1
            continue

        # Check surrogate pair (non-BMP characters, code > 0xFFFF)
        if code > 0xFFFF:
            buf.append(f"_x{code:08x}_")
            i += 1
            continue

        if i == 0:
            # First character must be a valid StartNCNameChar
            if is_start_nc_name_char(ch):
                buf.append(ch)
            else:
                buf.append(f"_x{code:04x}_")
        else:
            # Subsequent characters must be a valid NCNameChar
            if is_nc_name_char(ch):
                buf.append(ch)
            else:
                buf.append(f"_x{code:04x}_")
        i += 1

    return "".join(buf)


def decode_name(name: str) -> str:
    """
    Decodes an encoded XML name (_xHHHH_ / _xHHHHHHHH_) back to original string.
    Matches MsXmlConvert.decodeName(name).
    """
    if not name or "_" not in name:
        return name

    def replace_match(m):
        hex_str = m.group(1)
        code = int(hex_str, 16)
        if code > 0x10FFFF:
            return m.group(0)
        return chr(code)

    return _DECODE_CHAR_PATTERN.sub(replace_match, name)
