"""Minimise personally identifiable data sent to external LLM providers."""
from __future__ import annotations

import re
from typing import Any


_PHONE = re.compile(r'(?<!\d)(?:\+?86[- ]?)?1[3-9]\d{9}(?!\d)')
_EMAIL = re.compile(r'(?<![\w.-])[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}(?![\w.-])')
_ID_CARD = re.compile(r'(?<!\d)\d{17}[\dXx](?!\d)')
_ADDRESS = re.compile(r'(?:(?:北京市|上海市|天津市|重庆市|[\u4e00-\u9fff]{2,8}(?:省|市|区|县)).{0,24}(?:路|街|巷|号|栋|室))')


def redact_sensitive_text(text: str) -> str:
    value = text or ''
    value = _PHONE.sub('[PHONE]', value)
    value = _EMAIL.sub('[EMAIL]', value)
    value = _ID_CARD.sub('[ID_CARD]', value)
    return _ADDRESS.sub('[ADDRESS]', value)


def redact_payload(value: Any) -> Any:
    """Recursively redact payload text without changing source IDs or structure."""
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, list):
        return [redact_payload(item) for item in value]
    if isinstance(value, dict):
        return {key: redact_payload(item) for key, item in value.items()}
    return value
