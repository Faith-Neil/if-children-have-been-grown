# OPS-M0-T05 代码 / 流程说明

## 修改概览

本任务没有修改业务代码、API 契约、前端页面或数据库迁移逻辑；部署目标仍然是未改动的 `origin/main@764f8f1`。本分支只补充运维持久化配置与部署记录：

- `deploy/docker-compose.yml`：新增 `${ICG_BLOB_HOST_DIR:-/var/lib/icg/blobs}` 到 `/opt/icg/backend/bid-core/data/blobs` 的 bind mount。
- `deploy/.env.example`：新增 `ICG_BLOB_HOST_DIR=/var/lib/icg/blobs` 示例。
- `deploy/README.md`：补充 blob 目录创建、权限与备份要求。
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

## 验证与限制

`docker compose config --quiet` 已用合成环境变量验证新增 compose 字段语法。真实目标机没有使用 compose 切换，而是按现场单容器方式执行；compose 修改是为避免后续按仓库文档部署时再次丢失 blob。未执行产品业务测试，因为本任务没有业务程序变化；部署实证见 [../testing/iss072-main-vm-deployment-2026-12-04.md](../testing/iss072-main-vm-deployment-2026-12-04.md)。
