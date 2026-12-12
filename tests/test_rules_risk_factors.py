"""T19：危险因素三态、相关性判定，依据只取医嘱/手术记录。"""

from infection_review.rules.classification import relation, risk_factors


def test_risk_factors_tri_state_from_orders_and_or():
    orders = [{"order_no": "O1", "order_type": "置管"}]
    operation = {"operation_no": "OP1"}
    result = risk_factors(orders, operation, ["2型糖尿病"])
    assert result["置管"]["state"] == "有" and result["置管"]["evidence"] == "O1"
    assert result["手术"]["state"] == "有"
    assert result["糖尿病"]["state"] == "有"
    assert result["激素"]["state"] == "无"


def test_relation_falls_back_to_manual():
    assert relation()["relation"] == "待人工判定"
    assert relation(complication_hint="糖尿病并发症")["relation"] == "原发疾病并发症"
