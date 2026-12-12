"""T20：式 B.1/B.2 复算与分母缺失不可计算。"""

from infection_review.rules.stats import compute_rate


def test_rate_recomputation():
    b1 = compute_rate(numerator=3, denominator=100)
    b2 = compute_rate(numerator=5, denominator=200, formula="R-FORMULA-B2")
    assert b1["computable"] and b1["rate"] == 3.0
    assert b2["rate"] == 2.5 and b2["formula"] == "R-FORMULA-B2"
    assert b1["basis"]


def test_missing_or_zero_denominator_not_zero():
    for denominator in (None, "", 0):
        result = compute_rate(numerator=1, denominator=denominator)
        assert not result["computable"] and result["rate"] is None
        assert "不可计算" in result["reason"]
