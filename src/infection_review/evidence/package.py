"""带 schema 的病例证据包容器与显式无输出标记。

语义改写自源仓库：
* ``haystack/components/agents/state/state.py::State`` —— get/set/has + schema 校验；
* ``haystack/core/pipeline/component_checks.py::_NoOutputProduced`` —— 发送方运行但
  该槽无值时，写可序列化的显式标记，不用 None 或猜测值冒充。

四类证据（LIS/EMR/HIS/OR）的键位固定，非法写入直接报错。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator

from infection_review.errors import SchemaError

SCHEMA: dict[str, type | tuple[type, ...]] = {
    "manifest": dict,
    "lis": dict,
    "emr": dict,
    "his": dict,
    "or": dict,
}


@dataclass(frozen=True)
class NoOutput:
    """发送方运行但无输出的可序列化标记。"""

    source: str
    reason: str = "上游未返回该源数据"

    def as_dict(self) -> dict[str, Any]:
        return {"__no_output__": True, "source": self.source, "reason": self.reason}

    def __str__(self) -> str:
        return f"<无输出:{self.source}>"


NO_OUTPUT_MARKER = "__no_output__"


def no_output(source: str, reason: str = "上游未返回该源数据") -> NoOutput:
    return NoOutput(source=source, reason=reason)


def is_no_output(value: Any) -> bool:
    return isinstance(value, NoOutput) or (
        isinstance(value, dict) and value.get(NO_OUTPUT_MARKER) is True
    )


def decode(value: Any) -> Any:
    """把 JSON 里的标记还原成 NoOutput 对象。"""
    if is_no_output(value) and not isinstance(value, NoOutput):
        return NoOutput(source=str(value.get("source", "")), reason=str(value.get("reason", "")))
    if isinstance(value, dict):
        return {key: decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [decode(item) for item in value]
    return value


def encode(value: Any) -> Any:
    """序列化；None 只允许出现在 manifest 的可选字段，证据槽缺项必须用标记。"""
    if isinstance(value, NoOutput):
        return value.as_dict()
    if isinstance(value, dict):
        return {key: encode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [encode(item) for item in value]
    return value


class EvidencePackage:
    """固定键位的证据包；不认识外来键，非法类型直接抛 SchemaError。"""

    __slots__ = ("_data",)

    def __init__(self, initial: dict[str, Any] | None = None):
        self._data: dict[str, Any] = {}
        for key, value in (initial or {}).items():
            self.set(key, value)

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(SCHEMA)

    def has(self, key: str) -> bool:
        return key in self._data and not is_no_output(self._data[key])

    def get(self, key: str, default: Any = None) -> Any:
        if key not in SCHEMA:
            raise SchemaError(f"证据包无此键位：{key}（合法键：{', '.join(SCHEMA)}）")
        return self._data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        expected = SCHEMA.get(key)
        if expected is None:
            raise SchemaError(f"证据包拒绝未知键：{key}")
        if value is None:
            raise SchemaError(f"证据包 {key} 不接受 None；缺项请用 no_output('{key}')")
        if isinstance(value, NoOutput):
            value = value.as_dict()
        if not isinstance(value, expected):
            raise SchemaError(f"证据包 {key} 需要 {expected.__name__}，实得 {type(value).__name__}")
        self._data[key] = value

    def missing(self) -> list[str]:
        """返回缺项槽位（值不存在或是显式无输出标记）。"""
        return [key for key in SCHEMA if not self.has(key)]

    def iter_items(self) -> Iterator[tuple[str, Any]]:
        return iter(self._data.items())

    def to_dict(self) -> dict[str, Any]:
        return encode({"manifest": self._data.get("manifest", {})}|self._data)

    @classmethod
    def from_bundle(cls, bundle: dict[str, Any]) -> "EvidencePackage":
        """从样例/适配器的原始内部结构构建；缺源写显式无输出标记。"""
        package = cls()
        default_keys: dict[str, str] = {"lis": "results", "emr": "documents", "his": "orders", "or": "record"}
        for key in SCHEMA:
            value = bundle.get(key)
            if value is None:
                if key == "manifest":
                    value = {}
                elif key == "or":
                    value = {"record": {}}
                else:
                    value = no_output(key, f"样例/适配器未提供 {key} 源").as_dict()
            if key == "or" and isinstance(value, dict) and not value.get("record"):
                value = no_output("or", "手麻系统未返回手术记录").as_dict()
            if isinstance(value, dict) and key != "manifest" and default_keys[key] not in value:
                value = no_output(key, f"{key} 源返回结构缺 {default_keys[key]}").as_dict()
            package.set(key, decode(value))
        return package


__all__ = [
    "SCHEMA",
    "EvidencePackage",
    "NoOutput",
    "no_output",
    "is_no_output",
    "decode",
    "encode",
]
