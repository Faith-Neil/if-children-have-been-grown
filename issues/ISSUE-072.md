为什么有这个文件：登记 2026-12-04 将 origin/main 最新提交 `764f8f1` 通过 Docker 镜像发布到公司三机内网应用机的版本部署事项。

它解决什么问题：避免把线上版本替换、数据库迁移、备份与回滚证据散落在会话里，也避免把部署完成误写成产品验收完成。

# ISSUE-072：main 764f8f1 三机内网应用机 Docker 部署

| 项目 | 内容 |
|---|---|
| Issue ID | ISSUE-072 |
| 类型 | version |
| 优先级 | P0 |
| 状态 | in-review |
| 登记日期 | 2026-12-04 |
| 最后更新日期 | 2026-12-07 |
| revision | ops-main-deploy-r3 |
| 关联 Task | [OPS-M0-T05](../docs/tasks/OPS-M0.md#ops-m0-t05) |
| 关联 PR | [PR #67](https://github.com/Faith-Neil/if-children-have-been-grown/pull/67)；不自动合并，合入状态以 GitHub 为准 |
| 本地验收 | 通过：真实部署、迁移、健康、前端资产、MySQL、RAGFlow 连通、blob 与 LibreOffice 探针已核验；PR #67 部署/回滚手册缺陷已做文档修正；非全业务 QA/PD 验收 |
| 合入 | 部署目标已合入 main（`764f8f1`）；本 Issue 治理记录未合入 |
| 发布 | 已部署到 `192.168.35.17`：运行 `icg-app:764f8f1`；旧容器/旧镜像保留，待 PM 复核 |
| 交付说明 | [OPS-M0-T05 交付](../docs/delivery/OPS-M0-T05.md) |
| 代码 / 流程解释 | 无业务代码变更；[OPS-M0-T05 流程说明](../docs/code/OPS-M0-T05.md) |
| 验证记录 | [iss072-main-vm-deployment-2026-12-04](../docs/testing/iss072-main-vm-deployment-2026-12-04.md) |

## 现象与证据

用户 2026-12-04 要求连接公司内网三台虚拟机并部署当前 main 最新版本：`192.168.35.17`（`icg-app`）、`192.168.35.18`（`icg-mysql`）、`192.168.35.19`（`icg-ragflow`）。现场核实：

- 应用机当前容器为 `icg-app`，镜像 `icg-app:b5debf2`，已运行约 3 周，`/health` 返回 `status=ok`、`mode=production`、`repository=mysql`、`persistent=true`、`single_process=true`。
- MySQL 机容器为 `icg-mysql`（`mysql:8.0`），业务端口绑定 `192.168.35.18:3306`。
- RAGFlow 机运行 `infiniflow/ragflow:v1.0.0-rc2` 及 Infinity/kvrocks/NATS/MinIO/MySQL 组件，API 端口 `9380` 可达。
- 本地 `origin/main` 已推进到 `764f8f1`（PR #66 合入，含 ISSUE-071）；线上镜像相对落后，且目标相对线上提交包含 Alembic `0015_project_hotpath_indexes` 迁移。

## 影响与分流

- 影响范围：公司内网应用机容器替换、业务库 Alembic 迁移、发布前备份、回滚镜像保留、健康检查、LibreOffice 转换探针、MySQL/RAGFlow 连通性冒烟；2026-12-07 追加范围为上线后运行态漂移的仓库化收口及 PR #67 部署/回滚手册修正。
- 本次处理范围：仅从 `origin/main@764f8f1` 构建 `icg-app:764f8f1` 镜像并部署到应用机；保留现有环境文件与密钥，不把凭据写入仓库或日志。追加收口只固化 RAGFlow `--ingestors=3`、前端标准构建内存参数、存量 `parser_config` 运维指引、标准镜像发布纪律、blob 挂载迁移/回滚边界和独立容器交接 Compose 手册，不重新部署生产服务。
- 不纳入：MySQL/RAGFlow 版本升级；Nginx/HTTPS 反代改造；防火墙整改；业务功能验收或 PRD 完成度签署；模型服务自身故障修复。
- 依赖与风险：部署需短暂重启应用容器；数据库迁移前必须先完成可恢复备份；若健康检查失败，应回滚到 `icg-app:b5debf2` 并保留现场日志。

## 实施任务与互链

| Task ID | 输入与目标 | 涉及路径 | 验收 | 当前状态 |
|---|---|---|---|---|
| [OPS-M0-T05](../docs/tasks/OPS-M0.md#ops-m0-t05) | `origin/main@764f8f1`、三机现场、现有 `.env`；构建镜像、备份、部署、迁移核验与冒烟；2026-12-07 追加运行态仓库化收口与 PR #67 部署/回滚手册修正 | `deploy/Dockerfile`、`deploy/ragflow-ingestors.compose.yml`、应用机 `/root/icg-app/`、MySQL 机备份目录 | AC-01～AC-09 | in-review |

## 验收条目

| 编号 | 可检查的完成条件 | 结果与证据 |
|---|---|---|
| AC-01 | 镜像由 `origin/main@764f8f1` 构建，标签 `icg-app:764f8f1`，记录镜像 ID / digest 与构建日志 | 通过：传输包 SHA-256 `e7835fa2...`；远端载入 config ID `1b015cb8...`，内容探针一致 |
| AC-02 | 应用替换前在 MySQL 机完成 `icg` 库一致性备份，记录文件路径、大小与可恢复边界；上传原件 blob 持久化另按 AC-07 核验 | 通过：clean 备份 398233 bytes，gzip/stderr 核验通过，路径见验证记录 |
| AC-03 | 新容器启动后 `/health` 同时满足 `status=ok`、`mode=production`、`repository=mysql`、`persistent=true`、`single_process=true` | 通过：外部 HTTP 200，另含 `healthy=true`；前端资产 200 |
| AC-04 | Alembic 迁移达到目标 head（至少含 `0015_project_hotpath_indexes`），迁移失败不得强行继续运行新版本 | 通过：已升 `0015_project_hotpath_indexes`，版本、列和索引已核实 |
| AC-05 | 应用机到 MySQL 3306、RAGFlow 9380 连通；容器内 LibreOffice 与中文字体探针通过 | 通过：MySQL 探活 true；RAGFlow 配置连通；LibreOffice/中文字体/转 PDF 通过 |
| AC-06 | 旧镜像 `icg-app:b5debf2` 保留可回滚；部署证据、限制与回滚方式写入交付/验证记录 | 通过：旧容器与旧镜像保留；证据、限制和回滚方式已登记 |
| AC-07 | 旧容器内 `/opt/icg/backend/bid-core/data/blobs` 的上传原件、附件与导出快照先迁出到宿主机持久目录，文件数与 SHA-256 摘要核验一致，新容器以 bind mount 使用同一目录 | 通过：3 个 blob 迁入 `/var/lib/icg/blobs`，摘要一致，新容器 bind mount |
| AC-08 | 上线后运行态漂移固化进仓库：RAGFlow 3 ingestor 可复现、前端标准构建内存参数明确、存量 `parser_config` 同步指引和标准镜像发布纪律入库 | 通过：`deploy/ragflow-ingestors.compose.yml`、`deploy/Dockerfile`、`deploy/README.md` 已更新；不重新部署生产服务 |
| AC-09 | PR #67 部署与回滚手册缺陷修正：首次启用宿主 blob 挂载迁移步骤明确，禁止直接重启未挂载旧容器回滚，独立容器一次性交接 Compose 流程明确 | 通过：`deploy/README.md`、验证记录与流程说明已修正；本轮只做文档与静态核验，未重新执行生产迁移/回滚 |

## 六份基线 impact 与同步表

| 基线 | impact：有影响 / 无影响 / 待评估及原因 | 更新路径 / 章节 | revision / Issue ID / 日期 | 同步状态 |
|---|---|---|---|---|
| PRD | 无影响：本轮只替换部署版本并固化运维运行态/手册，不改变产品范围、页面或业务规则 | `docs/PRD.md` 不改 | ops-main-deploy-r3 / ISSUE-072 / 2026-12-07 | 已核对 |
| ROADMAP | 无影响：不改变里程碑、优先级或发布顺序；仅记录运维发布与收口 | `docs/ROADMAP.md` 不改 | 同上 | 已核对 |
| ARCHITECTURE | 有影响但仅为部署事实补充：三机架构不变，blob 持久化、3 个 ingestor、标准构建内存参数、标准镜像发布纪律、blob 挂载迁移/回滚边界与独立容器交接 Compose 手册已补入部署底座 | `deploy/README.md`、`deploy/docker-compose.yml`、`deploy/.env.example`、`deploy/Dockerfile`、`deploy/ragflow-ingestors.compose.yml` | 同上 | 已同步 |
| TASK_BOARD | 有影响：新增 OPS-M0-T05，并补充运行态收口范围 | `docs/TASK_BOARD.md` | 同上 | 已同步为 in-review |
| PROJECT_STATUS | 有影响：记录当前部署进展、结果与运行态收口 | `docs/PROJECT_STATUS.md` | 同上 | 已同步为 in-review |
| DOCUMENT_INDEX | 有影响：登记 Issue、任务卡变更、交付、流程解释与验证记录 | `docs/DOCUMENT_INDEX.md` | 同上 | 已同步 |

## 处理与复核记录

| 日期 | revision / 状态 | 完成事实、问题与下一步 | 证据 / 复核人 |
|---|---|---|---|
| 2026-12-04 | ops-main-deploy-r1 / in-progress | 已登记部署 Issue 与 OPS-M0-T05；开始构建 `origin/main@764f8f1` 镜像，待备份、部署与验证 | 用户本轮指令与三机 SSH 现场探测 |
| 2026-12-04 | ops-main-deploy-r1 / in-review | 已完成镜像传输、clean 备份、Alembic 0015 迁移、blob 持久化迁移与新容器切换；健康、前端资产、MySQL/RAGFlow 连通和 LibreOffice 探针通过。最高仅建议 in-review，待 PM 复核 | 部署验证记录；运维 Agent 自检 |
| 2026-12-07 | ops-main-deploy-r2 / in-review | 按用户要求清理 4 个临时排查文件，并把上线后运行态漂移固化进仓库：RAGFlow `--ingestors=3` Compose 覆盖、前端标准构建 `NODE_OPTIONS=--max-old-space-size=4096`、存量 `parser_config` 一次性同步指引、标准镜像重建纪律。不重新部署生产服务，不合并 PR | 用户本轮指令；deploy 配置与文档复核 |
| 2026-12-07 | ops-main-deploy-r3 / in-review | 按 PR #67 Devin Review 修正 3 项部署与回滚手册缺陷：补齐首次启用宿主 blob 挂载迁移步骤；废止直接重启未挂载旧容器的回滚口径，改为旧镜像新建完整复用挂载/环境/网络的回滚容器并验证新版上传文件可下载；补充独立容器一次性交接 Compose 流程。纯文档修正，不重新部署生产服务 | PR #67 Devin Review 意见；`deploy/README.md` 与验证/流程记录复核 |

## 本地验收与后续合入发布

- 本地验收结论与日期：2026-12-04 通过真实部署运维验证；2026-12-07 通过运行态仓库化收口复核及 PR #67 部署/回滚手册修正静态复核；均不是 QA/PD 全业务验收。
- 验证方式、通过及失败项、未覆盖范围：见验证记录；失败项无，未覆盖完整业务链路、知识库检索召回和真实模型生成；手册修正未重新实演生产迁移、回滚或 Compose 交接。
- 六份基线同步与互链复核：已执行；PRD/ROADMAP 无影响，ARCHITECTURE 仅补部署持久化和运行态固化事实。
- PR 状态：[PR #67](https://github.com/Faith-Neil/if-children-have-been-grown/pull/67) 已创建；不自动合并，合入状态以 GitHub 为准。
- 合入提交与日期：部署目标 `764f8f1` 已在 main；治理记录与运行态收口未合入。
- 发布版本与日期：2026-12-04 已部署 `icg-app:764f8f1` 到 `192.168.35.17`；2026-12-07 追加收口不重新部署生产服务。
