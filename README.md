# 会员空间平台 · 匹配惩罚服务（近期已推荐但未采纳）

会员空间平台「供需、匹配与商机」模块的惩罚计算件：同一条需求下，候选近期已被推荐但未采纳要扣分；同一候选累计两次「稍后」后，在该需求下不再进入前 N 名；需求内容被编辑后，上述两类限制立即解除。

判定逻辑全部是不依赖 Web 框架的纯函数（不可变数据类入参 → 结果对象），FastAPI 层只做参数解析与装配；服务不写库、不改推荐记录，重复计算同一输入时输出逐字节一致。仓库内所有企业、需求与记录均为虚构测试数据，不含客户名称、个人信息或任何密钥。

分值计算全程使用 `decimal.Decimal`（统一量化到 0.1），时间窗判定使用整数微秒比较；浮点只出现在外部入边界（转字符串后进 `Decimal`）和 JSON 序列化出边界，因此批量累加与同分排序不会出现二进制误差（`tests/test_precision.py`）。

## 规则（判据）

1. **推荐窗口**：`window_days`（示例权重版本为 30）。命中条件是「窗口内已推荐 + 状态未处理」；未处理指 `open`（已推荐无响应）/ `deferred`（稍后）/ `expired`（已过期），即「既未采纳也未标记不合适」。
2. **扣分**：`penalty_points`（示例为 15），窗口内命中扣一次，`final_score = base_score - 15`。**恰好 30 天整算窗口外**，扣 0 分；30 天差 1 秒仍在窗口内（`docs/checks/boundary-table.csv` 逐行可核）。
3. **衰减**：阶跃衰减 —— 窗口内系数 `1.0`，窗口外 `0.0`。最终扣分 = 系数 × 权重版本里的分值，代码里没有写死的 15 或 30。
4. **窗口内只扣一次**：同一候选在同一窗口内有多条未处理推荐（例如 10 天前「稍后」+ 2 天前「已过期」），总扣分仍是 -15，不会按记录条数累加；扣分挂在最近一条记录上，其余记录记入 `matched_record_ids` 便于追溯。
5. **已采纳不计罚**：候选在最近一条未处理记录之后被采纳，则本轮不扣分（`adopted` 视为终态）。
6. **累计稍后**：同一候选在同一需求下累计 2 次 `deferred` 后，本轮不进入前 N 名；结果出现在 `excluded` 列表并携带 `exclusion.code=DEFERRED_LIMIT_REACHED`、累计次数与原因，不静默丢弃。累计只看需求内容编辑之后的记录，不受 30 天窗口截断。
7. **需求编辑解除**：以 `Requirement.content_updated_at` 为水位，编辑时间之前的推荐记录不再参与任何限制（扣分与稍后累计同时清零）；编辑之后的新记录重新计数。
8. **幂等**：打分只读输入、不写回状态；同一输入连续计算 3 次，`payload` 的 JSON 逐字节一致，扣分不会叠加（`tests/test_idempotency.py`）。
9. **硬过滤边界**：标记「不合适」的候选由既有硬过滤处理，不在本单范围；本服务把它们列进 `filtered`（`reason=REJECTED_HARD_FILTER`）且不参与打分。
10. **十进制精度**：`base_score`、`penalty_points`、`final_score` 在内部一律是量化到 0.1 的 `Decimal`，禁止 float 参与加减与比较；窗口判定用「整数微秒 < `window_days` × 86400 × 10^6」比较，30 天整与 29.999988 天的结论由整数边界决定，不依赖浮点舍入。

## 目录结构

```text
src/match_penalty/
  models.py      # 需求/候选/推荐记录/权重版本，均为 frozen 数据类
  weights.py     # 从权重版本表解析「生效」的那一版
  penalties.py   # 时间窗、阶跃衰减、单次扣分、稍后累计（纯函数）
  scoring.py     # 合成最终分、排序、前 N 名截取、match.penalties
  store.py       # SQLAlchemy 2 参考持久层（读取推荐记录与权重版本）
  api.py         # FastAPI：打分与惩罚规则查询
tests/           # 74 个用例，含 AC1/AC2/AC3、边界、幂等、权重版本、HTTP、持久层、十进制精度
scripts/
  scenario.py            # 证据脚本与反向对照共用的固定场景（固定时钟）
  generate_evidence.py   # 生成数值表与逐条 AC 机读证据
  negative_control.py    # 反向对照：把实现改坏，确认断言会失败
  run_all_checks.py      # 一键复跑并写原始日志与退出码
docs/checks/     # 机读证据：AC 结论表、数值表、原始日志、打分快照
```

## 环境与安装

- Python 3.11+（实测 3.11.9），依赖 `fastapi`、`pydantic` 2、`sqlalchemy` 2、`pytest`、`httpx`，版本约束见 `requirements.txt`；全部为公开 PyPI 包，不引入任何向境外发送数据的 SDK，也不需要任何外部账号或密钥。

```powershell
python -m pip install -r requirements.txt
```

## 复跑（命令与预期输出）

```powershell
python -m pytest -q                     # 期望：74 passed
python scripts/generate_evidence.py     # 期望：EVIDENCE rows=30 failures=0
python scripts/negative_control.py      # 期望：NEGATIVE CONTROL caught=4/4
python scripts/run_all_checks.py        # 依次执行上面三条，写日志与退出码，期望：ALL CHECKS PASSED
```

`run_all_checks.py` 会把原始输出写入 `docs/checks/pytest-full.log`、`docs/checks/evidence-run.log`、`docs/checks/negative-control.log`，把三个退出码写入 `docs/checks/check-exitcodes.log`（本次实测为 `pytest|0`、`generate_evidence|0`、`negative_control|0`）。任一检查失败，总入口退出码非 0。

## 逐条 AC 复现

### AC1：30 天内已推荐未处理的候选扣 15 分

- 入口/输入：`Python` 调 `assess_candidate(requirement, candidate_id, records, params, now)`；固定时钟 `2026-11-20T09:00:00Z`，候选 `cand-01` 有 1 条 12 天前 `deferred` 记录，权重版本 `wv-2026-11`（`penalty_points=15`、`window_days=30`）。
- 操作：直接调用纯函数；或 `POST /api/v1/match/score` 走同一逻辑。
- 预期：`points=-15.0`、`coefficient=1.0`、`reason=12 天前已推荐，未处理`；`cand-02`（基础分 90，1 天前 open）最终分 75。
- 证据：`docs/checks/penalty-table.csv` 第 1、2 行；`docs/checks/record-table.csv`；`docs/checks/boundary-table.csv`；`tests/test_penalty_ac1.py`（12 个用例）。
- 边界覆盖：刚推荐（0 天）扣 15；29 天扣 15；恰好 30 天扣 0；45 天扣 0；已采纳扣 0；窗口内两次推荐仍只扣 15。

### AC2：累计 2 次稍后后候选不再进入前 N 名

- 入口/输入：`cand-03`（基础分 84）有 46 天前与 5 天前两条 `deferred`；`top_n=3`。
- 操作：`evaluate_match(...)` 或 `POST /api/v1/match/score`。
- 预期：`deferral_count=2`、`excluded_from_top_n=true`；`top` 中不含 `cand-03`（前 3 名为 cand-04、cand-05、cand-02），`excluded` 中恰好 1 个且带原因「已累计 2 次「稍后」，本轮不进入前 3 名」；只累计 1 次时不排除。
- 证据：`docs/checks/ac-evidence.log` 的 AC2 行；`docs/checks/penalty-table.csv`（`excluded_from_top_n=True`）；`docs/checks/scenario-before-edit.json` 的 `excluded`；`tests/test_deferral_ac2.py`（7 个用例）。

### AC3：需求被编辑后限制解除

- 入口/输入：同一份推荐记录，把 `Requirement.content_updated_at` 改成 `2026-11-19T12:00:00Z`（晚于全部历史记录）。
- 操作：重新调用 `evaluate_match(...)` 或 `POST /api/v1/match/score`。
- 预期：`excluded` 为空、所有候选 `penalty_points=0`、按基础分排序（第一名为 cand-02，最终分 90）；编辑之后产生的记录重新计数（0.5 天前的记录仍扣 15）。
- 证据：`docs/checks/scenario-after-edit.json`；`docs/checks/ac-evidence.log` 的 AC3 行；`tests/test_edit_ac3.py`（4 个用例）。

## 数值表（推荐记录 → 惩罚系数 → 最终扣分）

- `docs/checks/penalty-table.csv`：每个候选一行 —— `base_score`、命中的 `applied_record_id`、`reason`、窗口内命中的全部记录 `matched_records`、`coefficient`、`deducted_points`、`final_score`、`deferral_count`、`excluded_from_top_n`。
- `docs/checks/record-table.csv`：8 条推荐记录逐条列出 —— 天数、是否可参与扣分（`eligible_for_penalty`）、是否计入稍后累计、系数与单条扣分。
- `docs/checks/boundary-table.csv`：时间窗边界 0 / 1 / 12 / 29 / 29.999988（30 天差 1 秒）/ 30 / 31 / 45 天对应的系数与扣分。
- `docs/checks/weight-version-table.csv`：4 个权重版本的生效区间、`covers_now` 与是否被选中；只有 `published` 且在区间内的版本可用，`effective_to` 为开区间。
- `docs/checks/precision-table.csv`：十进制精确性对照 —— 100 次扣 15.0 的累加、101 次 0.7 加 0.3 的 float 对照与 Decimal 结果、0.1 累加 1000 次的漂移计数。
- `docs/checks/ac-evidence.log`：30 行机读结论，每行 `AC编号|状态项|期望值|实测值|证据文件`，逐行对比期望与实测。

`penalty-table.csv` 的实测数字（`top_n=6` 时全量）：cand-01 86→71、cand-02 90→75、cand-03 84→69（被排除）、cand-04 80→80（已采纳）、cand-05 78→78（45 天前，窗口外）、cand-07 88→73（窗口内两次推荐只扣一次）。

## 反向对照（证明断言有约束力）

`python scripts/negative_control.py` 用四种故意写坏的方式跑同一组断言，全部必须变红：

| 故意写坏 | 对应断言 | 观察到的失败 |
| --- | --- | --- |
| 扣分函数恒返回 0（模拟未接入惩罚） | AC1 期望 -15.0 | 实际 -0.0 |
| 累计稍后阈值放大到 99（模拟 AC2 失效） | AC2 期望被排除 | 候选仍在 `top` |
| 需求编辑后仍用旧基线（模拟 AC3 未重置） | AC3 期望 0.0 | 实际 -15.0 |
| 按推荐条数累加扣分（模拟重复计算） | 两条记录只扣一次 | 累加得到 -30.0 |

原始输出见 `docs/checks/negative-control.log`（`NEGATIVE CONTROL caught=4/4`）。

## HTTP 接口

- `POST /api/v1/match/score`：入参 `requirement`、`candidates`、`records`、`weight_versions`、`now`、可选 `top_n`；返回 `top`、`excluded`、`filtered`、`weight_version`。
- `POST /api/v1/match/penalty-rules`：返回 `now` 时刻生效的权重版本与惩罚参数。
- `GET /healthz`：存活探针。

本地启动（只监听本机端口，命令与文档中不写任何地址字面量）：

```powershell
$env:PYTHONPATH = "src"
python -m uvicorn match_penalty.api:app --port 8000
```

## 与平台其他工单的对接点

- **数据来源**：需求、候选、推荐记录、权重版本四张表由平台既有模块维护；分值列用 `Numeric(10,1)` / `Numeric(6,1)` 声明，读回后仍由 `models.to_points` 收敛成 `Decimal`；`store.py` 给出 SQLAlchemy 2 参考映射（`match_requirement` / `match_candidate` / `match_recommendation` / `match_weight_version`），接入时替换为工程共享 `Base`，迁移沿用平台既有 Alembic 管理 —— 本单不新增表、不写迁移。
- **推荐记录是只追加事件日志**：写入由既有推荐流程负责，本服务只读；因此重算不会改变历史，也不会把「推荐」重复记一次。
- **权重版本**：`status=published` 且 `effective_from <= now < effective_to` 的版本才参与解析，同刻生效取生效时间最晚的一版；本服务不缓存、不写版本。
- **「不合适」硬过滤**：沿用既有实现，本服务只在排序前剔除并在 `filtered` 中回报。

## 已知边界与不覆盖项

- 只对给定候选重算分数与名次，不生成推荐候选。
- 不实现权重版本的创建、审批与发布，只读取生效版本。
- 硬过滤仅保留桩位（`is_rejected` → `filtered`），具体规则不在本单范围。
- 时间统一按 UTC 处理；接入侧写入 naive 时间会直接报错，需要在写入侧归一。
- 持久层测试使用 SQLite 内存库验证 SQLAlchemy 映射与读路径，未在 PostgreSQL 16 实例上执行；SQL 只用标准类型与简单 `select`，接入 PostgreSQL 预期无需改写，但该环境未实测（如实声明）。

## 测试清单（74 个用例）

| 测试文件 | 用例数 | 覆盖内容 |
| --- | --- | --- |
| `tests/test_penalty_ac1.py` | 12 | AC1 扣分、窗口内单次扣分、已采纳不计罚、参数来自权重版本 |
| `tests/test_deferral_ac2.py` | 7 | AC2 累计稍后、跨窗口累计、排除后仍报扣分 |
| `tests/test_edit_ac3.py` | 4 | AC3 编辑解除扣分与累计、编辑后重新计数 |
| `tests/test_window.py` | 11 | 时间窗边界、阶跃衰减系数、原因文案 |
| `tests/test_models.py` | 6 | 时区校验、参数校验、枚举归一 |
| `tests/test_ranking.py` | 6 | 排序、前 N 名截取、同分稳定、硬过滤、`match.penalties` 结构 |
| `tests/test_weights.py` | 7 | 权重版本解析与边界、不同版本参数改变最终分 |
| `tests/test_idempotency.py` | 5 | 三次重算一致、扣分不叠加、输入不被修改 |
| `tests/test_api.py` | 7 | HTTP 走通 AC1/AC2/AC3、无生效版本 404、naive 时间 422 |
| `tests/test_store.py` | 3 | 读写回环保持时区、库内打分等于内存打分、软删除忽略 |
| `tests/test_precision.py` | 6 | Decimal 量化、86.0-15.0 精确、100 次扣分累加、float 漂移对照、同分排序稳定、微秒窗口边界 |