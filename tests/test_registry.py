"""T30：监测登记表字段集即 W1 报文主体。"""

from infection_review.cards.registry import build_registry
from infection_review.connectors.hais import APPENDIX_B_FIELDS


def test_registry_is_report_payload():
    evidence = {
        "manifest": {"admission_at": "2026-01-01 09:00", "dept": "普外科"},
        "lis": {"results": [{"organism": "金葡菌", "specimen_site": "切口分泌物", "specimen_date": "2026-01-03"}]},
        "or": {"record": {"incision_type": "Ⅱ类切口"}},
    }
    registry = build_registry(evidence, {"onset_date": "2026-01-04"})
    assert tuple(registry["fields"]) == APPENDIX_B_FIELDS
    assert list(registry["payload"]) == list(APPENDIX_B_FIELDS)
    assert registry["payload"]["病原体"] == "金葡菌"
    assert "住院号" in registry["missing"]
