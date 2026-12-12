"""T17：48 h 判定窗边界（47h59 / 48h 整 / 49h）。"""

import json
from pathlib import Path

from infection_review.rules.window import evaluate_48h

BOUNDARY = Path(__file__).resolve().parents[1] / "samples" / "boundary_cases.json"


def test_boundaries():
    cases = {item["case_ref"]: item for item in json.loads(BOUNDARY.read_text(encoding="utf-8"))["cases"]}
    exact = evaluate_48h("2026-01-01T08:00:00", cases["WIN-48-EXACT"]["onset_at"])
    early = evaluate_48h("2026-01-01T08:00:00", cases["WIN-47H59"]["onset_at"])
    late = evaluate_48h("2026-01-01T08:00:00", cases["WIN-49H"]["onset_at"])
    assert exact["included"] is True and exact["delta_minutes"] == 0
    assert early["included"] is False and early["delta_minutes"] == -1
    assert late["included"] is True and late["delta_minutes"] == 60
    assert exact["basis"]["entry_id"] == "R-48H"
    assert exact["basis"]["statement"]
