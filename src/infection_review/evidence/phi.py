"""PHI 字段级脱敏钩子。

界面、日志、台账只出现掩码或哈希；原文只允许存在于在途内存与待发报文。
脱敏是可重放的纯函数，便于在钩子层统一调用并用测试锁死。
"""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

#: 这些键的值在落盘/展示前一律掩码（待发报文构造时不调用本模块）
SENSITIVE_KEYS = frozenset(
    {
        "name",
        "patient_name",
        "姓名",
        "患者姓名",
        "inpatient_no",
        "住院号",
        "patient_ref",
        "患者编号",
        "id_card",
        "身份证",
        "phone",
        "联系电话",
    }
)

_HASH_KEYS = frozenset({"case_ref", "encounter_id", "encounter_ref", "住院流水号"})

_NAME_LABEL = re.compile(r"(姓名|患者姓名|患者)\s*[:：]?\s*([\u4e00-\u9fa5]{2,4})")
_INPATIENT_NO = re.compile(r"(住院号|inpatient_no)\s*[:：=]?\s*(\d{6,})")
_LONG_DIGITS = re.compile(r"(?<![\w<])\d{8,}(?![\w>])")


def hash_phi(value: str, *, salt: str = "infection-review") -> str:
    """不可逆脱敏主键（同一输入稳定，便于台账按病例反查）。"""
    digest = hashlib.sha256(f"{salt}|{value}".encode("utf-8")).hexdigest()
    return f"sha256:{digest[:16]}"


def mask(value: str) -> str:
    """展示用掩码：保留首尾各 1 位，中间用 * 代替。"""
    text = str(value)
    if len(text) <= 1:
        return "*" * len(text)
    if len(text) == 2:
        return text[0] + "*"
    return text[0] + "*" * (len(text) - 2) + text[-1]


def redact_text(text: str) -> str:
    """文本级兜底脱敏：显式标签 + 长数字住院号。"""
    result = _NAME_LABEL.sub(lambda m: f"{m.group(1)}：{mask(m.group(2))}", text)
    result = _INPATIENT_NO.sub(lambda m: f"{m.group(1)}：{mask(m.group(2))}", result)
    return _LONG_DIGITS.sub(lambda m: mask(m.group(0)), result)


def redact_payload(value: Any, *, field: str = "") -> Any:
    """结构化脱敏；哈希键只留哈希，敏感键只留掩码。"""
    if isinstance(value, dict):
        return {
            key: (
                hash_phi(str(item)) if key in _HASH_KEYS and item not in (None, "") else
                mask(str(item)) if key in SENSITIVE_KEYS and item not in (None, "") else
                redact_payload(item, field=key)
            )
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_payload(item, field=field) for item in value]
    if isinstance(value, str):
        return mask(value) if field in SENSITIVE_KEYS else redact_text(value)
    return value


def assert_no_phi(text: str, *, secrets: tuple[str, ...] = ()) -> None:
    """测试与自检用：文本中不得出现给定明文。"""
    leftovers = [secret for secret in secrets if secret and secret in text]
    if leftovers:
        raise AssertionError(f"日志/台账出现 PHI 明文：{json.dumps(leftovers, ensure_ascii=False)}")
