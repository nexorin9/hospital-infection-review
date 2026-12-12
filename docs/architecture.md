# 架构、状态机与审计链

## 主路径

```text
LIS 阳性轮询 ─┐
EMR 文档      ├→ EvidenceSource(按名去重) → EvidencePackage(schema + 显式无输出)
HIS 医嘱      │                                  │
手麻手术记录 ─┘                                  ▼
                                     gates（必填齐备 + 收到触发）
                                          │                │
                                       不通过            通过
                                          ▼                ▼
                               suspend + 快照       scheduler 分层 → rules
                                          │                │
                                          └→ replay ←───────┤
                                                           ▼
                                            judge card / report card / registry
                                                           │
                                      院感科确认 → W1 HAIS → receipt → W2 EMR 回写
                                                           │
                                                    SQLite audit / receipt
```

判定入口只有 `pipeline/runner.py::run_pipeline`；`draft` / `replay` / `batch` / 桌面工作台都调它。

## 不变量

1. **显式无输出**：缺证据写 `NoOutput` 标记，不用 `None` 或猜测值；缺项直接驱动挂起。
2. **权威主键**：住院流水号；姓名不作 join key；歧义落「待人工确认」，不自动归并。
3. **状态由院感科推进**：模型只出草稿；W1 回执是已生效事实；W1 失败绝不触发 W2。
4. **规则优先**：规则与模型冲突时以规则为准并在判定卡标红，模型待确认项保留。
5. **失败不改数据**：非法状态迁移、损坏快照、缺凭据都在写库前拒绝。
6. **PHI 最小化**：界面/日志/台账只存掩码或哈希，姓名与住院号只在在途内存和待发报文。

## 业务状态机

`候选 → 取证中 → 缺料挂起 → 待人工复核 → 已上报 → 已回写`；失败态 `上报失败待重试`、`待人工判定`。
所有迁移由 `ledger/states.py` 白名单控制，非法迁移抛 `STATE_INVALID` 且事务不落库。

## 三表

| 表 | 职责 | 关键字段 |
|---|---|---|
| `case` | 病例当前状态 | `case_ref`（脱敏主键）、`state`、`dept`、`payload_hash` |
| `audit` | 取数/模型/上报钩子留痕 | `model`、`prompt_hash`、`schema_version`、`latency_ms`、`usage`、`payload_hash`、`receipt_no` |
| `report_receipt` | 上报回执与幂等 | `idempotency_key`（UNIQUE）、`payload_hash`、`receipt_no` |

按病例号反查：`ledger/queries.py::chain()` 返回时间序的审计 + 回执 + 当前状态。

## 规则包与 golden

- `rules/corpus_rule_pack.json`：17 条语料规则，每条带来源文件 + 文号 + 锚点 + 逐字摘录；`cli gold` 把摘录取回语料逐字比对并核 sha256。
- `rules/ws_t_857_2025.yaml` / `ws_t_312_2009_appendix_b.yaml` / `field_mapping.yaml`：版本化判定口径（含 48 h / 14 d 窗、附录 A 分类、附录 B 字段、式 B.1/B.2 与逐字段映射），换标准只改 YAML。
- `samples/rules_golden/official_golden.json`：23 条基准（17 条官方公文逐字摘录 + 6 条产品口径派生，后者明确标注 `spec_derived`，不冒充标准原文）。
- 报告：`reports/rules_golden_report.json`，一致率 100%。

## 桌面 UI 取用规范

视觉基线来自上层 `uis/UI_BASELINE.md`（令牌先行、一屏一个主角、七态齐备、Qt 专项）；
结构参考 `ant-design` 的中后台密度与三层令牌、`qdarkstyle` 的 QSS 变量化写法（MIT）；
`pyqt-fluent-widgets` 为 GPL-3.0，只参考视觉与结构，未复制代码。
令牌集中在 `desktop/tokens.py`，QSS 由 `desktop/theme.py` 注入；表格用 `QTableView + QAbstractTableModel`；
图标为内联 SVG；深浅双主题独立令牌；1280/768 两档响应式。
