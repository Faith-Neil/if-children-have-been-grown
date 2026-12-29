# ISSUE-084 RC4 T07 独立 QA 签署（离线受影响回归通过，真实验收未完成）

日期：2026-12-29。所有验证均在独立只读代码复本（另建临时测试产物）执行，使用合成数据、localhost HTTP/Chromium；不使用客户文件、不连接真实 Qwen/RAGFlow/测试服务器、不部署、不推送。本报告不是最终整合 SHA 全绿证明。真实 MySQL 8.4、Word/WPS 重分页、真实四样本和生产性能预算仍阻塞；本地没有 mysql/mysqld/docker 可执行程序。真实模型与 RAGFlow 测试标记显式禁用。

## 独立验证结果（实际运行）

| 快照 | 项目 | 结果 |
|---|---|---|
| 76bb6fd（rc3 基线）与 bfd5445（第一阶段） | 同机器、合成约 30,930 字，320 个问题，真实 localhost 浏览器（无 route mock） | rc3 实际纸面锚点 0/320，workspace GET 2 次，登录提交至正文/标记可见 2535 ms；rc4 320/320，GET 1 次，2090 ms（单次观察下降约 17.6%，不能代表生产 p95） |
| 73a43a1 | 受影响后端完整 787 项（ISS083/084、technical、分卷定稿、导出证据、承诺台账；排除 mysql/live_model/live_ragflow） | 774 passed, 13 failed, 1 warning；耗时 292.72 s；需要回归修正 |
| 73a43a1 | 前端权威 unit 全量 | 846 passed / 846, 0 failed |
| 73a43a1 | OpenAPI --check、工程治理 checker、治理/原型/workspace-sync CommonJS | 契约一致；1103 份 Markdown、589 项任务、84 个 Issue；28/28 CommonJS passed |
| 73a43a1 → 3a1d5e7 | TypeScript lint/build | 73a 起初因评分清册显示层 unknown[] narrowing TS2322 失败；3a1d5e7 lint + build 实际通过（仍有构建存量 chunk size 提醒） |
| 3a1d5e7 | Chromium 官方全浏览器 + 1 独立合成长文（62 项） | 60 passed / 1 skipped / 1 failed（官方自身 59 passed，合成长文 1 passed；约 5.4min）。失败为旧用例对两个实际“草稿已保存”可见提示的 locator 歧义。 |
| c562f69 | RAG 排除范围及同节真实消费追溯增量，连同 RAG 旧邻接套件 85 项 | 84 passed，1 failed（仍是已知 test_workspace_fields_expose_audit 缺 state.workflows 测试夹具；与本增量无关）。新否定排除、同产品不同动作、比较词不授权、>20 节审计保留与局部重新生成替换测试通过。 |
| fa7b2fa | 唯一 E2E locator 失败定向复跑 | 1 passed；不将跨版本的差异复测冒充同 SHA 全 62 项通过。 |

在 3a1d5e7 中，独立长文本复跑 320/320 纸面锚点、真实 chapter.input_fingerprint 与 workspace 一致、workspace GET 1、单次登录到正文/标记可见 2363 ms；三栏红线台主业务 E2E、编辑锁/保存恢复、跨账号陈旧请求隔离、四断点布局（1920/1440/1280/960）、解析后台作业、真实写作装配（假模型）、流式成功和失败回滚等均通过。

## 73a43a1 的 13 项后端失败（研发修复待定向复测）

- coverage no-copy 的旧警告 fixture 未带当前正文 hash；需保证旧警告不能被冒充当前结果，同时不复制 task-level 警告为行级结果（1 项）。
- pr80 redline release 旧 fixture 仅有 reason 无当前确认指纹；应补真实基线、验证过期/缺指纹拒绝，而不是重新信任裸 reason（3 项）。
- pr80 fallback score 原文无真实评分表，却提供模型 hybrid 元数据；需确保源引证可信，清册不重复、商务 volume/response_mode 语义正确（1 项）。
- PR90 生成期证据反冻结 fixture 未定义确认人账号/owner，且 revocation 后仍期待未重新确认直接生成；按新计划一致性检查补真确认路径和 stale 反例（1 项）。
- workspace outline payload 与 workspace audit 两个 SimpleNamespace fixtures 无 workflows，需补完整 state 或明确不完整确认 false 的断言（2 项）。
- legacy digest 同一评分项无物理坐标两个子要点变为两个评分父项，相关 model prompt 未保留预计的 S-01-2；需防同一评分组分数重复，同时保留不同独立物理行（2 项）。
- model extract 同文本技术要求及评分行双源去重/重复应答需验证，确定权威源分别保留但实际分数及主责无重复（1 项）。
- quality outline-shell 旧 fixture 仅以 constraint_ids 满足普通 spec，需验证真实约束分流 vs 普通 spec 未挂载拒绝通过（1 项）。
- deviation sample 实际 HTTP 在旧大纲后更新条款确认/响应，旧生成直接 200 的断言变 409 stale；应确认 stale 拒绝并新确认后继续生成正例（1 项）。

## 73a43a1 历史阶段结论（由末尾 46607fd 复验结论更新，保留失败证据）

| 卡ID | 结论 | 证据 | 是否建议 PM done |
|---|---|---|---|
| FE-ISS084-RC4-T01 | 部分通过 | 320/320 锚点、workspace 2→1；846 单测、修后 tsc/build；E2E 旧 locator 已定向复测；未验证真实 p95 与完整 60% 首屏数据削减 | 否 |
| BE-ISS084-RC4-T02 | 部分通过，后端回归待复验 | 73a 已运行新增真实 HTTP stale、原句、正式导出检查相关定向项；旧释放记录与真实写作计划兼容性回归需修复；MySQL blocked | 否 |
| BE-ISS084-RC4-T03 | 部分通过，评分回归待复验 | 合成物理源、全卷清册和缺分/同名/价格门禁新增用例在 73a 通过；旧同评分组与某模型 fallback 标签回归未闭合；实际 PDF OCR 未验 | 否 |
| BE-ISS084-RC4-T04 | 部分通过，旧兼容回归待复验 | 研发高密度 141+ 条义务合成 prompt 规划用例被独立 pytest 收集并通过；旧评分子点分组、覆盖约束含义回归未闭合；真实模型大纲未验 | 否 |
| AI-ISS084-RC4-T05 | 部分通过 | 73a 新合成产品/R30/事实授权用例通过，c562 附加否定产品排除与同节消费审计定向测试 84/85 passed（唯一剩余 fixture 无 workflows）；真实 RAGFlow/Qwen 耗时与返回命中尚无证据 | 否 |
| BE-ISS084-RC4-T06 | 部分通过，需终态复验 | 73a 新输出保真、追溯证据/偏离表/正式装配定向验证通过；真实业务 Word/WPS 分页、全部适用义务与原始四样本再验仍缺 | 否 |
| QA-ISS084-RC4-T07 | 阶段签署：待修复，整体不通过 | 受影响后端 13 项 F；同一最终提交全量、MySQL CI、真实四样本及 PD/PM 复核缺失 | 否 |

阶段独立 QA 签署：只认可上表实际运行范围。待主 Agent 确认新集成 SHA 后定向复跑上述失败、验证新增修复并依据最终 SHA 跑必要回归，才能更新签署。ISSUE-083/084 保持 in-review，严禁把测试数当产品完备度。

## 46607fd 修复后补验（独立）

- 精确提交：`46607fd0b958d642c585a49d394b174483f7d9c1`。
- 原有 13 个失败语义（质量规则旧名称映射到成对正负的新用例）+ 全部 RC4 定向用例：**67 passed, 0 failed**，38.07s。覆盖此前 13 项失败，均已独立复跑通过。
- 同快照 production build 成功；受影响浏览器 delta **18 passed, 0 failed**（1.4min），覆盖问题锚定、工作区请求、重生成防呆、过期质检状态、真实解析/目录/生成（替身）/覆盖三栏、候选写入、指纹冲突恢复、响应追溯 Excel。独立长文再次 30,930 字、320/320 纸面锚点、workspace GET=1、单次 2743ms。生产 p95 仍未验证。
- 同一 46607fd 后端受影响全套复跑 **791 passed, 0 failed**（245.26s，1 个 StarletteDeprecationWarning，无跳过；明确排除 mysql/live_model/live_ragflow 标记）。相对 73a43a1 的 787 项增加 4 项；原有 13 个失败语义均独立复测通过。不是全仓 backend CI。
- 根主线后续 62d03b7 仅修正 test_ai_chapter_validation_gate.py 测试夹具（不在本独立套件范围），不改变 46607fd 业务源码。未宣称在这一新 SHA 重新执行全部用例。

## 46607fd 最终受影响离线 QA 签署（supersedes 历史阶段结论）

| 卡ID | 结论 | 证据 | 是否建议 PM done |
|---|---|---|---|
| FE-ISS084-RC4-T01 | 受影响离线回归通过，生产性能待复验 | 46607fd build/18 浏览器通过，320/320 锚点、GET 1；3a1d5e7 全 E2E 60 pass + 1 skip + 1 locator fail，fa7b2fa 定向修复通过，未宣传同 SHA 全量 E2E | 否 |
| BE-ISS084-RC4-T02 | 受影响离线回归通过，生产状态/持久化待复验 | 46607fd 13 原失败转绿，包含 stale 计划/新旧发布记录/证据状态，正式装配与并发版本相关 RC4 真实本机 API 回归；MySQL CI 未实跑 | 否 |
| BE-ISS084-RC4-T03 | 受影响离线回归通过，实际 OCR 复验缺失 | 旧同评分组与双源回归转绿；全卷物理行与价格归属合成，新原文评分缺失门禁 | 否 |
| BE-ISS084-RC4-T04 | 受影响离线回归通过，真实模型复验缺失 | 真正 primary vs 红线约束正负成对，密集义务目录/Prompt 可行规划合成，失败恢复；真实模型四样本未验 | 否 |
| AI-ISS084-RC4-T05 | 受影响离线回归通过，真实 RAGFlow/Qwen 未验 | 产品适用/负面排除、证据权限/事实数值语义、R30 与逐节消费追溯；46607fd 791 项覆盖相关邻接回归 | 否 |
| BE-ISS084-RC4-T06 | 受影响离线回归通过，真实 Word/WPS 重分页/正式递交未验 | 真实本机 HTTP/生成替身/Word XML 合成路径及新偏离输出约束；67 定向、791 受影响后端、18 浏览器 delta | 否 |
| QA-ISS084-RC4-T07 | **本地独立受影响 QA 通过，完整产品验收未通过** | 46607fd 67 定向 / 791 受影响后端 / 18 浏览器 delta / build 全绿；保留历史全量浏览器、FE unit、OpenAPI、治理、失败修复证据；全仓 CI、MySQL、真实模型与真实四样本门禁仍缺 | 否 |

**QA 最终签署范围：46607fd 的 791 项受影响回归真实通过，可以进入后续代码评审/CI；不能批准部署、上线、生产环境正式递交或将 ISSUE/TASK 标 done。** 必须由 PM 明确授权真机环境后，再完成真实四样本与产品复核。实际性能预算、全卷轻量化、流式增量优化与 Word/WPS 重分页仍未提供完成证明。

主 Agent 最后独立补测：62d03b7 修正实际授权确认 fixture（未改生产代码），对应生成验证 12/12；最终前端 846/846、lint、OpenAPI --check 与新增文档治理 1121 Markdown/589 Tasks/84 Issues 均通过。完整 backend CI 仍须核对最终 PR；本轮完整本地套件从较早快照启动，不伪称最终全量已经绿。
