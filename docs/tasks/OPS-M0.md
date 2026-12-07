# OPS-M0：工作区与协作运维

日期：2026-10-12。治理修订：g1.1。此里程碑包含工作区同步和内网部署草案，不是产品业务功能或全系统M0门禁。T02 只交付文档。

<a id="ops-m0-t01"></a>

## OPS-M0-T01 · 全工作区云端同步

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 3小时，另计等待与网络中断 |
| 关联Issue | [ISSUE-004](../../issues/ISSUE-004.md) |
| 依赖 | [FE-M0-T02](FE-M0.md#fe-m0-t02)；用户已确认整个工作区与合同排除范围 |
| 来源 | [架构](../ARCHITECTURE.md)工程治理；用户2026-10-09工作区同步要求 |
| 完成交付 | [专属交付](../delivery/OPS-M0-T01.md) |
| 代码解释 | [代码说明](../code/OPS-M0-T01.md) |

范围：在不建立父子两套Git历史的条件下纳入整个工作区。保留历史资料及来源，合同原件、凭据与运行输出排除上传。实现可启停、可观察的自动快照与快进同步；对双方分叉、人工暂存、敏感文件和异常状态保全现场。

步骤：盘点并记录映射；核对远端；迁移单一Git根；实现及验证工具；加密配置令牌并启用持续同步；记录实际运行证据及限制。

- [x] 根工作区与远端同一历史，原仓库相对路径不变；合同未跟踪。
- [x] 本地真实推送及远端快进获取验证通过；冲突不自动覆盖。
- [x] 令牌未入库，持续服务与登录启动设置可查看、可停止。
- [x] 实际代码解释、交付、进度及所有受影响文档/索引完成同步。

<a id="ops-m0-t02"></a>

## OPS-M0-T02 · 内网部署草案

| 字段 | 内容 |
|---|---|
| 状态 | done |
| 估算 | 对照现有入口写一份草案；不含搭环境和等待选型 |
| 关联Issue | [ISSUE-017](../../issues/ISSUE-017.md) |
| 依赖 | [BE-M0-T01](BE-M0.md#be-m0-t01) 的现有进程入口。业务库按 [ISSUE-010](../../issues/ISSUE-010.md) 已登记的 MySQL 8 写入草案。嵌入和向量库按后续转达的用户决定记为 RAGFlow 自带；不改 ISSUE-010 正文 |
| 来源 | 现有 `backend/bid-core` 与 `frontend/web` 的运行说明 |
| 完成时交付 | [专属交付](../delivery/OPS-M0-T02.md) |
| 代码解释 | 无。不修改运行代码 |

范围：写内网放置、配置与密钥、自建 runner、备份回滚，MySQL 8 的字符集、内网部署、mysqldump 或 XtraBackup 加 binlog 时间点恢复、迁移与程序回滚的关系，以及 RAGFlow 的单独放置和连通。建表和 RAGFlow 适配器不在本卡。

当前条件：用户 10-12 14:34 确认。本卡为 done。没有环境，未部署。

可验证验收：

- [x] 草案写明当前单进程入口、静态构建和健康检查字段，并标明尚未部署。
- [x] MySQL 8 与 RAGFlow 分开写。嵌入、向量库和重排都记为 RAGFlow 自带，在 RAGFlow 内配置。ISSUE-010 正文不在本卡修改。
- [x] 用户 10-12 14:34 确认，本卡标为 done。
- [x] 真实内网、MySQL 和迁移工具的独立验收不由本草案代替。

<a id="ops-m0-t03"></a>

## OPS-M0-T03 · 产品启动连接 MySQL

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 本机改入口并写虚拟机说明 |
| 关联Issue | [ISSUE-049](../../issues/ISSUE-049.md) |
| 依赖 | [OPS-M0-T02](OPS-M0.md#ops-m0-t02) 的内网放置约束。业务库仍是 MySQL 8 |
| 来源 | 用户要求停止内存启动，连上数据库，并留下公司虚拟机的 Docker 说明 |
| 完成时交付 | [专属交付](../delivery/OPS-M0-T03.md) |
| 代码解释 | [代码说明](../code/OPS-M0-T03.md) |

范围：本机产品进程只在 MySQL 探测通过后启动。虚拟机用一份 compose 放置 MySQL 8 和应用镜像。不部署到虚拟机，不接入 RAGFlow 或本地模型，不增加应用副本。

可验证验收：

- [x] `Start-Product.ps1` 在库不可达时退出。
- [x] 本机 `/health` 为 `repository=mysql` 且 `persistent=true`。
- [x] [部署说明](../operations/docker-vm-deployment.md) 写明密钥在虚拟机的 `deploy/.env`、健康检查、备份和单进程。
- [x] 说明写明虚拟机尚未执行 compose。


<a id="ops-m0-t04"></a>

## OPS-M0-T04 · 公司三机内网生产部署底座

| 字段 | 内容 |
|---|---|
| 状态 | in-review |
| 估算 | 3小时 |
| 关联Issue | [ISSUE-055](../../issues/ISSUE-055.md) |
| 依赖 | [OPS-M0-T03](OPS-M0.md#ops-m0-t03)；BE/AI 本轮配置要求 |
| 来源 | 用户 2026-11-26 第 4 步要求 |
| 完成时交付 | `docs/delivery/OPS-M0-T04.md` |
| 代码解释 | `docs/code/OPS-M0-T04.md` |

范围：面向「MySQL 服务器 + RAGFlow 服务器 + 应用服务器」三机架构补齐 `deploy/`：Dockerfile 安装 `libreoffice-writer` headless 与中文字体包；compose 与 `.env.example` 固化单 worker、`ICG_REQUIRE_MYSQL=1`、`ICG_SECTION_CONCURRENCY=2`、内网 HTTP 客户端 `trust_env=False`、外部 MySQL/RAGFlow 连接配置与健康检查；`deploy/README.md` 写三机上线步骤、迁移命令、LibreOffice 转换探针命令、RAGFlow 四库初始化自检清单。

可验证验收：

- [x] Dockerfile/compose/env/README 与实际启动入口一致，不引入 Redis、不增加 worker。
- [x] `.doc/.docx` 转 PDF 的 Linux 依赖和中文字体明确安装。
- [x] 上线步骤含迁移、健康检查、转换探针、四库初始化自检与密钥不入库要求。

<a id="ops-m0-t05"></a>

## OPS-M0-T05 · main 764f8f1 三机内网应用机部署

|| 字段 | 内容 |
|---|---|
|| 状态 | in-review |
|| 估算 | 2小时，另计镜像传输与目标机重启等待 |
|| 关联Issue | [ISSUE-072](../../issues/ISSUE-072.md) |
|| 依赖 | [OPS-M0-T04](OPS-M0.md#ops-m0-t04) 的三机部署底座；MySQL/RAGFlow 已在内网运行；部署目标 `origin/main@764f8f1` |
|| 来源 | 用户 2026-12-04 要求将当前 main 最新版本通过 Docker 镜像部署到应用机 |
|| 完成时交付 | `docs/delivery/OPS-M0-T05.md` |
|| 代码解释 | 无业务代码变更；`docs/code/OPS-M0-T05.md` 记录部署流程与限制 |

范围：从 `origin/main@764f8f1` 构建 `icg-app:764f8f1` 镜像；将镜像传输到 `192.168.35.17`；部署前在 `192.168.35.18` 备份业务库；复用应用机现有 `/root/icg-app/.env` 与单容器运行方式替换 `icg-app:b5debf2`；核对 Alembic 迁移、健康检查、MySQL/RAGFlow 连通和 LibreOffice 中文字体探针；迁出并持久化旧容器内 blob 业务文件；保留旧镜像作为回滚路径。2026-12-07 追加收口：把上线后的运行态漂移固化进仓库，包括 RAGFlow `--ingestors=3` Compose 覆盖、前端标准构建 `NODE_OPTIONS=--max-old-space-size=4096`、存量知识库 `parser_config` 一次性同步指引，以及“后续只走标准镜像重建、不再叠加补丁镜像”的发布纪律。同日按 PR #67 Devin Review 修正部署与回滚手册：明确首次启用宿主 blob 挂载迁移、禁止直接重启未挂载旧容器回滚、补充独立容器一次性交接 Compose 流程。不升级 MySQL/RAGFlow，不修改业务代码，不登记凭据。

可验证验收：

- [x] 镜像来源、标签、ID/digest 与构建日志明确。
- [x] 发布前 MySQL 一致性备份路径、大小和时间明确。
- [x] `/health` 为 production/mysql/persistent=true/single_process=true。
- [x] Alembic 版本达到目标 head，迁移失败不强行继续。
- [x] MySQL 3306、RAGFlow 9380、LibreOffice 与中文字体探针通过。
- [x] 旧容器 blob 文件迁入宿主机持久目录，文件数与 SHA-256 摘要一致，新容器 bind mount 该目录。
- [x] 交付、流程解释、验证记录、Issue、看板、项目状态与文档索引同步；最高只标 in-review，建议 PM 复核后标 done。
- [x] 上线后运行态漂移已固化：3 个 RAGFlow ingestor 可用 Compose 覆盖复现，前端生产镜像保留压缩构建并设置 4GiB Node 堆上限，存量 `parser_config` 同步和标准镜像重建纪律写入 `deploy/README.md`。
- [x] PR #67 Devin Review 三项部署/回滚手册缺陷已修复：宿主挂载首次迁移步骤明确，回滚不得直接重启未挂载旧容器，独立容器交接 Compose 的端口与健康复核流程明确。
