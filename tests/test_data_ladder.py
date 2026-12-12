"""T7：官方 golden 摘录、220 例脱敏样例、Synthea-schema 语料规模与可重跑。"""

import json
from pathlib import Path

from infection_review.gold import find_domain_root

ROOT = Path(__file__).resolve().parents[1]


def _load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_data_ladder_counts_and_provenance():
    golden = _load("samples/rules_golden/official_golden.json")
    assert golden["counts"]["total"] >= 20
    assert golden["counts"]["official_corpus_verbatim"] >= 17
    domain = find_domain_root(ROOT)
    assert domain is not None
    for entry in golden["entries"]:
        if entry["source_kind"] == "official_corpus_verbatim":
            source = domain / entry["source_file"].removeprefix("domain/")
            assert source.is_file(), entry["source_file"]
            raw = source.read_bytes()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("gb18030")
            assert "".join(entry["excerpt"].split()) in "".join(text.split())

    cases = _load("samples/generated/cases.json")
    assert cases["count"] >= 200
    assert all(case["manifest"]["name"] == "<PATIENT_REF>" for case in cases["cases"])
    corpus = _load("samples/synthea/encounters.json")
    assert len(corpus) >= 500
    assert _load("samples/synthea/provenance.json")["source_kind"] == "synthetic_schema_compatible"
    boundary = _load("samples/boundary_cases.json")
    assert len(boundary["cases"]) >= 10
