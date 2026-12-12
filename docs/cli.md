# CLI 参考（运维与排障通道）

主路径入口：`python -m infection_review.cli <子命令>`。所有判定子命令共用 `pipeline/runner.py`，不另起并行实现。
凭据只从环境变量读取（详见 `.env.example`），缺失即报错并点名变量；离线子命令不需要凭据。

## 子命令速查

| 子命令 | 用途 | 关键参数 | 退出码 |
|---|---|---|---|
| `draft` | 单例：脱敏样例 → 判定说明草稿 JSON | `--sample`（默认 `samples/case_001`）、`--out`、`--stdout`、`--snapshot-dir` | 0 成功 / 2 样例缺失 |
| `gold` | 63 例金标准对拍 + 语料逐字溯源 | `--fixtures`、`--rule-pack`、`--out` | 0 全过 / 1 有失败 / 2 输入缺失 |
| `doctor` | 依赖、配置、夹具、规则包自检 | `--sample`、`--gold-dir`、`--rule-pack`、`--strict` | 默认 0（提示缺凭据）/ `--strict` 下缺凭据为 1 |
| `replay` | 从快照离线续跑，只重跑缺失阶段 | 位置参数 `snapshot`、`--updated-sample`、`--out` | 0 成功 / 2 快照损坏 |
| `export` | 附录 B xlsx + 人工提交预填稿 | `--sample`、`--out`、`--rule-version`、`--batch`、`--cases`、`--concurrency` | 0 成功 / 2 样例缺失 |
| `batch` | 200+ 例日频批跑，单例失败不中断 | `--cases`、`--concurrency`（默认 4）、`--out` | 0 无失败 / 1 有失败例 |
| `ui` | 启动桌面三栏工作台（托盘常驻） | `--sample` | 0 正常退出 / 2 缺 PySide6 |

## 关键配置项

| 配置项 | 默认值 | 说明 |
|---|---|---|
| `{lis,emr,his,or,hais}_base_url` | 无 | 院内系统 REST 基址；`BaseConnector` 启动即校验 |
| `{lis,emr,his,or,hais}_api_token` | 无 | Bearer token；缺失时错误文本点名变量 |
| `model_base_url` | 无 | OpenAI-compatible 端点（含 `/v1`） |
| `model_api_key` | 无 | 模型 Bearer token |
| `model` | 无 | 模型名 |
| `model_timeout` / `model_max_retries` | `10` / `2` | 超时秒数与重试次数 |
| `APP_DATA_DIR` | 空 | 可选：台账与快照目录覆盖 |

## 六个端点（真实协议）

| 方向 | 端点 | 关键头 / 体 |
|---|---|---|
| R1 读 | `GET {lis_base_url}/api/v1/clinical-results?category=MICRO&organism_positive=true&from=YYYY-MM-DD` | `Authorization: Bearer $LIS_API_TOKEN` |
| R2 读 | `GET {emr_base_url}/api/v1/encounters/{encounter_id}/documents` | `Authorization: Bearer $EMR_API_TOKEN` |
| R3 读 | `GET {his_base_url}/api/v1/encounters/{encounter_id}/orders` | `Authorization: Bearer $HIS_API_TOKEN` |
| R4 读 | `GET {or_base_url}/api/v1/operations/{operation_no}/record` | `Authorization: Bearer $OR_API_TOKEN` |
| W1 写 | `POST {hais_base_url}/api/v1/infection-case-reports` | `Idempotency-Key: sha256(encounter_id\|case_type\|specimen_date)`；附录 B 字段集 |
| W2 写 | `POST {emr_base_url}/api/v1/infection-case-reports` | `encounter_id` / `receipt_no` / `reported_at` / `report_ref` |

上级监测平台没有开放 API：只产出 xlsx 预填稿，**人工提交**，不得宣称自动上报。

## 错误与降级

| 场景 | 表现 | 处理方式 |
|---|---|---|
| 凭据缺失 | 启动报错点名变量，零出站请求 | 在 `.env` 填入并导出；不降级到本地替身 |
| 超时 / 5xx | 指数退避重试（默认 2 次） | 仍失败写 `TIMEOUT` / `SERVER_ERROR` 与待补项 |
| 401 / 404 | `UNAUTHORIZED` / `NOT_FOUND`，不重试 | 联系信息科核对 token 或路径 |
| 证据缺失 | 该例「缺料挂起」+ 快照 | 补齐证据后 `replay`，只重跑缺失阶段 |
| 模型不可达 / 结构非法 | 该例「待人工判定」+ 确定性兜底清单 | 不生成结论、不推进状态、不上报、不回写 |
| 规则与模型冲突 | 判定卡标红，规则为准 | 院感科复核模型待确认项 |
| W1 失败 | 状态「上报失败待重试」 | **绝不触发 W2**；同幂等键重试 |
| 快照损坏 / 组件集合变更 | 拒绝续跑、台账不变 | 重新取证跑单例，不用旧快照 |

完整错误码：`TIMEOUT` / `UNAUTHORIZED` / `NOT_FOUND` / `SERVER_ERROR` / `SCHEMA_INVALID` / `STATE_INVALID` / `MODEL_UNAVAILABLE` / `UPSTREAM_MISSING`。

## 重跑验证（不连生产系统）

```bash
python -m pytest -q                       # 全量测试
python -m infection_review.cli gold       # 金标准对拍
python -m infection_review.cli doctor     # 离线自检
python -m infection_review.cli batch --cases samples/generated/cases.json --concurrency 4
```
