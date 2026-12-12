"""T16：规则包加载、YAML 往返与版本 diff。"""

from pathlib import Path

from infection_review.errors import SchemaError
from infection_review.rules.pack import DEFAULT_312, DEFAULT_857, diff_packs, dump_pack, load_pack
from infection_review.yaml_compat import safe_load

ROOT = Path(__file__).resolve().parents[1]


def test_load_and_roundtrip(tmp_path):
    for name in (DEFAULT_857, DEFAULT_312, "rules/field_mapping.yaml"):
        pack = load_pack(ROOT / name)
        assert pack.version and pack.effective_from
        assert safe_load(dump_pack(pack)) == pack.data


def test_diff_lists_statement_params_and_effective_period(tmp_path):
    old = load_pack(ROOT / DEFAULT_857)
    data = __import__("copy").deepcopy(old.data)
    data["entries"][0]["statement"] += "（修订）"
    data["entries"][0]["params"]["hours"] = 72
    data["entries"].append({"id": "R-NEW", "statement": "新规则"})
    data["effective_from"] = "2026-01-01"
    target = tmp_path / "new.yaml"
    from infection_review.yaml_compat import safe_dump

    target.write_text(safe_dump(data), encoding="utf-8")
    new = load_pack(target)
    changes = diff_packs(old, new)
    assert "R-NEW" in changes["added"]
    assert "R-48H" in changes["statement_changed"]
    assert "R-48H" in changes["params_changed"]
    assert changes["effective_period_changed"]


def test_invalid_pack_rejected(tmp_path):
    target = tmp_path / "bad.yaml"
    target.write_text("version: 1\npack_id: x\neffective_from: 2026-01-01\nentries: []\n", encoding="utf-8")
    try:
        load_pack(target)
    except SchemaError:
        return
    raise AssertionError("空 entries 的规则包应被拒绝")
