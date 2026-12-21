为什么有这个文件：记录 BE-ISS083-T02（PR-2）全部验证实跑数据与局限，作为 QA 签署与 PM 决策依据。

它解决什么问题：把合成测试、受影响回归、门禁实跑与已知局限集中留档，防止「测绿即上线」的口径漂移。

# ISSUE-083 PR-2 验证记录（2026-12-21）

| 项目 | 内容 |
|---|---|
| 范围 | 事实表源头纠偏、period_type、L1/L2 约束、L3 自愈、Evidence Gate、承诺分级拍板、跨章去重、前端类型/抽屉/节级展示 |
| 环境 | 本地合成数据与 mock；未连接 `.17`/`.19`；真实 RAGFlow/模型连通性受 `ICG_RUN_REAL_*` 门控未启用 |
| 分支 | `feat/iss-083-pr2-fact-sheet-writing-constraints-and-evidence-gate`（基线 `origin/main @ ed55119`） |

## 新增合成套件（36 例，全部通过）

| 套件 | 例数 | 覆盖点 |
|---|---|---|
| `test_iss083_fact_source.py` | 3 | `is_scoring_row_text` 判定；评分行只进审计不进事实表；SLA 优先 `sla_slots` |
| `test_iss083_period_type.py` | 3 | `classify_period_role` 分角色；`extract_service_profile` 打 period_type；延保/预案与服务期不冲突；「备件库存」不误报跨行业 |
| `test_iss083_evidence_gate.py` | 8 | 三证据源消费；监控阈值百分比放行；internal_review 与 submission 分层阻断差异；release_key 逐条放行审计；verifier 单轨消费无双轨 |
| `test_iss083_commitment_tier.py` | 7 | T0～T3 分类；T2 approve 转 T1 且账本版本 +1；T3 在线拍板抛 `COMMITMENT_DECISION_REQUIRED`；角色权限校验 |
| `test_iss083_selfheal.py` | 8 | 自称统一并保护 `[标:]`/引号/合同引用；机械前缀删除；表格占位收敛；伪标题降级；`MON_GET_DATABASE`/`SQL0964C`/`HADR_STATE`/`APT_CONFIG_FILE` 保留 |
| `test_iss083_cross_dedupe.py` | 7 | ≥0.78 & ≥120 字双门槛；表格/产品名/评分点段保护；数值冲突段分流 `metric_slots.compare`；替换审计字段完整 |

## 受影响回归

- 全套 `tests/backend` 回归：**2287 passed / 58 skipped / 0 failed**（47m21s；含 `test_iss080_commitment_ledger.py`、`test_iss081_section_prompt.py`、全部 `test_iss082_*`、错误码冻结表测试）。
- 修错记录：评分行判定收紧导致评分细则单元格漏判（已放宽为任一单元格 `parse_score` 命中）；中文数词时间句漏打 `period_type`；`[标:]` 保护区间误吞整行（收窄至括号本体）；`COMMITMENT_DECISION_REQUIRED`/`EVIDENCE_GATE_BLOCKED` 漏登记 `errors.py` 状态表（已补 409）；事实表结构化对象直接顶掉标量读取，改为「标量值 + `fact_sources` 平行映射」兼容全部存量消费者；人工改表后快照 `fact_sources` 未同步导致 prompt 读旧口径（已同步）；`test_tv_m0_t25` 四库检索测试在 `ed55119` 基线已红（PR-1 封板 #4 的遗留），按生产真实调用形态补传 `section_title`；必答要点剥离误伤评分细则行（剥离只作用于必答要点，评分细则行保持原文单列）；项目级 SLA 要点过滤原依赖「SLA 恰好进事实表」的巧合，改为 `build_section_prompt` 显式复用 `_section_points` 语义；`test_technical_rag` system prompt 断言按 §4.2 零负偏离禁令口径更新；续写测试 fake 按 `_CONTINUE_SYSTEM` 特征区分首轮/续写轮；`generation_orchestrator.VOLUME_DRAFT_KEYS` 补 `cross_dedupe_audit`/`fact_source_audit` 持久化白名单。

## 工程门禁实跑（全部 exit 0）

| 门禁 | 结果 |
|---|---|
| `python -m pytest tests/backend -x -q` | 见上，0 failed |
| `pnpm --dir frontend/web test` | 811 passed / 0 fail |
| `pnpm --dir frontend/web lint`（`tsc -b --noEmit`） | exit 0 |
| `python backend/bid-core/export_openapi.py --check` | exit 0（契约 100% 一致） |
| `python backend/bid-core/smoke_t06.py` | exit 0 |
| `node scripts/check-project-governance.cjs` | exit 0 |
| `node --test tests/governance/*.test.cjs` | 12 pass |
| `git diff --check` | exit 0 |

## 红线核查

- `infra/ragflow_client.py`、本标 tender 临时库逻辑、`${company_id}::` 租户隔离零改动；PR-3 范围（状态机/红线台/质量 8 条用户面/覆盖视图）未触碰。
- `technical_verifier.py` 编造类判定已下沉为消费 `evidence_gate` 结果，无第二套判定并存。
- `taxonomy/product_family.json` 缺失时 `taxonomy_data` 加载器优雅回退（PR-1 并行兼容）。
- 合成测试零真实客户名；无公网模型/外部服务调用。

## 局限

- 全部验证为本地合成数据与 mock；真实 RAGFlow/MySQL/Qwen 链路未在本卡实跑。
- T3 拍板语义按设计冻结为「禁止在线拍板」，仅验证错误码与门禁，不含法务流程集成。
- `gh pr checks` 以 CI 快照为准，不等于人工复核结论。
