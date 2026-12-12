# 医院感染病例判定上报系统

> 面向医院感染管理科专职人员的院内单机工具：把一份检验科微生物阳性结果，变成一份**可上报、可回写、可追溯**的判定产物。模型产出永远是草稿；未经院感科确认，不推进状态、不上报、不回写。

## 适用场景 / 目标岗位

| 岗位 | 什么时候用 | 得到什么 |
|---|---|---|
| 医院感染管理科专职人员（主用户） | 每天处理检验科阳性结果，复核判定并上报 | 三栏工作台 + 判定卡：结论草稿、判定依据/排除依据、逐条证据引用、待补项点名、回执号 |
| 临床科室感控/经治医师 | 收到待补项通知后 24 h 内补证据 | 缺哪项、来自哪个系统、找谁补；补齐后从快照续跑 |
| 检验科 | 报出微生物阳性培养 | 自动轮询入队，不需手工抄四套系统 |
| 医院感染管理委员会 | 月末看监测资料与反馈 | 附录 B 表式 xlsx 与人工提交预填稿 |
| 信息科 | 接口运维与故障排查 | `doctor` 自检、固定错误码、结构化日志与审计反查 |

## 能力要点

- **一份证据包**：LIS / EMR / HIS / 手麻四路证据收敛成固定 schema 的容器；缺项写显式「无输出」标记，绝不填默认值。
- **权威绑定**：住院流水号作主键，姓名不作 join key；同号多次住院判为歧义并落「待人工确认」。
- **时间窗规则**：48 h 入院判定窗、14 d 重复感染窗、附录 A 部位分类、附录 B 字段与式 B.1/B.2 复算，换标准只改规则包。
- **golden 可核对**：63 例人工标注夹具（负样本 54）+ 23 条条文基准逐条对拍；每条规则带原文出处与 sha256。
- **模型只是草稿**：OpenAI-compatible 网关，结构化输出 + prompt_hash + 审计；不可达时置「待人工判定」并给确定性兜底清单。
- **确认才上报**：院感科点「确认上报」→ W1 HAIS 带幂等键 → 回执号 → W2 回写 EMR → 台账反查完整判定链。
- **桌面 + CLI 双入口**：桌面常驻三栏工作台是日常入口；CLI 是运维与排障通道。

## 快速开始

### 依赖

Python ≥ 3.11；依赖见 `requirements.txt`（PySide6 / httpx / PyYAML / openpyxl / pytest）。
院内 Windows 单机运行，不开任何入站端口；只出站访问院内既有 REST 接口。

### 安装

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python -m pip install -e .
```

### 配置

```bash
cp .env.example .env      # 只填院内实际端点与 token，不入库
# 凭据只在运行时从环境变量读取；缺变量时启动即报错并点名变量名
```

离线演示（`draft` / `gold` / `batch`）不需要任何凭据，直接用脱敏样例。

### 构建与验证

```bash
python -m infection_review.cli ui                 # 启动桌面工作台
python -m infection_review.cli doctor             # 离线自检
python -m infection_review.cli draft --sample samples/case_001
python -m infection_review.cli gold
python -m pytest -q                                # 142 项全量测试
python scripts/verify_project.py                   # 安装→配置→运行→验证一条命令复跑
PYTHONPATH=src python scripts/verify_closed_loop.py # 端到端闭环：草稿→人工确认→W1→回执→W2→判定链
```

### 主命令速查

| 想做的事 | 面板操作 | 等价 CLI |
|---|---|---|
| 复核一例阳性结果 | 托盘打开 → 左栏选例 → 中栏看判定卡 → 右栏看时间轴 | `cli draft --sample samples/case_001` |
| 补齐证据后续跑 | 中栏看待补项 → 补齐 → 点「刷新」 | `cli replay <snapshot>` |
| 导出月报 | 页头「导出」→ 打开 xlsx | `cli export --sample samples/case_001` |
| 日频批量 | 托盘菜单「刷新」 | `cli batch --cases samples/generated/cases.json` |

完整参数与端点表见 `docs/cli.md`，输出样例见 `docs/examples.md`。

## 命令 / API / 配置说明

### 关键配置项

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `{lis,emr,his,or,hais}_base_url` | 无 | 五个院内系统 REST 基址 |
| `{lis,emr,his,or,hais}_api_token` | 无 | Bearer token，缺失即阻断，不降级到本地替身 |
| `model_base_url` / `model_api_key` / `model` | 无 | OpenAI-compatible 模型端点 |
| `model_timeout` / `model_max_retries` | 10 / 2 | 超时秒数与退避重试次数 |
| `APP_DATA_DIR` | 空 | 台账与快照目录覆盖（可选） |

### CLI 子命令

| 子命令 | 作用 | 退出码 |
|---|---|---|
| `draft` | 单例：样例 → 判定说明草稿 JSON | 0 / 2 |
| `gold` | 63 例金标准对拍 + 语料逐字溯源 | 0 / 1 / 2 |
| `doctor` | 依赖、配置、夹具、规则包自检；`--strict` 缺凭据非 0 | 0 / 1 |
| `replay` | 从快照续跑，只重跑缺失阶段 | 0 / 2 |
| `export` | 附录 B xlsx + 人工提交预填稿 | 0 / 2 |
| `batch` | 200+ 例批量判定（默认并发 4） | 0 / 1 |
| `ui` | 启动桌面三栏工作台（托盘常驻） | 0 / 2 |

### 错误与降级

| 场景 | 表现 | 处理方式 |
|---|---|---|
| 凭据缺失 | 点名变量、零出站 | 在 `.env` 填入并导出 |
| 超时 / 5xx | 指数退避重试 | 仍失败记 `TIMEOUT` / `SERVER_ERROR` 与待补项 |
| 证据缺失 | 缺料挂起 + 快照 | 补齐后 `replay` |
| 模型不可达 / 结构非法 | 待人工判定 + 兜底清单 | 不生成结论、不推进状态、不上报、不回写 |
| 规则与模型冲突 | 判定卡标红，规则为准 | 保留模型待确认项，院感科复核 |
| W1 失败 | 上报失败待重试 | **绝不触发 W2**，同幂等键重试 |
| 快照损坏 | 拒绝续跑、台账不变 | 重新取证 |

固定错误码：`TIMEOUT` / `UNAUTHORIZED` / `NOT_FOUND` / `SERVER_ERROR` / `SCHEMA_INVALID` / `STATE_INVALID` / `MODEL_UNAVAILABLE` / `UPSTREAM_MISSING`。

### 对接现有系统

| 方向 | 端点 | 凭据位 |
|---|---|---|
| R1 读 LIS | `GET {lis_base_url}/api/v1/clinical-results?category=MICRO&organism_positive=true&from=` | `LIS_API_TOKEN` |
| R2 读 EMR | `GET {emr_base_url}/api/v1/encounters/{encounter_id}/documents` | `EMR_API_TOKEN` |
| R3 读 HIS | `GET {his_base_url}/api/v1/encounters/{encounter_id}/orders` | `HIS_API_TOKEN` |
| R4 读手麻 | `GET {or_base_url}/api/v1/operations/{operation_no}/record` | `OR_API_TOKEN` |
| W1 写 HAIS | `POST {hais_base_url}/api/v1/infection-case-reports`（附录 B 字段 + 幂等键） | `HAIS_API_TOKEN` |
| W2 写 EMR | `POST {emr_base_url}/api/v1/infection-case-reports`（回执号） | `EMR_API_TOKEN` |

上级监测平台无开放 API：仅导出 xlsx 预填稿，由院感科在平台客户端**人工提交**，不宣称自动上报。

## 典型场景

### 院感科日判定

周一早上市级 LIS 报出阳性 → 面板「刷新」看到待办队列 → 选中一例，中栏核对结论与引用，右栏看入院/手术/送检/首现/用药时点 → 确认补项已齐 → 点「确认上报」→ 回显回执号 → 台账可反查。
等价命令：`python -m infection_review.cli draft --sample samples/case_001`

### 临床补料续跑

中栏待补项写明「感染灶部位确认（EMR + LIS，找经治医师）」→ 临床补病程叙述 → 院感科再次刷新，从快照只重跑缺失阶段，结论与一次跑完一致。
等价命令：`python -m infection_review.cli replay out/snapshots/CASE-001_suspend_20260101T090000.json --updated-sample samples/case_001`

### 委员会月报导出

月末按科室/状态筛选台账 → 页头「导出」生成附录 B 表式 xlsx（20 列、缺项标红）与人工提交预填稿 → 交委员会分析并向临床反馈。
等价命令：`python -m infection_review.cli export --sample samples/case_001 --out out/registry_appendix_b.xlsx`

## 输出样例

### 脱敏判定说明卡片段

```json
{
  "case_ref": "CASE-001",
  "conclusion_draft": {"status": "待人工复核", "rule_verdict": "待人工复核（感染灶部位待确认）"},
  "evidence_refs": [{"ref_id": "EV-01", "source": "LIS", "record_id": "<SPECIMEN_REF>", "excerpt": "金黄色葡萄球菌；标本部位 尿液…"}],
  "pending_items": [{"item": "药敏结果", "source_system": "检验系统 LIS", "owner": "检验科微生物室"}]
}
```

### 终端回显

```text
[draft] 病例号：CASE-001　状态：待人工复核
[draft] 证据引用：4 条　待补项：2 项
[draft] 规则层：48h=计入医院感染　部位=手术切口　14d=单例不合并
[draft] 说明：草稿不推进业务状态、不上报、不回写，须由院感科人工复核。
```

### 导出文件路径

`out/registry_appendix_b.xlsx`（附录 B 表式，20 列）、`out/prefill_draft.json`（人工提交预填稿）；更多字段样例见 `docs/examples.md`。

## 概念 / 实测对照

### 视觉目标

`docs/concepts/visual-target.md` 是结构化视觉目标卡（起始态 / 首个可用瞬间 / 成形态、色彩与字号层级、8 px 栅格）。
本环境不生成概念图，避免用设计稿冒充实测截图。

### 实测证据

下面四张由脚本**实际执行命令**后逐字渲染终端回显得到，不是描图：

![判定草稿（真实终端回显）](docs/screenshots/cli-draft-session.png)

![金标准对拍（真实终端回显）](docs/screenshots/cli-gold-session.png)

![环境自检（真实终端回显）](docs/screenshots/cli-doctor-session.png)

![xlsx 导出（真实终端回显）](docs/screenshots/cli-export-session.png)

下面四张由真实 PySide6 控件渲染（offscreen 截图，非设计稿）：

![1280 宽三栏工作台](docs/screenshots/desktop-workbench-1280.png)

![判定卡详情](docs/screenshots/desktop-case-detail.png)

![自绘事件时间轴](docs/screenshots/desktop-timeline.png)

![768 宽响应式](docs/screenshots/desktop-workbench-768.png)

> **诚实标注**：视觉目标卡描述成形态；实测截图是真实终端与真实控件渲染。时间轴中「上报/回写」在该样例中尚未发生，标记为空心点，不伪造时间。

## 架构与数据流

```text
LIS/EMR/HIS/手麻 → 证据源去重 → 证据包(schema+无输出标记) → 闸门
                                                         │
                                        缺料 → 挂起 + 快照 → replay
                                                         │
                                   调度 → 规则(48h/14d/分类/校验) → 判定卡
                                                         │
                                  院感科确认 → W1 HAIS → 回执 → W2 EMR → 台账
```

### 关键不变量

权威主键是住院流水号；缺项用显式标记；状态由院感科推进；规则优先并标红；失败不改数据；PHI 只留掩码或哈希。详见 `docs/architecture.md`。

## 判定依据（语料溯源）

每条规则的 `basis` 含来源文件 + 文号 + 锚点 + 逐字摘录；`cli gold` 会拿摘录回语料逐字比对并核 sha256，失败即退出码 1。

| 语料文件 | 文号 | 覆盖规则族 |
|---|---|---|
| `domain/groupers/CHS-DRG分组逻辑.md` | 医保办发〔2019〕36号 | MDC 类目、先期分组、治疗方式分流 |
| `domain/dictionaries/医保编码规则_ICD与药品.md` | 医保发〔2019〕55号 | ICD-10 医保版结构校验 |
| `domain/dictionaries/医保结算清单字段规范.md` | 医保办发〔2021〕34号 | 主诊断唯一性、分区互斥、必填项 |
| `domain/rules/医保违规负面清单.md` | 国务院令第735号 | 费用日期在住院期间 |
| `domain/corpus/records/mr_writing_spec_2010_病历书写基本规范.html` | 卫医政发〔2010〕11号 | 病历内容清单与 24 h 时限 |
| `domain/rules/处方审核规则体系.md` | 国卫办医发〔2018〕14号 | 用法用量、皮试、适应症转人工 |

- 金标准夹具：`fixtures/gold/` 63 例（负样本 54），每例两处标注出处；重跑 `python scripts/build_gold_fixtures.py`。
- 条文基准：`samples/rules_golden/official_golden.json` 23 条（17 条逐字摘录 + 6 条产品口径派生，后者明确标 `spec_derived`）；报告 `reports/rules_golden_report.json`。
- **缺口声明**：WS/T 857—2025 与 WS/T 312—2009 原文不在本地语料层，临床判定层的官方金标准例数仍为 0，待人工按标准原文标注；本产品不编造这些数字。

## 安全与合规边界

本系统只做文书与口径层面的整理，不构成诊断或治疗建议，不替代人工判定；不自动签名、代签或推进业务状态。
姓名与住院号在界面、日志、台账内只出现掩码或哈希，原文仅在在途内存与待发报文；院内凭据从环境变量读，不落盘、不进日志。
数据只在院内单机与既有系统之间流转，上级平台走人工提交。

## 验收与自检

| 验收项 | 命令 | 期望结果 |
|---|---|---|
| 全量测试 | `python -m pytest -q` | 140 passed |
| 金标准对拍 | `python -m infection_review.cli gold` | 失败 0 例、溯源问题 0 条 |
| 主干可跑 | `python -m infection_review.cli draft --sample samples/case_001` | 非空草稿 JSON，含四个必备字段 |
| 规则基准 | `pytest -q tests/test_rules_golden.py` | 一致率 100% |
| 批量回归 | `python -m infection_review.cli batch` | 220 例完成、失败 0 |
| 环境自检 | `python -m infection_review.cli doctor` | 离线链路可用 |
| 严格凭据门禁 | `python -m infection_review.cli doctor --strict` | 缺凭据逐条列出且非 0 |
| 关注区块 | `test -f qrcode.jpg && grep -q '## 关注我们' README.md && grep -q 'qrcode.jpg' README.md` | 三条均成立 |

## 项目结构

```text
hospital-infection-review/
├── README.md / requirements.txt / pyproject.toml / .env.example / qrcode.jpg
├── src/infection_review/
│   ├── cli.py                 # 入口：draft/gold/doctor/replay/export/batch/ui
│   ├── config.py / errors.py / logging_setup.py / yaml_compat.py
│   ├── evidence/              # 证据包、脱敏、引用链、绑定、证据源、快照
│   ├── connectors/            # 四读两写真实 HTTP 客户端 + 基类
│   ├── rules/                 # 语料规则、YAML 规则包、时间窗、分类、校验、统计、golden
│   ├── pipeline/              # 闸门、调度、挂起、runner、batch、draft
│   ├── model/                 # ModelGateway、schema、三段提示、调用与降级
│   ├── cards/                 # 映射、判定卡、报告卡、登记表、冲突仲裁、xlsx 导出
│   ├── ledger/                # SQLite 三表、状态机、审计、反查
│   └── desktop/               # token、QSS 主题、组件、队列、判定卡、时间轴、工作台
├── rules/                     # 语料规则包 + 版本化 YAML 判定口径
├── fixtures/gold/             # 63 例金标准夹具（负样本 54）
├── samples/                   # case_001、220 例脱敏样例、golden、边界样例、Synthea-schema 语料
├── scripts/                   # 夹具/数据生成与真实截图采集脚本
├── docs/                      # cli.md / examples.md / architecture.md / concepts / screenshots
├── tests/                     # 全量单元、契约、端到端测试
└── out/ reports/ data/        # 运行时产物（发布前清理）
```

## License

MIT

---

## 关注我们

欢迎扫码关注公众号，获取项目更新与交流加群：

![关注我们](qrcode.jpg)