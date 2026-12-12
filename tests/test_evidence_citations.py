"""T5：每条结论必须有可回指原文的证据引用。"""

import pytest

from infection_review.errors import SchemaError
from infection_review.evidence.citations import CitationChain, build_chain


REF = {
    "ref_id": "EV-01",
    "source": "LIS",
    "record_id": "<SPECIMEN_REF>",
    "field": "body_text",
    "excerpt": "术后第3天切口红肿渗液",
}


def test_chain_requires_ref_fields():
    chain = CitationChain()
    chain.add("C1", REF)
    assert chain.require("C1")[0]["excerpt"] == REF["excerpt"]
    with pytest.raises(SchemaError, match="ref_id"):
        chain.add("C2", {"source": "EMR"})
    assert chain.unresolved(["C1", "C2"]) == ["C2"]


def test_build_chain_maps_refs_to_conclusions():
    chain = build_chain([REF, {**REF, "ref_id": "EV-02"}], ["C1", "C2"])
    assert chain.has("C1") and chain.has("C2")
    with pytest.raises(SchemaError, match="重复"):
        chain.add("C1", REF)
