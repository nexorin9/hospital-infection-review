# 运行手册（RUNBOOK）

> 医院感染病例判定上报系统 · 唯一入口说明：命令、参数、输入、产物、字段核对与真实回显。
> 完整参数表见 `docs/cli.md`，输出样例见 `docs/examples.md`。

## 1. 一句话说明

把一份检验科微生物阳性结果，经证据包 → 闸门 → 规则 → 判定卡，落一份可核对的草稿；
经院感科确认后才上报 HAIS 并把回执号写回 EMR。**默认路径不连生产系统**：离线样例驱动。

## 2. 环境准备

| 项 | 要求 | 检查命令 |
|---|---|---|
| Python | ≥ 3.11 | `python -V` |
| 依赖 | PySide6 / httpx / PyYAML / openpyxl / pytest | `python -m infection_review.cli doctor` |
| 工作目录 | 项目根 `hospital-infection-review/` | `pwd` |
| 凭据 | 仅从环境变量读，模板 `.env.example` | `doctor --strict` 缺项非 0 |

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pip install -e .
cp .env.example .env     # 只在跑真实院内接口时填
```

## 3. 命令与产物

| 命令 | 默认输入 | 产物 |
|---|---|---|
| `python -m infection_review.cli draft` | `samples/case_001` | `reports/draft/<case_ref>.json` |
| `python -m infection_review.cli gold` | `fixtures/gold` + `rules/corpus_rule_pack.json` | 终端回显；`--out` 指定报告 |
| `python -m infection_review.cli doctor [--strict]` | 本地依赖/配置/夹具 | 终端回显 |
| `python -m infection_review.cli replay <snapshot> [--updated-sample …]` | `out/snapshots/*.json` | `reports/replay/<case_ref>.json` |
| `python -m infection_review.cli export [--batch …]` | `samples/case_001` 或 `samples/generated/cases.json` | `out/registry_appendix_b.xlsx`、`out/prefill_draft.json` |
| `python -m infection_review.cli batch [--concurrency 4]` | 220 例脱敏样例 | `reports/batch_run_report.json` |
| `python -m infection_review.cli ui` | `samples/case_001` | 桌面三栏工作台（托盘常驻） |

## 4. 竖切实跑（可复制重跑）

以下回显来自本机真实执行，**未改写**；命令均在项目根目录运行。

```bash
python -m infection_review.cli draft --sample samples/case_001 --out out/draft/CASE-001.json
```

```text
[draft] 已生成判定说明草稿：out\draft\CASE-001.json
[draft] 病例号：CASE-001　状态：待人工复核
[draft] 证据引用：4 条　待补项：2 项
         1. 药敏结果（检验系统 LIS —— 找检验科微生物室补）
         2. 感染灶部位确认（电子病历 EMR + 检验系统 LIS —— 找临床科室经治医师补）
[draft] 规则层：48h=计入医院感染　部位=手术切口　14d=单例不合并
[draft] 说明：草稿不推进业务状态、不上报、不回写，须由院感科人工复核。
```

产物：`out/draft/CASE-001.json`。核对四段：`case_ref` / `conclusion_draft` / `evidence_refs` / `pending_items`；
`pending_items` 非空证明缺项没有被默认值掩盖。

```bash
python -m infection_review.cli gold
```

```text
[gold] 夹具目录：fixtures/gold　用例 63 例（负样本 54，正样本 9）
       icd_structure: 5 例（负样本 4，对拍失败 0）
       mdc_category: 26 例（负样本 24，对拍失败 0）
       medication_evidence: 3 例（负样本 3，对拍失败 0）
       report_field: 11 例（负样本 8，对拍失败 0）
[gold] 语料溯源：全部摘录在语料文件中逐字命中
[gold] 结论：全部通过（对拍失败 0 例，溯源问题 0 条）
```

```bash
python -m infection_review.cli doctor
```

```text
[doctor] ④ 固定错误码：TIMEOUT, UNAUTHORIZED, NOT_FOUND, SERVER_ERROR, SCHEMA_INVALID, STATE_INVALID, MODEL_UNAVAILABLE, UPSTREAM_MISSING
[doctor] 结论：离线链路可用
```

```bash
python -m infection_review.cli export --sample samples/case_001 --out out/registry_appendix_b.xlsx
python -m infection_review.cli batch --cases samples/generated/cases.json --concurrency 4
```

```text
[export] xlsx：out\registry_appendix_b.xlsx（20 列，缺项 4 项）
[export] 人工提交预填稿：out\prefill_draft.json
[batch] 220 例，耗时 4.747 s，成功率 1.0
[batch] 成功 220 / 挂起 0 / 失败 0
```

## 5. 产物字段核对

| 文件 | 核对点 |
|---|---|
| `out/draft/<case_ref>.json` | 四必备字段；`evidence_refs[*].ref_id` 非空；`pending_items[*].owner` 非空 |
| `out/registry_appendix_b.xlsx` | 20 列与 WS/T 312—2009 附录 B 字段集一致；缺项标红；水印含规则包版本 |
| `out/prefill_draft.json` | `submission_channel` 写明「人工提交（上级平台无开放 API）」 |
| `reports/batch_run_report.json` | `counts.success + counts.suspended + counts.failed == total_cases` |
| `out/snapshots/<case>_<stage>_<timestamp>.json` | 三段文件名；`ordered_component_names` 与当前流水线图一致 |

## 6. 重跑验证

```bash
python -m pytest -q
python scripts/verify_project.py
PYTHONPATH=src python scripts/verify_closed_loop.py
```

闭环脚本输出（真实回显）：

```
[闭环] CASE-001: LIS 阳性结果 → 证据包 → 判定草稿 → 人工确认 → HAIS 上报(W1) → receipt_no → EMR 回写(W2) → 台账反查判定链
[闭环] 状态=已回写 回执号=R-LOOP-001 审计=3 条
[闭环] 报告：reports\closed_loop_report.json
```

截图由 `scripts/capture_terminal_png_qt.py`（实跑命令逐字渲染）和
`scripts/capture_desktop_png.py`（真实 Qt 控件渲染）采集，落 `docs/screenshots/`。
