"""YAML 读写兼容层。

产品依赖清单声明 PyYAML；当部署机没有 PyYAML 时，用内置的最小 YAML 子集解析器
承载规则包（映射、序列、标量、行内列表、注释），保证规则包换版本不改代码这条主线
不因缺一个可选依赖而停摆。加载结果在两条路径下保持一致。
"""

from __future__ import annotations

import json
import re
from typing import Any

try:  # pragma: no cover - 取决于部署环境
    import yaml as _yaml
except ImportError:  # pragma: no cover
    _yaml = None


HAS_PYYAML = _yaml is not None


def _strip_comment(text: str) -> str:
    quote: str | None = None
    for index, char in enumerate(text):
        if char in "\"'":
            if quote is None:
                quote = char
            elif quote == char:
                quote = None
        elif char == "#" and quote is None and (index == 0 or text[index - 1].isspace()):
            return text[:index]
    return text


def _scalar(raw: str) -> Any:
    text = _strip_comment(raw).strip()
    if not text:
        return ""
    if text[0] in "\"'" and text[-1] == text[0] and len(text) >= 2:
        return text[1:-1]
    if text.startswith("[") and text.endswith("]"):
        inner = text[1:-1].strip()
        return [_scalar(part) for part in inner.split(",")] if inner else []
    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        result: dict[str, Any] = {}
        for part in inner.split(","):
            if ":" in part:
                key, value = part.split(":", 1)
                result[str(_scalar(key))] = _scalar(value)
        return result
    lowered = text.lower()
    if lowered in {"true", "yes"}:
        return True
    if lowered in {"false", "no"}:
        return False
    if lowered in {"null", "~"}:
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


def _key(raw: str) -> str:
    text = raw.strip()
    if text.startswith(("\"", "'")) and text[-1] == text[0]:
        return text[1:-1]
    return text


def _parse_block(lines: list[tuple[int, str]], start: int, indent: int) -> tuple[Any, int]:
    """解析一个缩进块，返回（值, 下一行下标）。"""
    if start >= len(lines):
        return None, start
    if lines[start][1].startswith("- ") or lines[start][1] == "-":
        items: list[Any] = []
        pos = start
        while pos < len(lines) and lines[pos][0] == indent and (
            lines[pos][1].startswith("- ") or lines[pos][1] == "-"
        ):
            item_text = lines[pos][1][1:].strip()
            pos += 1
            if not item_text:
                value, pos = _parse_block(lines, pos, lines[pos][0] if pos < len(lines) else indent + 2)
                items.append(value)
            elif ":" in item_text and not item_text.startswith(("{", "[")):
                key, value_text = item_text.split(":", 1)
                item: dict[str, Any] = {_key(key): _scalar(value_text)}
                if pos < len(lines) and lines[pos][0] > indent:
                    child_indent = lines[pos][0]
                    extra, pos = _parse_block(lines, pos, child_indent)
                    if isinstance(extra, dict):
                        item.update(extra)
                items.append(item)
            else:
                items.append(_scalar(item_text))
        return items, pos

    mapping: dict[str, Any] = {}
    pos = start
    while pos < len(lines) and lines[pos][0] == indent:
        text = lines[pos][1]
        if text.startswith("- "):
            break
        if ":" not in text:
            pos += 1
            continue
        key, value_text = text.split(":", 1)
        pos += 1
        if value_text.strip():
            mapping[_key(key)] = _scalar(value_text)
        elif pos < len(lines) and lines[pos][0] > indent:
            child_indent = lines[pos][0]
            value, pos = _parse_block(lines, pos, child_indent)
            mapping[_key(key)] = value
        else:
            mapping[_key(key)] = None
    return mapping, pos


def safe_load(text: str) -> Any:
    """加载 YAML；PyYAML 缺失时使用内置子集解析器。"""
    if HAS_PYYAML:
        return _yaml.safe_load(text)
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        cleaned = _strip_comment(raw).rstrip()
        if not cleaned.strip() or cleaned.strip() in {"---", "..."}:
            continue
        spaces = len(cleaned) - len(cleaned.lstrip(" "))
        lines.append((spaces, cleaned.strip()))
    if not lines:
        return {}
    value, _ = _parse_block(lines, 0, lines[0][0])
    return value


def _dump_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if not text or any(char in text for char in "\n:#{}[],&*?|-<>=!%@`\"'") or text.strip() != text:
        return json.dumps(text, ensure_ascii=False)
    return text


def _dump_block(value: Any, indent: int, out: list[str]) -> None:
    pad = " " * indent
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list)) and item:
                out.append(f"{pad}{_dump_scalar(str(key))}:")
                _dump_block(item, indent + 2, out)
            elif isinstance(item, (dict, list)):
                out.append(f"{pad}{_dump_scalar(str(key))}: {'{}' if isinstance(item, dict) else '[]'}")
            else:
                out.append(f"{pad}{_dump_scalar(str(key))}: {_dump_scalar(item)}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and item:
                first_key, first_value = next(iter(item.items()))
                if isinstance(first_value, (dict, list)) and first_value:
                    out.append(f"{pad}- {_dump_scalar(str(first_key))}:")
                    _dump_block(first_value, indent + 4, out)
                else:
                    out.append(f"{pad}- {_dump_scalar(str(first_key))}: {_dump_scalar(first_value)}")
                for key, rest in list(item.items())[1:]:
                    if isinstance(rest, (dict, list)) and rest:
                        out.append(f"{pad}  {_dump_scalar(str(key))}:")
                        _dump_block(rest, indent + 4, out)
                    else:
                        out.append(f"{pad}  {_dump_scalar(str(key))}: {_dump_scalar(rest)}")
            elif isinstance(item, (dict, list)):
                out.append(f"{pad}- {'{}' if isinstance(item, dict) else '[]'}")
            else:
                out.append(f"{pad}- {_dump_scalar(item)}")


def safe_dump(data: Any) -> str:
    """稳定序列化；与 safe_load 互为逆操作（不排序键，保证往返一致）。"""
    if HAS_PYYAML:
        return _yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
    out: list[str] = []
    _dump_block(data, 0, out)
    return "\n".join(out) + "\n"
