"""T5 / T6 / T39：PHI 脱敏钩子，日志与台账不得出现明文。"""

import json

from infection_review.evidence.phi import assert_no_phi, hash_phi, redact_payload, redact_text


def test_text_redaction():
    text = "患者姓名：张三丰，住院号：12345678，病例 sha256:abc"
    redacted = redact_text(text)
    assert "张三丰" not in redacted
    assert "12345678" not in redacted
    assert_no_phi(redacted, secrets=("张三丰", "12345678"))


def test_payload_redaction_and_stable_hash():
    payload = {"name": "李四", "inpatient_no": "87654321", "case_ref": "CASE-001", "nested": [{"姓名": "王五"}]}
    result = redact_payload(payload)
    assert result["name"] == "李*"
    assert result["inpatient_no"] == "8******1"
    assert result["case_ref"].startswith("sha256:")
    assert result["case_ref"] == hash_phi("CASE-001")
    assert result["nested"][0]["姓名"] == "王*"
    assert "李四" not in json.dumps(result, ensure_ascii=False)
