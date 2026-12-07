# 三机内网部署底座

目标架构：MySQL 服务器、RAGFlow 服务器、应用服务器分离。应用容器只连内网服务；不引入 Redis，固定单 worker + 应用内线程池。

## 1. MySQL 服务器

1. 安装 MySQL 8，创建 utf8mb4 数据库与账号：

```sql
CREATE DATABASE icg CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'icg'@'%' IDENTIFIED BY '替换为应用密码';
GRANT ALL PRIVILEGES ON icg.* TO 'icg'@'%';
FLUSH PRIVILEGES;
```

2. 放行应用服务器到 3306；不要把 3306 暴露到公网。

## 2. RAGFlow 服务器

1. 部署内网 RAGFlow 1.0，并配置本地 embedding / chat 模型。
2. 创建 API Key，确认应用服务器可访问：`curl http://RAGFLOW_HOST:9380/api/v1/models`（按实例认证方式带 Bearer Key）。
3. 首次启动产品后，用公司管理员进入知识库管控，执行四库初始化/部署管道。自检清单：
   - `history`、`materials` 及资料子库数据集均带 `${company_id}::` 命名空间；
   - 管道绑定成功且 embedding 模型为内网模型；
   - 上传一份合成 `.doc` 后能转成 PDF 并完成解析；
   - 检索测试只召回本公司数据。

## 2.1 RAGFlow 密钥轮换与实例切换操作顺序

**同一 RAGFlow 实例轮换 API Key**（数据集与索引全部保留，无需重建）：

1. 在 RAGFlow 服务端签发新 Key；
2. 平台管理员在产品中更新 RAGFlow 连接配置：只改 `api_key`，`base_url` 保持不变——此时允许沿用既有配置语义，新密钥加密落盘；
3. 用连通性测试验证新 Key 生效后，再在 RAGFlow 服务端吊销旧 Key。

**切换到另一套 RAGFlow 实例**（`base_url` 变更，旧实例上的数据集、文档与解析索引在新实例上都不存在）：

1. 先准备好新实例并按第 2 节完成 embedding/聊天模型配置；
2. 平台管理员更新连接配置：`base_url` 变更时**必须显式传入新实例的 API Key**（或显式清空旧密钥），系统拒绝携带旧密钥指向新地址——防止把密钥泄露给错误的服务端；
3. 切换后公司知识库必须执行**重建/迁移**：在知识库管控中对四库执行初始化与重建，历史标书与资料会按当前脱敏流水重新上传、转换与解析；重建完成前检索质量下降属预期，不要并行双写两个实例；
4. 验证新实例检索只召回本公司 `${company_id}::` 命名空间数据后，再下线旧实例。

## 3. 应用服务器

1. 安装 Docker 与 Docker Compose 插件。
2. 拉取仓库，进入 `deploy/`：`cp .env.example .env`，填写 MySQL、RAGFlow 与首次管理员密码；创建 `ICG_BLOB_HOST_DIR`（默认 `/var/lib/icg/blobs`）并 `chmod 700`，该目录保存上传原件、附件和导出快照，必须随业务库一起备份。
3. 全新部署、已完成 blob 挂载迁移，或已经由 Compose 托管的实例，构建并启动：`docker compose --env-file .env up -d --build`；旧版无挂载容器必须先按下方迁移步骤执行。
4. 容器启动命令会先执行 `python -m alembic -c alembic.ini upgrade head`，再以 `--workers 1` 启动 uvicorn。
5. 健康检查：`curl http://127.0.0.1:8710/health`；`persistent` 必须为 `true`。注意健康端点是 `/health`，`/api/v1` 下没有健康路由；compose 健康检查会同时断言 `persistent`，内存态一律视为 unhealthy。

**首次启用宿主 blob 挂载的迁移**：只适用于旧版容器仍把 `/opt/icg/backend/bid-core/data/blobs` 写在容器可写层的升级现场；全新部署或已经确认使用同一宿主挂载的环境跳过。不要把“创建空宿主目录后直接重建”当成迁移。

1. 选择维护窗口，暂停上传、附件、导出和知识库摄入等会写 blob 的操作，并在变更前完成 MySQL 备份；若宿主机已有 blob 目录也一并备份。停机前必须先从实际 Compose 配置解析真实宿主挂载路径，禁止写死 `/var/lib/icg/blobs`：

```bash
DEPLOY_DIR=/path/to/repo/deploy   # 按现场仓库实际位置修改
BLOB_HOST_DIR="$(docker compose --env-file "$DEPLOY_DIR/.env" -f "$DEPLOY_DIR/docker-compose.yml" config | awk '$1=="source:" {src=$2} $1=="target:" && $2=="/opt/icg/backend/bid-core/data/blobs" {print src; exit}')"
test -n "$BLOB_HOST_DIR" || { echo 'cannot resolve blob bind source from compose config' >&2; exit 1; }
printf 'blob host dir: %s\n' "$BLOB_HOST_DIR"
```

后续建目录、复制、哈希核对、启动核对与回滚模板必须统一使用这个 `$BLOB_HOST_DIR`。如果解析结果不是预期路径，先修正 `.env` 或 Compose 覆盖配置，不得继续迁移。

2. 旧容器仍在运行时先生成迁移前清单；如果旧容器内该目录不存在，说明没有可迁移 blob，可只创建空宿主目录后继续：

```bash
OLD_CONTAINER=icg-app   # 按现场改为旧容器名
docker exec "$OLD_CONTAINER" sh -lc 'cd /opt/icg/backend/bid-core/data/blobs && find . -type f | sort | xargs -r sha256sum' > /root/icg-blob-inventory.before
wc -l /root/icg-blob-inventory.before
```

3. 停止写入并停止旧容器；**先保留旧容器，不要删除**：

```bash
PRESERVED_CONTAINER="${OLD_CONTAINER}-pre-blob-mount-$(date +%Y%m%d%H%M%S)"
docker stop "$OLD_CONTAINER"
docker rename "$OLD_CONTAINER" "$PRESERVED_CONTAINER"
```

`docker rename` 只改容器名，**不会修改 Compose 项目标签**。如果旧实例原本已由 Compose 托管，它仍属于旧 Compose 项目；同一 project/service 再次 `up` 仍可能 recreate/remove 它。因此验证实例必须使用不同的 `COMPOSE_PROJECT_NAME`，并把它持久化写入该实例使用的 `.env` / 运行配置。示例使用 `icg-prod`，现场必须确认它与旧项目名不同：

```bash
COMPOSE_PROJECT_NAME=icg-prod
cd "$DEPLOY_DIR"
if grep -q '^COMPOSE_PROJECT_NAME=' .env; then sed -i "s/^COMPOSE_PROJECT_NAME=.*/COMPOSE_PROJECT_NAME=$COMPOSE_PROJECT_NAME/" .env; else printf '\nCOMPOSE_PROJECT_NAME=%s\n' "$COMPOSE_PROJECT_NAME" >> .env; fi
unset COMPOSE_PROJECT_NAME
docker compose --env-file .env config | sed -n '1s/^name: //p'
```

最后一行必须输出 `icg-prod`（或现场选择的唯一项目名）。历史文件下载验证完成前，不得用旧项目名执行 `up`，不得删除旧容器；后续发布、健康检查、回滚和交接复核都必须沿用同一个 `COMPOSE_PROJECT_NAME`。

4. 从旧容器可写层复制既有业务文件到真实宿主挂载目录，并核对文件数量与哈希清单。下面的 `diff` 已做全量逐文件 SHA-256 核对；若现场因文件体量改用抽样，最低要求是全量计数一致 + 抽样哈希/摘要一致，并在变更记录中写明抽样清单：

```bash
mkdir -p "$BLOB_HOST_DIR"
chmod 700 "$BLOB_HOST_DIR"
docker cp "$PRESERVED_CONTAINER":/opt/icg/backend/bid-core/data/blobs/. "$BLOB_HOST_DIR"/
(cd "$BLOB_HOST_DIR" && find . -type f | sort | xargs -r sha256sum) > /root/icg-blob-inventory.after
diff /root/icg-blob-inventory.before /root/icg-blob-inventory.after
```

`diff` 无输出才表示文件数量和逐文件内容摘要全部一致；不一致时停止切换，保留旧容器和两份清单排查。

5. 使用上一步持久化的项目名启动挂载同一 `$BLOB_HOST_DIR` 的新实例：

```bash
cd "$DEPLOY_DIR"
docker compose --env-file .env up -d icg
docker compose --env-file .env ps
```

确认 `/health` 通过后，用一份**升级前已经上传**的历史文件验证下载正常；只有该下载验证通过后，才允许按保留策略清理旧容器。清理前仍需确认 MySQL 与 `$BLOB_HOST_DIR` 都在有效备份覆盖范围内。

## 3.1 端口暴露安全默认（反向代理 HTTPS）

`docker-compose.yml` 默认把应用端口绑定在 `127.0.0.1:8710`：容器明文 HTTP 只监听回环地址，不暴露到任何网卡，登录接口与 Access Token 不会以明文形式出现在局域网/公网链路上。

对外提供访问时，必须在宿主机用反向代理以 HTTPS 终止后转发到回环端口，推荐 Nginx 最小示例：

```nginx
server {
    listen 443 ssl;
    server_name bid.example.internal;

    ssl_certificate     /etc/nginx/certs/bid.example.internal.crt;
    ssl_certificate_key /etc/nginx/certs/bid.example.internal.key;

    location / {
        proxy_pass http://127.0.0.1:8710;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 300s;
        client_max_body_size 100m;
    }
}
```

要点：

- 代理与应用同机，转发目标固定 `127.0.0.1:8710`，不要指向容器网桥地址；
- 生成接口流式响应耗时较长，`proxy_read_timeout` 不小于 300s，上传招标文件需要放宽 `client_max_body_size`；
- 严禁为了省事把 `ICG_BIND_HOST` 改为 `0.0.0.0` 直接对外暴露明文 HTTP；仅在内网调试且确无代理时，才可在 `.env` 显式设置 `ICG_BIND_HOST` 放开绑定，并在结束后立即收回；
- MySQL 3306 与 RAGFlow 端口同样只允许内网服务器间互通，不暴露公网。

## 4. LibreOffice 转换探针

镜像已安装 `libreoffice-writer` 与 `fonts-noto-cjk`。在应用服务器执行：

```bash
docker compose exec icg sh -lc 'which soffice && fc-list :lang=zh | head -3'
docker compose exec icg sh -lc 'mkdir -p /tmp/lo-probe && printf test > /tmp/lo-probe/a.doc && soffice --headless --convert-to pdf --outdir /tmp/lo-probe /tmp/lo-probe/a.doc && test -s /tmp/lo-probe/a.pdf'
```

第一条必须输出 soffice 路径和中文字体；第二条必须生成非空 `a.pdf`。失败时不要上线四库 Word 上传。

## 5. 上线后运行态固化

### 5.1 RAGFlow ingestor 并发

RAGFlow v1.0.0-rc2 的入口参数是 `--ingestors=<num>`。当前 4 核 RAGFlow 服务器按 3 个 ingestor 运行：最多 3 个摄入任务并行，其余文件排队；该设置不承诺单文件线性提速，关键词/元数据抽取与 embedding 仍可能成为主要耗时。不要把它与应用容器的 `ICG_SECTION_CONCURRENCY` 混为一谈。

仓库提供覆盖文件 `deploy/ragflow-ingestors.compose.yml`。在 RAGFlow 服务器的上游 `ragflow/docker` 部署目录执行：

```bash
cp /path/to/icg/deploy/ragflow-ingestors.compose.yml ./docker-compose.ingestors.yml
docker compose --env-file .env -f docker-compose.yml -f docker-compose.ingestors.yml config --services
docker compose --env-file .env -f docker-compose.yml -f docker-compose.ingestors.yml config | grep -n -- '--ingestors=3'
docker compose --env-file .env -f docker-compose.yml -f docker-compose.ingestors.yml up -d ragflow-cpu
```

上线后检查：

```bash
docker compose --env-file .env -f docker-compose.yml -f docker-compose.ingestors.yml exec ragflow-cpu sh -lc "ps -eo args | grep '[r]agflow_server --ingestor' | wc -l"
docker compose --env-file .env -f docker-compose.yml -f docker-compose.ingestors.yml logs --since 10m ragflow-cpu 2>&1 | grep 'Starting 3 ingestor worker(s)' | tail -1
```

第一条进程计数命令必须输出 `3`。如果上游服务名不是 `ragflow-cpu`，先用 `config --services` 核对并替换命令中的服务名。覆盖文件保留了 rc2 上游默认启动参数 `--enable-adminserver` 与 `--init-superuser`，只追加 `--ingestors=3`；升级 RAGFlow 时应先对照同版本上游 `docker-compose.yml`，不要盲用旧覆盖。若 MySQL、Infinity 或模型服务已经饱和，不得继续上调 ingestor 数量。

### 5.2 前端标准构建内存参数

`deploy/Dockerfile` 的前端构建阶段固定设置 `NODE_OPTIONS=--max-old-space-size=4096`，同时保留标准 `pnpm build` 压缩产物。该参数只是防止 Vite/Rolldown 在容器构建时受 Node 默认堆上限影响，不改变前端功能或压缩策略；不得把“关闭压缩 / 未压缩构建”当成正式方案。

标准重建命令（仅适用于**已经由 Compose 托管**的实例）：

```bash
cd deploy
docker compose --env-file .env build --no-cache icg
docker compose --env-file .env up -d icg
```

日常小幅迭代可使用 `docker compose --env-file .env up -d --build` 复用缓存，但发布候选或构建依赖变化后必须使用上面的 `--no-cache` 标准重建。若构建仍因内存失败，应检查 Docker 可用内存、Node/pnpm 版本和依赖变化，不得通过复制单个前端 `dist` 文件制作补丁镜像。

**现有独立容器一次性交接给 Compose**：当前生产实例如果仍是独立 `docker run` 容器并已经占用 8710 端口，Compose 不会接管或替换它，直接执行 `up -d` 只会制造端口冲突。必须先完成一次性交接：

1. 若该独立容器还没有使用宿主 blob 挂载，先按第 3 节“首次启用宿主 blob 挂载的迁移”完成迁移；不得跳到本流程直接启动空目录实例。
2. 在不外发、不提交密钥的前提下，核对现有容器的 `docker inspect` 结果：环境变量、网络、宿主挂载目录、端口绑定、restart 与安全选项。`deploy/.env` 必须与这些运行事实一致，尤其核对 `ICG_BLOB_HOST_DIR`、MySQL/RAGFlow 配置与 `ICG_BIND_HOST`。当前现场若用户入口是 `http://192.168.35.17:8710/`，就不能在未评估暴露风险时静默改成只绑 `127.0.0.1`。
3. 为缩短停机时间，先执行 `cd deploy && docker compose --env-file .env build --no-cache icg` 完成新镜像构建。
4. 停止并保留原独立容器以释放 8710 端口，不删除：

```bash
docker stop icg-app
docker rename icg-app "icg-app-pre-compose-$(date +%Y%m%d%H%M%S)"
cd deploy
docker compose --env-file .env up -d icg
```

5. 复核 `/health` 返回 `status=ok` 且 `persistent=true`：绑定回环或 `0.0.0.0` 时可执行 `curl http://127.0.0.1:8710/health`；若绑定到具体内网网卡，应改查实际绑定地址。随后核对 `docker compose ps`、宿主机端口绑定与实际用户入口。若现场继续使用明文内网直连，应确认绑定地址与用户访问地址一致；若已切到反向代理，应同时验证 HTTPS 入口。
6. 只有健康、端口和用户入口都复核通过后，才把后续所有发布统一切换为上面的标准 Compose 命令；保留原独立容器作为一次交接的回滚证据，验证完成前不得清理。

### 5.3 存量知识库 parser_config 一次性同步

适用范围：RAGFlow rc2 的 pipeline 画布已更新，但数据集和既有文档仍保留旧 `parser_config` 快照，导致新上传文档继续按旧抽取模型或旧参数执行。该操作只同步解析配置快照；不会重建数据集，也不会重算已有 chunk。

前提与顺序：

1. 应用镜像必须已经包含 parser_config 快照同步修复；如果当前镜像没有该修复，不要指望“部署 / 升级四库”能修复存量快照。
2. 操作前暂停知识库上传与重新解析，备份 ICG 业务库和 RAGFlow 元数据数据库。
3. 公司管理员进入产品的知识库设置与摄入流程页面，确认摄入抽取模型后保存，再执行“部署 / 升级四库”。后端应统一写入 pipeline 画布、数据集 `parser_config` 和既有文档 `parser_config`；不要绕开产品在 RAGFlow 前端手工改画布，否则下一次产品侧部署会覆盖手工状态。
4. 核验每个已启用数据集的 pipeline 抽取模型、数据集快照和抽样文档快照一致，再用一个合成 Word 文件做端到端摄入验证。
5. 既有文档只更新后续解析配置，不会自动补齐旧 chunk 的关键词或 metadata；确需补齐时，在模型服务容量确认后逐个或小批量重新解析。
6. 任一步不一致都视为发布阻断，先停止继续上传并保留现场；不要直接把手工 SQL 修改当成常规操作。

### 5.4 标准镜像发布纪律

`icg-app:d528ad0`、`icg-app:210af01`、`icg-app:refresh-ui` 这类补丁镜像只是上线应急现场，不能成为后续发布方式。后续应用发布必须：

1. 从已审查的 Git 提交构建完整标准镜像；
2. 使用本文件第 5.2 节命令重建；
3. 记录镜像标签、来源提交、SHA-256、健康检查和回滚镜像；
4. 不再通过向基础镜像复制单个 `.py`、`.js` 或 `dist` 文件制造新的补丁镜像。

应急补丁镜像可以保留作回滚证据，但不得继续叠加补丁。

### 5.5 应用回滚与 blob 一致性

**禁止**在切换到持久化挂载后，通过直接 `docker start` 一个未挂载同一宿主 blob 目录的旧容器来回滚。旧容器可写层不会自动出现新版运行期间上传的原件、附件或导出快照；即使 MySQL 记录可见，下载也会因磁盘缺文件而失败。

还必须先处理 Alembic 版本差：`deploy/entrypoint.sh` 默认会执行 `python -m alembic -c alembic.ini upgrade head`。`icg-app:b5debf2` 只识别到 `0014_chapter_version_meta`，而当前数据库已在 `0015_project_hotpath_indexes`；直接走默认入口会因为旧镜像找不到 `0015` 而退出。`0015` 只新增 `demo_project.last_accessed_at`、`demo_project.status` 和索引，代码核验确认旧版应用可以忽略这些新增列；因此对它允许使用下面的**受控跳过迁移启动命令**。该命令仍保留生产启动必需的环境校验，但不执行旧镜像的 Alembic。未来新增迁移不能自动套用本命令，必须重新做向后兼容核验。

正确回滚顺序：

1. **停止现容器前先核验回滚路径**。在停写窗口外先准备一份已迁移数据库副本（例如按现有备份恢复流程还原到唯一命名的 `icg_rollback_verify_<timestamp>`，不要使用生产库），再按第 3 节命令重新解析真实 `$BLOB_HOST_DIR`。用未占用端口启动验证容器，并将 blob 目录只读挂载：

```bash
HOST_BIND=127.0.0.1
APP_NETWORK=bridge
OLD_IMAGE=icg-app:b5debf2
VERIFY_DATABASE_URL='mysql+pymysql://user:password@mysql-host:3306/icg_rollback_verify_timestamp?charset=utf8mb4'
docker run -d --name icg-app-rollback-verify --restart no --network "$APP_NETWORK" --env-file /root/icg-app/.env -e ICG_DATABASE_URL="$VERIFY_DATABASE_URL" -v "$BLOB_HOST_DIR:/opt/icg/backend/bid-core/data/blobs:ro" -p "${HOST_BIND}:18710:8710" --entrypoint /bin/sh "$OLD_IMAGE" -c 'set -eu; test -n "${ICG_DATABASE_URL:-}" || { echo "ICG_DATABASE_URL is required" >&2; exit 1; }; test "${ICG_REQUIRE_MYSQL:-}" = "1" || { echo "ICG_REQUIRE_MYSQL=1 is required" >&2; exit 1; }; if [ "${ICG_ENV:-}" = "production" ]; then test -n "${ICG_SECRET_KEY:-}" || { echo "ICG_SECRET_KEY is required" >&2; exit 1; }; test -n "${ICG_ADMIN_INITIAL_PASSWORD:-}" || { echo "ICG_ADMIN_INITIAL_PASSWORD is required" >&2; exit 1; }; fi; exec python -m uvicorn icg_demo.main:app --app-dir /opt/icg/backend/bid-core --host 0.0.0.0 --port 8710 --workers 1'
```

`--restart no` 若被当前 Docker 拒绝，可省略该参数；关键是验证容器不得替换生产容器。验证 `/health` 为 `status=ok` 且 `persistent=true` 后，再登录该验证实例，确认一份新版上线后上传的文件仍可下载。两项任一失败都不得回滚。验证结束后删除验证容器并清理数据库副本。

2. 只有上一步在已迁移数据库副本上验证通过，才停止并保留当前问题容器，记录镜像标签、启动时间与失败现场。

3. 用旧版镜像**新建**正式回滚容器，完整复用当前宿主 blob 挂载目录、环境变量、网络、端口绑定、restart 与安全配置。参考当前容器的 `docker inspect` 结果逐项核对；核对密钥时不要复制到工单或日志。命令如下，实际绑定地址、网络和安全选项必须以现场配置为准；若当前容器使用自定义网络、固定 IP、额外 `security-opt` 或宿主级代理例外，也必须逐项补齐：

```bash
docker run -d --name icg-app-rollback --restart unless-stopped --network "$APP_NETWORK" --env-file /root/icg-app/.env -v "$BLOB_HOST_DIR:/opt/icg/backend/bid-core/data/blobs" -p "${HOST_BIND}:8710:8710" --entrypoint /bin/sh "$OLD_IMAGE" -c 'set -eu; test -n "${ICG_DATABASE_URL:-}" || { echo "ICG_DATABASE_URL is required" >&2; exit 1; }; test "${ICG_REQUIRE_MYSQL:-}" = "1" || { echo "ICG_REQUIRE_MYSQL=1 is required" >&2; exit 1; }; if [ "${ICG_ENV:-}" = "production" ]; then test -n "${ICG_SECRET_KEY:-}" || { echo "ICG_SECRET_KEY is required" >&2; exit 1; }; test -n "${ICG_ADMIN_INITIAL_PASSWORD:-}" || { echo "ICG_ADMIN_INITIAL_PASSWORD is required" >&2; exit 1; }; fi; exec python -m uvicorn icg_demo.main:app --app-dir /opt/icg/backend/bid-core --host 0.0.0.0 --port 8710 --workers 1'
```

4. 如果旧镜像没有读取 `ICG_BLOB_DIR` 的能力，也必须把 `$BLOB_HOST_DIR` 挂到旧镜像实际读取的 `/opt/icg/backend/bid-core/data/blobs` 路径；不能完成同一挂载时不得回滚，应先保留现场并按备份恢复流程处理。
5. 启动回滚容器后先查 `/health` 与 `persistent=true`，再选取**新版上线后上传**的一份附件或文件验证下载正常。只有该验证通过，才能向用户宣布回滚完成；验证不通过时立即恢复现场并升级处理，不得删除任何容器或宿主目录。
6. 不建议用 `alembic downgrade` 作为默认回滚：`0015` 的 downgrade 会删除 `status`、`last_accessed_at` 和索引，可能丢失升级后写入的列表状态。只有在停写、备份完整且明确接受该数据取舍时，才可在新版容器内执行安全降级；更稳妥的长期做法是预先构建一个“旧应用代码 + 可识别当前迁移脚本”的审查后回滚镜像。

## 6. 运维边界

- 单 worker 是有意约束；不要调大 `--workers`。
- `ICG_SECTION_CONCURRENCY` 默认 2，只在内网模型压力验证后调整，范围 1~4。
- 内网 HTTP 客户端固定 `trust_env=False`；不要在宿主机用代理变量旁路该边界。
- `.env`、真实客户文件、运行日志和凭据不得提交仓库。
- `ICG_BLOB_HOST_DIR` 是业务数据持久目录；更换容器或重装应用前必须保留该目录，禁止只备份 MySQL。
