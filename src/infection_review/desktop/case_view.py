"""中栏：判定卡详情——结论、依据与引用、待补项、冲突标红、缺失字段定位。"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTabWidget, QTextBrowser, QVBoxLayout, QWidget

from infection_review.desktop.tokens import SEMANTIC_STATUS, tokens
from infection_review.desktop.widgets import PrimaryButton, StatusBadge


class CaseDetailView(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("DetailPanel")
        layout = QVBoxLayout(self)
        self.title = QLabel("判定卡详情")
        self.title.setObjectName("SectionTitle")
        self.badge = StatusBadge("候选")
        self.tabs = QTabWidget()
        self.conclusion = QTextBrowser()
        self.pending = QTextBrowser()
        self.references = QTextBrowser()
        self.tabs.addTab(self.conclusion, "结论与依据")
        self.tabs.addTab(self.pending, "待补项")
        self.tabs.addTab(self.references, "证据引用")
        self.confirm = PrimaryButton("确认上报（二次确认）")
        self.confirm.setEnabled(False)
        self.confirm.clicked.connect(self._on_confirm)
        layout.addWidget(self.title)
        layout.addWidget(self.badge)
        layout.addWidget(self.tabs, stretch=1)
        layout.addWidget(self.confirm)
        self._result: dict = {}

    def set_case(self, result: dict) -> None:
        """把 runner 产物渲染成可核对的判定卡详情。"""
        self._result = result
        draft = result.get("conclusion_draft") or {}
        rules = result.get("rule_results") or {}
        card = result.get("judge_card") or {}
        status = str(draft.get("status") or "候选")
        self.badge.set_state(status if status in {"候选", "取证中", "缺料挂起", "待人工复核", "已上报", "已回写", "上报失败待重试", "待人工判定"} else "待人工复核")
        lines = [
            f"<h3>{status}</h3>",
            f"<p><b>规则结论：</b>{rules.get('verdict', '待人工复核')}</p>",
            f"<p><b>48 h 窗：</b>{rules.get('window_48h', {}).get('verdict', '未判定')}</p>",
            f"<p><b>感染部位：</b>{rules.get('site', {}).get('infection_site', '待人工确认')}</p>",
            f"<p><b>首现日期：</b>{rules.get('onset_date', '')}（回指 {rules.get('onset_locator', '')}）</p>",
        ]
        danger_color = tokens()[SEMANTIC_STATUS["待人工判定"]]
        for conflict in (result.get("arbitration") or {}).get("conflicts", []):
            lines.append(
                f'<p style="color:{danger_color};"><b>标红冲突：</b>{conflict["field"]} '
                f'模型={conflict["model"]} → {conflict["resolution"]}</p>'
            )
        self.conclusion.setHtml("".join(lines))
        pending = result.get("pending_items") or []
        if (result.get("arbitration") or {}).get("model_pending_items"):
            pending = pending + [{"item": item, "source_system": "模型", "owner": "院感科"} for item in result["arbitration"]["model_pending_items"]]
        self.pending.setHtml(
            "<h3>待补项</h3>"
            + ("".join(f"<p>• {item['item']} —— {item.get('source_system','')} —— 找{item.get('owner','')}补</p>" for item in pending) if pending else "<p>无待补项</p>")
            + "<h3>缺失字段定位</h3>"
            + "".join(f"<p>{row['evidence_key']} → {row['hint']}</p>" for row in rules.get("mapping", {}).get("missing", []))
        )
        self.references.setHtml(
            "<h3>证据引用</h3>"
            + "".join(
                f"<p>{ref['ref_id']} · {ref['source']} · {ref['record_id']} · {ref.get('field','')}：{ref['excerpt']}</p>"
                for ref in result.get("evidence_refs") or []
            )
        )
        self.confirm.setEnabled(bool(card.get("conclusions")) and not pending)

    def _on_confirm(self) -> None:
        from infection_review.desktop.widgets import confirm_destructive

        if confirm_destructive("确认上报", "该病例将向 HAIS 发送上报报文并回写 EMR。"):
            self.confirm.setText("已二次确认，待院感科发送")
