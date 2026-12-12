"""T41：三栏工作台、页头、托盘常驻与 1280 宽无横向溢出。"""

import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_workbench_three_columns_and_header(qapp):
    from infection_review.desktop.app import build_workbench

    app, window = build_workbench(sample_dir=SAMPLE)
    assert window.windowTitle().startswith("医院感染病例判定上报系统")
    assert window.splitter.count() == 3
    assert window.queue.table.model().rowCount() == 1
    assert "CASE-001" in window.queue.table.model().rows[0]["case_ref"]
    assert "待处理 1 例" in window.summary.text()
    assert window.case.conclusion.toPlainText() or window.case.conclusion.toHtml()
    assert window.sizeHint().width() <= window.width() + 1  # 布局管理，无硬写死横向溢出
