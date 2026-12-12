"""T14：六端点扫描——真实协议实现 + 替身只在测试层。"""

from pathlib import Path

from infection_review.connectors.base import BaseConnector
from infection_review.connectors.emr import EmrDocumentsAdapter
from infection_review.connectors.hais import EmrReceiptWriter, HaisReportWriter
from infection_review.connectors.his import HisOrdersAdapter
from infection_review.connectors.lis import LisResultsAdapter
from infection_review.connectors.or_client import OrRecordAdapter

ROOT = Path(__file__).resolve().parents[1]


def test_all_six_clients_use_real_http_base():
    clients = [
        LisResultsAdapter,
        EmrDocumentsAdapter,
        HisOrdersAdapter,
        OrRecordAdapter,
        HaisReportWriter,
        EmrReceiptWriter,
    ]
    assert all(issubclass(client, BaseConnector) for client in clients)
    source = (ROOT / "src" / "infection_review" / "connectors" / "base.py").read_text(encoding="utf-8")
    assert "httpx.Client(" in source
    assert "httpx.MockTransport(" not in source  # 产品代码不含本地替身
