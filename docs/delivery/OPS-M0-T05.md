# OPS-M0-T05 交付说明

| 项目 | 内容 |
|---|---|
| Task ID | OPS-M0-T05 |
| 状态建议 | in-review；建议 PM 复核后标 done |
| 关联 Issue | [ISSUE-072](../../issues/ISSUE-072.md) |
| 代码 / 流程说明 | [../code/OPS-M0-T05.md](../code/OPS-M0-T05.md) |
| 验证记录 | [../testing/iss072-main-vm-deployment-2026-12-04.md](../testing/iss072-main-vm-deployment-2026-12-04.md) |

## 实际完成

已将 `origin/main@764f8f1`（完整提交 `764f8f1185628a68bacc2eba867d578ab1d7d456`）构建为 `icg-app:764f8f1` 并部署到 `192.168.35.17` 应用机。新容器正在运行，旧容器 `icg-app-pre-764f8f1-20261204080451` 与旧镜像 `icg-app:b5debf2` 均保留作回滚现场。

发布前完成 MySQL clean 备份与 blob 备份；Alembic 已从 `0014_chapter_version_meta` 升到 `0015_project_hotpath_indexes`。发现并处理了一个部署基线风险：旧容器内存在未持久化 blob 业务文件，直接删除旧容器会造成 MySQL 备份无法覆盖的原件丢失。本次已将 3 个 blob 文件迁入 `/var/lib/icg/blobs`，按内容摘要校验一致，并以 bind mount 挂入新容器。

2026-12-07 追加收口：把上线后的运行态漂移固化进仓库。新增 `deploy/ragflow-ingestors.compose.yml` 以 RAGFlow rc2 原生 `--ingestors=3` 复现 3 个摄入 worker；`deploy/Dockerfile` 前端构建阶段设置 `NODE_OPTIONS=--max-old-space-size=4096`，同时保留标准压缩 `pnpm build`；`deploy/README.md` 补充 ingestor 上线检查命令、存量知识库 `parser_config` 一次性同步指引，以及后续只能走标准镜像重建、不再叠加补丁镜像的发布纪律。

2026-12-07 PR #67 Devin Review 手册修正：补齐首次启用宿主 blob 挂载时的迁移步骤，明确先停止写入并保留旧容器、从旧容器可写层复制业务文件并核对数量与摘要、再启动挂载新容器并用升级前历史文件验证下载；废止“直接重启未挂载旧容器”的回滚口径，改为用旧版镜像新建完整复用宿主挂载、环境变量、网络与端口配置的回滚容器，并验证切换后新上传文件仍可下载；同时区分 Compose 托管实例与当前独立容器生产实例，补充一次性交接 Compose 的端口释放、健康、端口绑定和用户入口复核步骤。

## 验收证据

- 镜像包远端 SHA-256 与本地一致：`e7835fa20a8671a69be9ee2267e0ec4d3de0da57b12b0de2919673f42c5d179b`。
- MySQL clean 备份：`/root/icg-backups/icg-pre-764f8f1-clean-20261204-080208.sql.gz`，398233 bytes，gzip 通过且 mysqldump stderr 为空。
- blob 备份：`/root/icg-app/backups/icg-blobs-pre-764f8f1-20261204-080229.tar.gz`，444436 bytes，mode 600。
- `/health`：`status=ok`、`mode=production`、`repository=mysql`、`persistent=true`、`single_process=true`、`healthy=true`。
- 数据库版本：`alembic_version=0015_project_hotpath_indexes`；新增列与热路径索引已在 MySQL 核实。
- 前端：`GET /` 200，首批构建 JS 资产均 200。
- RAGFlow：运行容器内使用已保存加密配置解密后直连健康检查成功；未打印密钥。公司与 system 配置均可达 `http://192.168.35.19`。
- LibreOffice：`soffice` 存在、中文字体 15 个 family、合成 `.doc` 转 PDF 成功。
- 运行容器：`icg-app` 使用 `icg-app:764f8f1`，`unless-stopped`，挂载 `/var/lib/icg/blobs`。
- 仓库检查：compose 配置语法通过；`node scripts/check-project-governance.cjs` 通过；`node --test tests/governance/*.test.cjs` 12/12 passed。
- 2026-12-07 收口检查：`deploy/ragflow-ingestors.compose.yml` 作为 override 与最小合成 base compose 合并后命令包含 `--enable-adminserver`、`--init-superuser`、`--ingestors=3`；应用 compose 配置语法通过；`node scripts/check-project-governance.cjs` 通过（998 份 Markdown、556 项任务、72 项 Issue）；`node --test tests/governance/*.test.cjs` 12/12 passed；`git diff --check` 无输出。
- 2026-12-07 PR #67 Devin Review 手册修正复核：`deploy/README.md` 已包含首次启用宿主 blob 挂载迁移、禁止直接重启未挂载旧容器的回滚边界，以及独立容器一次性交接 Compose 流程；该修正为纯文档与静态核验，未重新执行生产迁移、回滚或 Compose 交接。

## 限制与风险

本轮是真实部署与运维冒烟，不是 QA/PD 全业务验收。未执行登录后的建项、解析、矩阵、生成、编辑锁定、检查拦截、两卷导出全流程；未执行知识库检索召回或真实模型生成。`effective_model=company_real` 只说明数据库保存了真实模型配置，不证明模型服务可用。

服务端口沿用旧现场 `0.0.0.0:8710`，未做 Nginx/HTTPS/防火墙整改。容器替换使旧登录会话失效，用户需要重新登录。治理记录与运行态收口已进入 PR #67，但本交付不代表已合入。

2026-12-07 追加收口只固化运维配置和操作纪律：本分支不实现 ISSUE-075 的 `parser_config` 同步业务代码，也不重新部署应用或 RAGFlow；真正执行存量快照同步前必须确认运行镜像已包含对应修复。3 个 ingestor 的生产事实来自上线后现场记录，本轮验证覆盖 Compose 覆盖文件合并结果和文档命令，不代表再次重启生产 RAGFlow。PR #67 手册修正同样只做文档口径与静态核验，未重新实演 blob 迁移、生产回滚或独立容器交接 Compose。

## 基线与文档同步

- PRD：无影响，本轮不改变产品范围、页面、角色或业务规则。
- ROADMAP：无影响，不改变里程碑或优先级。
- ARCHITECTURE：有部署事实影响；三机拓扑不变，但 blob 持久化要求、首次挂载迁移、回滚边界与 Compose 交接流程已补入 `deploy/` 文档和 compose 配置。
- TASK_BOARD / PROJECT_STATUS / DOCUMENT_INDEX / Issue：已同步为 in-review 口径。
- 代码变化：无业务代码变化；仅有部署持久化配置与文档记录，说明见 [../code/OPS-M0-T05.md](../code/OPS-M0-T05.md)。

建议 PM 复核部署证据和限制后决定是否将 OPS-M0-T05 标 done；复核前保持 in-review。
