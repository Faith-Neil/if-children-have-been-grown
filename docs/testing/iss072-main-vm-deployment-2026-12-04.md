为什么有这个文件：登记 ISSUE-072 / OPS-M0-T05 将 `origin/main@764f8f1` 部署到三机内网应用机的实际验证证据与边界。

它解决什么问题：区分镜像构建、真实部署、数据库迁移、连通性验证和未覆盖的业务验收，避免把健康检查误写成完整产品上线验收。

# ISSUE-072 main 764f8f1 VM 部署验证记录（2026-12-04）

| 项目 | 内容 |
|---|---|
| Issue | [ISSUE-072](../../issues/ISSUE-072.md) |
| Task | [OPS-M0-T05](../tasks/OPS-M0.md#ops-m0-t05) |
| 验证日期 | 2026-12-04（UTC+8） |
| 验证性质 | 真实内网部署后运维验证；不是 QA/PD 全业务验收 |
| 结论 | 部署验证通过，建议 PM 复核；限制见文末 |

## 1. 构建与镜像一致性

- 构建来源：`origin/main@764f8f1`（完整提交 `764f8f1185628a68bacc2eba867d578ab1d7d456`），独立干净工作树，不使用落后的本地 `main` 或脏业务分支。
- 本地镜像标签：`icg-app:764f8f1`；本地 containerd 镜像摘要：`sha256:55128cce001e72e685ef5a305d74d6a36405d3ba26f33c61071f43a183054a00`。
- 压缩镜像包：`icg-app-764f8f1.tar.gz`，大小 `311697717` bytes，SHA-256 `e7835fa20a8671a69be9ee2267e0ec4d3de0da57b12b0de2919673f42c5d179b`；本地 gzip 校验通过。
- 应用机远端同路径文件 SHA-256 与上述值完全一致后才执行 `docker load`。
- 远端 classic Docker 载入后 config image ID 为 `sha256:1b015cb8fa763c76dc12809198e2abae316add8e7a401d79c4148d5ce9c20293`。本地与远端 inspect 字段不同是镜像存储后端字段口径差异；一致性证据以传输包 SHA-256 和远端内容探针为准。
- 远端载入镜像内直接验证：Alembic head 为 `0015_project_hotpath_indexes (head)`；`soffice=/usr/bin/soffice`；中文字体可枚举；Python 为 3.12.16。

## 2. 发布前备份

| 数据 | 路径 | 证据 |
|---|---|---|
| MySQL 业务库 | `/root/icg-backups/icg-pre-764f8f1-clean-20261204-080208.sql.gz` | 398233 bytes，mode 600，`gzip -t` 通过，`mysqldump` stderr 为空；使用 `--single-transaction --no-tablespaces --routines --triggers` |
| 早期预备份 | `/root/icg-backups/icg-pre-764f8f1-20261204-074614.sql.gz` | gzip 校验通过；最终切换以 clean 备份为准 |
| blob 业务文件 | `/root/icg-app/backups/icg-blobs-pre-764f8f1-20261204-080229.tar.gz` | 444436 bytes，mode 600，`gzip -t` 通过 |

第一次最终备份曾出现 MySQL tablespace 元数据权限警告；为消除备份证据歧义，已用 `--no-tablespaces` 重新生成 clean 备份。该警告不涉及业务表数据导出失败，但本轮登记以 stderr 为空的 clean 备份为有效证据。

## 3. 数据库迁移

一次性迁移容器使用新镜像和现有 `/root/icg-app/.env` 执行：

```text
Running upgrade 0014_chapter_version_meta -> 0015_project_hotpath_indexes, project hot-path columns and indexes
```

迁移后在 MySQL 机核实：

- `alembic_version=0015_project_hotpath_indexes`；
- `demo_project.last_accessed_at` 存在且带索引；
- `demo_project.status` 存在，默认 `preparing` 且带索引；
- 索引包括 `idx_demo_project_company`、`idx_demo_project_last_accessed`、`idx_demo_project_updated`、`idx_demo_project_status`。

## 4. 切换与回滚保留

切换顺序：停止旧容器 → 不重删而重命名 → 停机状态最终拷贝 blob → bind mount 持久目录启动新容器 → 连续健康检查。

- 旧容器保留为 `icg-app-pre-764f8f1-20261204080451`，镜像 `icg-app:b5debf2`，状态 `Exited (0)`。
- 新容器名 `icg-app`，ID `8dac1c9dc692d2f9fa14ee8e164939258e3d6665c74d65092db329157abf5a00`，镜像 `icg-app:764f8f1`，restart policy `unless-stopped`。
- 端口绑定保持现场原样：`0.0.0.0:8710->8710/tcp`。这不是本次新增暴露面，但明文 HTTP 直接暴露仍是既有运维风险。
- 新容器挂载：`/var/lib/icg/blobs` → `/opt/icg/backend/bid-core/data/blobs`。
- 停机状态拷贝后核验：3 个 blob 文件，文件字节合计 560733，所有文件名 SHA-256 摘要与内容实际摘要一致；容器内再次核验 `blob_digest_bad=0`。
- 自动回滚脚本已准备但未触发。**2026-12-07 修正：原“把旧容器改回 `icg-app` 并启动”的人工回滚口径废止；任何自动脚本若执行同等动作也同样禁用**，因为该旧容器没有挂载 `/var/lib/icg/blobs`，直接启动会看不到切换后新上传的原件、附件或导出快照。**同日二次修正：旧镜像 `icg-app:b5debf2` 只识别到 Alembic `0014`，在已升 `0015_project_hotpath_indexes` 的数据库上直接走默认 `deploy/entrypoint.sh` 会因找不到 `0015` 而退出。**现行要求是：停止现容器前先在已迁移数据库副本上核验回滚路径；确认 `0015` 仅为 additive 后，用旧版镜像新建回滚容器，完整复用真实解析出的宿主 blob 挂载目录、环境变量、网络与端口配置，并通过 `--entrypoint /bin/sh` 执行保留生产环境变量校验、但不触发旧镜像 Alembic 的受控启动命令；启动后先核验 `/health` 与 `persistent=true`，再确认切换后新上传的文件仍可下载。每次回滚仍须复核数据库实际版本兼容性，不能把该跳过迁移命令推广到未来迁移。

## 5. 部署后健康与前端

外部从运维机访问 `http://192.168.35.17:8710/health` 返回 HTTP 200：

```json
{"status":"ok","mode":"production","repository":"mysql","model":"mock","effective_model":"company_real","persistent":true,"single_process":true,"healthy":true}
```

解释：`model=mock` 表示进程内置默认 provider 仍是替身；`effective_model=company_real` 只表示数据库中已保存公司真实模型配置。它不证明真实模型端点可用，也不证明生成链路已验收。

前端验证：

- `GET /` 返回 HTTP 200，HTML 含 `id="root"`；
- 首批 JS 资产 `/assets/index-Bd3gf64L.js`、`rolldown-runtime-8BhlS34s.js`、`jsx-runtime-CKdRH8h4.js`、`api-DzH9MCYT.js`、`ActionButton-BZk2ohEn.js`、`app-BZ1swFYD.js` 均返回 HTTP 200。

容器日志显示 Alembic 已执行、uvicorn 启动完成，无启动异常。切换后已有浏览器请求因旧会话失效返回 401，这符合单容器重启后的会话失效预期，用户需要重新登录。

## 6. MySQL、RAGFlow 与 LibreOffice

- MySQL：`/health` 的 `healthy=true` 来自应用对 MySQL 的实时 `SELECT 1` 探活；迁移和版本查询也已直连 `192.168.35.18` 核实。
- RAGFlow：数据库中 `system` 与公司 `co-997f5b1b` 配置均启用、均含加密 API Key、base URL 为 `http://192.168.35.19`。在运行容器内用解密后的配置直接调用客户端健康检查，未打印密钥：公司配置 95 ms、system 配置 57 ms，均返回组件键 `db/doc_engine/message_queue/redis/status/storage`。
- 未认证探测 `http://192.168.35.19/api/v1/system/status` 与 `:9380` 均返回 401 `Missing Authorization header`，证明服务要求认证且网络可达。
- LibreOffice：运行容器内 `soffice` 存在；中文字体 15 个 family；合成文本 `.doc` 转 PDF 返回码 0，生成 PDF 14058 bytes。

## 7. 仓库治理与配置检查

- `docker compose -f deploy/docker-compose.yml config --quiet`：通过（使用合成占位环境变量，仅验证配置语法，不连接真实服务）。
- `node scripts/check-project-governance.cjs`：通过，998 份 Markdown、556 项任务、72 项 Issue。
- `node --test tests/governance/*.test.cjs`：12/12 passed。
- 未运行业务前后端测试套件：本任务没有业务程序、API 或前端行为变化；部署实证以目标机验证为准。

## 8. 2026-12-07 运行态固化验证

本追加验证只覆盖仓库化配置与文档，不重新部署生产应用或 RAGFlow：

- `deploy/ragflow-ingestors.compose.yml` 是 RAGFlow 上游 Compose 的 override，不作为独立 Compose 项目校验镜像字段；用最小合成 base compose 合并验证后，`ragflow-cpu` 最终 command 包含 `--enable-adminserver`、`--init-superuser` 与 `--ingestors=3`。
- `deploy/Dockerfile` 静态核对包含 `NODE_OPTIONS=--max-old-space-size=4096`，且仍执行标准 `pnpm build`，未写入关闭压缩或复制补丁产物的逻辑。
- `deploy/README.md` 核对包含 ingestor 上线检查命令、存量 `parser_config` 同步顺序、标准镜像重建命令和禁止继续叠加补丁镜像的发布纪律。
- PR #67 Devin Review 手册修正复核：`deploy/README.md` 已包含首次启用宿主 blob 挂载的“停止写入并保留旧容器 → 复制旧可写层 blob → 核对数量与摘要 → 启动挂载新容器 → 用升级前历史文件验证下载”迁移顺序；已明确禁止直接 `docker start` 未挂载同一宿主目录的旧容器，改为用旧版镜像新建完整复用挂载、环境变量、网络与端口配置的回滚容器，并用切换后新上传文件验证下载；已区分 Compose 托管实例与独立容器生产实例的一次性交接流程。
- 收尾验证结果：RAGFlow override 合并后的 command 同时包含 `--enable-adminserver`、`--init-superuser`、`--ingestors=3`；应用 compose 配置语法通过；`node scripts/check-project-governance.cjs` 通过（998 份 Markdown、556 项任务、72 项 Issue）；`node --test tests/governance/*.test.cjs` 12/12 passed；`git diff --check` 无输出。

## 9. 未覆盖范围与诚实限制

1. 未执行登录后的完整业务链路：建项、上传招标、解析确认、矩阵响应、分节生成、编辑锁定、检查拦截、两卷导出均未在本轮逐项验收。
2. RAGFlow 只验证已保存密钥的服务健康连通；未执行租户数据集检索、文档同步或知识库召回验证，不能据此声称 RAGFlow 业务集成已完整验收。
3. `effective_model=company_real` 不等于模型服务可用；未执行真实模型生成冒烟。
4. 端口仍按旧现场绑定 `0.0.0.0:8710`，未做 Nginx/HTTPS/防火墙整改。
5. 切换导致既有登录会话失效；用户需重新登录。
6. 本次只部署 `origin/main@764f8f1`；治理记录与运行态收口已进入 PR #67，但尚未合入 main。
7. 2026-12-07 追加收口没有重启生产 RAGFlow，也没有重新构建或切换应用镜像；3 个 ingestor 的生产事实来自上线后现场记录。`parser_config` 一次性同步是操作指引，真正执行前必须确认应用镜像包含 ISSUE-075 对应同步修复。
8. PR #67 Devin Review 手册修正只完成文档口径与静态核验；没有在本轮重新执行 blob 迁移、生产回滚或独立容器交接 Compose，不能把该修正写成生产流程已再次实演。
