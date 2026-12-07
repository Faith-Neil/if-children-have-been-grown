# OPS-M0-T05 代码 / 流程说明

## 修改概览

本任务没有修改业务代码、API 契约、前端页面或数据库迁移逻辑；部署目标仍然是未改动的 `origin/main@764f8f1`。本分支只补充运维持久化配置与部署记录：

- `deploy/docker-compose.yml`：新增 `${ICG_BLOB_HOST_DIR:-/var/lib/icg/blobs}` 到 `/opt/icg/backend/bid-core/data/blobs` 的 bind mount。
- `deploy/.env.example`：新增 `ICG_BLOB_HOST_DIR=/var/lib/icg/blobs` 示例。
- `deploy/README.md`：补充 blob 目录创建、权限与备份要求；2026-12-07 继续补充 3 个 RAGFlow ingestor、前端标准构建内存参数、存量 `parser_config` 同步和标准镜像发布纪律；同日按 PR #67 Devin Review 补齐首次启用宿主挂载迁移、独立容器交接 Compose，以及禁止直接重启未挂载旧容器的回滚边界。
- `deploy/Dockerfile`：前端构建阶段设置 `NODE_OPTIONS=--max-old-space-size=4096`，保留标准压缩 `pnpm build`。
- `deploy/ragflow-ingestors.compose.yml`：新增 RAGFlow v1.0.0-rc2 `--ingestors=3` Compose 覆盖文件。
- `issues/ISSUE-072.md`、`docs/tasks/OPS-M0.md`、看板、状态与索引：登记部署事实和验收证据。

## 为什么必须补 blob 持久化

`backend/bid-core/icg/infra/blob_store.py` 的注释明确要求生产部署把 `ICG_BLOB_DIR` 指向持久磁盘并纳入备份。未设置时默认写入容器内 `/opt/icg/backend/bid-core/data/blobs`。上传招标文件、附件、导出快照等业务文件按内容寻址存放在这里，MySQL 只保存摘要和状态。

旧应用容器没有 volume mount，现场实际存在 3 个 blob 文件。若按旧脚本直接 `docker rm -f icg-app`，这些文件会随容器 writable layer 被删除，MySQL dump 无法恢复原件。因此本次切换没有删除旧容器，而是：

1. 停止旧容器；
2. 重命名为 `icg-app-pre-764f8f1-20261204080451` 保留现场；
3. 在停机状态把 blob 拷贝到宿主机 `/var/lib/icg/blobs`；
4. 校验每个文件内容的 SHA-256 与文件名摘要一致；
5. 新容器以 bind mount 使用同一目录。

## 部署运行方式

新容器保留现有现场语义：

- 单容器、单 uvicorn worker；
- `--restart unless-stopped`；
- `--env-file /root/icg-app/.env`；
- `seccomp=unconfined`、`label=disable` 与旧容器一致；
- 端口仍绑定 `0.0.0.0:8710:8710`，未借本次部署改变用户访问入口；
- 镜像 `icg-app:764f8f1`；
- 不写入或提交任何密钥。

数据库迁移先用一次性容器执行 `python -m alembic -c alembic.ini upgrade head`，确认成功后再切换长期容器。长期容器入口也会执行同一迁移命令；Alembic 对已达 head 的库会无操作。

## 回滚边界修正

2026-12-07 PR #67 复核发现，早期验证记录里的“把旧容器改回 `icg-app` 并启动”不能作为现行回滚方案：该旧容器是在启用 bind mount 之前创建的，直接重启仍只读自己的可写层，无法看到切换后新上传的 blob 文件。二次复核又确认 `icg-app:b5debf2` 只识别到 Alembic `0014`，在已升 `0015_project_hotpath_indexes` 的库上直接走默认入口会因找不到 `0015` 而退出。现行口径已经写入 `deploy/README.md` 与验证记录：禁止直接启动未挂载同一宿主 blob 目录的旧容器；必须先解析真实 `$BLOB_HOST_DIR`，在已迁移数据库副本上预验回滚启动和文件下载，再用旧版镜像新建回滚容器，完整复用宿主挂载、环境变量、网络与端口配置。针对已代码核验向后兼容的 `0015`，回滚命令通过 `--entrypoint /bin/sh` 保留生产环境变量校验但跳过旧镜像 Alembic；该例外不能推广到未来迁移。

这也解释了为什么首次启用宿主挂载必须是显式迁移，而不是普通重建：先停止写入并停止旧容器但保留现场，从旧容器可写层复制 blob 到真实宿主目录并核对数量与摘要，再启动使用同一挂载的新容器，最后用升级前上传的历史文件验证下载。`docker rename` 不清除 Compose 项目标签；原本由 Compose 管理的实例必须换用并持久化不同的 `COMPOSE_PROJECT_NAME` 启动验证实例，确保历史文件下载验证完成前旧容器不被 Compose 删除。当前独立容器交接 Compose 也必须先核对这些挂载、环境变量和端口事实，停止并保留原容器释放 8710 后，才能启动 Compose 托管实例。

## 2026-12-07 运行态固化

这次收口处理的是上线后“服务器上已改、仓库里不可复现”的运维漂移，不改变业务代码和 API：

1. `deploy/ragflow-ingestors.compose.yml` 只作为 RAGFlow 服务器上游 Compose 的覆盖文件使用。它保留 rc2 上游默认 `--enable-adminserver`、`--init-superuser` 启动参数，并追加 `--ingestors=3`。`--ingestors` 是 RAGFlow rc2 `docker/entrypoint.sh` 原生支持的参数，不是本项目私改。
2. `deploy/Dockerfile` 在 web 构建阶段设置 `NODE_OPTIONS=--max-old-space-size=4096`。该值只是 Node 堆上限，不会预占 4GiB 内存；`pnpm build` 仍执行标准压缩构建，未把应急期间的未压缩前端产物固化为正式方案。
3. `deploy/README.md` 明确存量知识库 `parser_config` 的一次性同步顺序。真正执行同步依赖应用镜像包含 parser_config 快照同步修复；本 ISSUE-072 分支不抢跑实现 ISSUE-075 业务代码，只把运维前提、备份、核验和阻断口径固化下来。
4. 同一文档明确后续发布必须从审查后的 Git 提交完整重建标准镜像，不再向基础镜像复制单个 `.py`、`.js` 或 `dist` 文件制作叠加补丁镜像。

## 验证与限制

`docker compose config --quiet` 已用合成环境变量验证新增 compose 字段语法。`deploy/ragflow-ingestors.compose.yml` 是 override 文件，不能脱离上游 RAGFlow Compose 单独校验服务完整性；本轮用最小合成 base compose 验证 command 合并结果包含 `--ingestors=3`。真实目标机没有使用 compose 切换，而是按现场单容器方式执行；compose 修改是为避免后续按仓库文档部署时再次丢失 blob。PR #67 手册修正只完成文档口径与静态核验，没有在本轮重新执行 blob 迁移、生产回滚或独立容器交接 Compose。未执行产品业务测试，因为本任务没有业务程序变化；部署实证见 [../testing/iss072-main-vm-deployment-2026-12-04.md](../testing/iss072-main-vm-deployment-2026-12-04.md)。
