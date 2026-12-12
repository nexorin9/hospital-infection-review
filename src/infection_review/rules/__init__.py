"""判定候选层与上报字段核对层的规则包。

本包只放**确定性**规则：每条规则都能追到 ``domain/`` 语料资产层的一条摘录
（见 ``rules/corpus_rule_pack.json`` 的 ``basis``）。模型语义判断不在此包内。
"""

from __future__ import annotations

from infection_review.rules.corpus_rules import (
    RulePack,
    evaluate_case,
    load_rule_pack,
)

__all__ = ["RulePack", "evaluate_case", "load_rule_pack"]
