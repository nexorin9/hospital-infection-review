"""样例目录读取：把四路证据源读成一份「原始证据包」。

说明：真实取数走 ``connectors/``（LIS / EMR / HIS / 手麻四个读客户端）。
本模块只服务于**脱敏样例与离线演示**，不是产品的默认取数路径，
也不承担任何真实凭据或真实住院号。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

#: 样例目录中各证据源的文件名（缺失的源按「无输出」处理，不报错、不填默认值）
SAMPLE_FILES: dict[str, str] = {
    "manifest": "manifest.json",
    "lis": "lis_result.json",
    "emr": "emr_documents.json",
    "his": "his_orders.json",
    "or": "or_record.json",
}


class SampleNotFoundError(FileNotFoundError):
    """样例目录或样例清单缺失。"""


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_sample(sample_dir: str | Path) -> dict[str, Any]:
    """读取一份脱敏样例，返回按来源分组的原始证据。

    返回结构::

        {
            "manifest": {...},          # 病例级元信息（科室、入出院、住院流水号占位符）
            "lis": {"results": [...]},  # 检验科微生物结果
            "emr": {"documents": [...]},# 电子病历文档（病程/手术记录）
            "his": {"orders": [...]},   # 住院医嘱
            "or": {"record": {...}},    # 手麻手术记录（缺失时为 {}）
        }
    """
    root = Path(sample_dir)
    if not root.is_dir():
        raise SampleNotFoundError(f"样例目录不存在：{root}")

    manifest_path = root / SAMPLE_FILES["manifest"]
    if not manifest_path.is_file():
        raise SampleNotFoundError(f"样例缺少清单文件：{manifest_path}")

    bundle: dict[str, Any] = {"manifest": _read_json(manifest_path)}

    for source, filename in SAMPLE_FILES.items():
        if source == "manifest":
            continue
        path = root / filename
        payload = _read_json(path) if path.is_file() else {}
        if source == "or":
            bundle[source] = {"record": payload.get("record") or {}}
        else:
            key = "results" if source == "lis" else ("documents" if source == "emr" else "orders")
            bundle[source] = {key: payload.get(key) or []}

    return bundle
