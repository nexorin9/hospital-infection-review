# 输出样例与真实回显

以下片段全部来自脱敏样例 `samples/case_001/` 的实跑，标识符均为占位符。

## 判定说明草稿（脱敏片段）

```json
{
  "case_ref": "CASE-001",
  "conclusion_draft": {
    "status": "待人工复核",
    "tendency": "暂不给判定结论（证据未齐备）",
    "rule_verdict": "待人工复核（感染灶部位待确认）",
    "basis": ["病原体 金黄色葡萄球菌，标本部位 尿液，送检 2025-03-05（见 EV-01）"],
    "exclusions": ["标本部位与叙述部位不一致，不自动纠正，须人工确认"],
    "disclaimer": "本文件为判定说明草稿，须由医院感染管理科专职人员复核确认后方可上报；不构成诊断或治疗建议。"
  },
  "evidence_refs": [
    {"ref_id": "EV-01", "source": "LIS", "record_id": "<SPECIMEN_REF>", "field": "organism / specimen_site / specimen_date", "excerpt": "金黄色葡萄球菌；标本部位 尿液…"}
  ],
  "pending_items": [
    {"item": "药敏结果", "source_system": "检验系统 LIS", "owner": "检验科微生物室", "blocking": true},
    {"item": "感染灶部位确认", "source_system": "电子病历 EMR + 检验系统 LIS", "owner": "临床科室经治医师", "blocking": true}
  ]
}
```

## 终端回显（draft）

```text
$ python -m infection_review.cli draft --sample samples/case_001
[draft] 已生成判定说明草稿：reports/draft/CASE-001.json
[draft] 病例号：CASE-001　状态：待人工复核
[draft] 证据引用：4 条　待补项：2 项
         1. 药敏结果（检验系统 LIS —— 找检验科微生物室补）
         2. 感染灶部位确认（电子病历 EMR + 检验系统 LIS —— 找临床科室经治医师补）
[draft] 规则层：48h=计入医院感染　部位=手术切口　14d=单例不合并
[draft] 说明：草稿不推进业务状态、不上报、不回写，须由院感科人工复核。
```

## 终端回显（gold）

```text
[gold] 规则包：corpus_rule_pack v2026.11.1
[gold] 夹具目录：fixtures/gold　用例 63 例（负样本 54，正样本 9）
[gold] 语料溯源：全部摘录在语料文件中逐字命中
[gold] 结论：全部通过（对拍失败 0 例，溯源问题 0 条）
```

## 产物文件位置

| 产物 | 默认路径 | 核对方式 |
|---|---|---|
| 判定说明草稿 | `reports/draft/<case_ref>.json` | 四个必备字段 + 引用/待补项非空 |
| 金标准对拍报告 | `cli gold --out <path>` 指定 | `failed=0`、`provenance_problems=[]` |
| 规则 golden 报告 | `reports/rules_golden_report.json` | `consistency_rate=1.0` |
| 快照 | `out/snapshots/<case_ref>_<stage>_<timestamp>.json` | 文件名三段结构 + 组件集合一致 |
| 批跑报告 | `reports/batch_run_report.json` | 成功/挂起/失败三类计数与耗时 |
| 附录 B xlsx | `out/registry_appendix_b.xlsx` | 20 列与附录 B 字段集一致，缺项标红 |
| 人工提交预填稿 | `out/prefill_draft.json` | 标注「人工提交（上级平台无开放 API）」 |

## 真实截图

- `docs/screenshots/desktop-workbench-1280.png`：三栏工作台实渲染（offscreen Qt 真实控件绘制）。
- `docs/screenshots/desktop-case-detail.png`：判定卡详情（结论/依据/引用/待补项/冲突）。
- `docs/screenshots/desktop-timeline.png`：8 类事件自绘时间轴与 48 h / 14 d 窗。
- `docs/screenshots/cli-draft-session.png`、`cli-gold-session.png`、`cli-doctor-session.png`、`cli-export-session.png`：真实终端回显逐字渲染。
