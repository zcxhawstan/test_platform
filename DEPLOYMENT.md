# 测试平台部署指南

本文档覆盖三种部署形态，按推荐程度排序：

| 部署方式 | 适用场景 | 前置依赖 |
|---------|---------|---------|
| [Docker Compose](#方式一docker-compose-部署推荐) | 快速部署、生产环境 | Docker Engine 24+ |
| [WSL 裸机部署](#方式二wsl-裸机部署) | Windows 开发机上的长期运行（版本化发布/回滚） | WSL2 Ubuntu + Python 3.11 |
| [开发模式](#方式三开发模式) | 本地开发调试 | Python 3.11+ / Node 18+ |

---

## 方式一：Docker Compose 部署（推荐）

### 1.1 准备配置

```bash
cp .env.docker.example .env.docker
```

编辑 `.env.docker`，**必须**修改以下两项（占位值会导致无法启动或数据不安全）：

```bash
# 生成 SECRET_KEY
python -c "import secrets; print(secrets.token_urlsafe(50))"

# 生成 ENCRYPTION_KEY（Fernet，用于执行机密码加密存储）
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

其他可调整项：`MYSQL_PASSWORD`、`ADMIN_USERNAME/PASSWORD`（初始管理员）、`WEB_PORT`（对外端口，默认 8000）。

### 1.2 启动

```bash
docker compose --env-file .env.docker up -d --build
```

首次构建约 5-10 分钟。请在 `.env.docker` 中显式设置 `MYSQL_PASSWORD` 与 `MYSQL_ROOT_PASSWORD`。独立 `init` 服务完成等库、迁移和管理员初始化后退出 0，web/worker/beat 等待它成功再启动，不各自执行迁移。

### 1.3 验证

```bash
docker compose ps          # 五个服务全部 Up（mysql/redis 显示 healthy）
curl -X POST http://localhost:8000/api/auth/users/login/ \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}'   # 返回 200 + token
```

浏览器访问 `http://localhost:8000` 直接进入前端（Django 托管构建产物，无需单独起前端）。

### 1.4 服务架构

| 服务 | 说明 |
|------|------|
| web | gunicorn × 3 workers，对外 8000 |
| worker | celery worker（异步任务执行） |
| beat | celery beat（定时任务调度） |
| mysql | MySQL 8.4，数据持久化于 `mysql_data` 卷 |
| redis | Redis 7，缓存/分布式锁/消息队列 |

### 1.5 常用运维命令

```bash
docker compose logs -f web        # 看服务日志
docker compose restart web        # 重启单个服务
docker compose down               # 停止（保留数据）
docker compose down -v            # 停止并清空数据（危险）
```

### 1.6 注意事项

- **`.env.docker` 不入库**（已 gitignore），密钥丢失 = 已存的执行机密码无法解密
- 远程执行机场景：SSH 出口在 worker 容器内，执行机需允许来自容器网络的连接
- 端口冲突：宿主机 8000 被占用时改 `.env.docker` 的 `WEB_PORT`

---

## 方式二：WSL 裸机部署

适用于 Windows 开发机，用 `scripts/release_wsl.sh` 做版本化发布/回滚、`scripts/wsl_deploy.sh` 做日常启停（实测环境：WSL2 Ubuntu）。

### 2.0 目录与职责

| 路径 | 说明 | 可配置环境变量 |
|------|------|---------------|
| `scripts/wsl_deploy.sh` | 应用层启停（gunicorn/celery），**不负责启动 MySQL/Redis** | `TP_APP_DIR` `TP_VENV_DIR` `TP_STATE_DIR` `TP_PORT` |
| `scripts/release_wsl.sh` | 发布/回滚/状态/停止 | `TP_APP_DIR` `TP_VENV_DIR` `TP_STATE_DIR` `TP_PORT` |
| `$TP_APP_DIR/releases/<sha>/` | 每个版本一个独立代码目录（含 `.env`/`media` 符号链接到 shared） | |
| `$TP_VENV_DIR/<sha>/` | 每个版本一个独立 venv | |
| `$TP_APP_DIR/shared/` | 共享 `.env` 与 `media/`，全版本共用 | |
| `$TP_APP_DIR/backups/` | migrate 前的数据库备份（权限 600） | |
| `$TP_STATE_DIR/` | 部署锁、pidfile、current 指针、日志 | |

`MySQL`/`Redis` 是独立系统服务，由管理员自行维护（WSL 无 systemd 时 `sudo service mysql start` 等），脚本不越权代管。

### 2.1 发布包契约（CI 产出）

发布命令输入的是**已经过 CI 校验 SHA 的发布包目录**，结构：

```
ARTIFACT_DIR/
  release.json                    # {"sha": "<40位十六进制>", "archive": "test_platform-<sha>.tar.gz"}
  SHA256SUMS                      # sha256sum 格式，必须覆盖归档与 release.json
  test_platform-<sha>.tar.gz      # 归档内容 = 项目根（manage.py、Django/、各 app、requirements.txt、frontend/dist）
```

调用参数：

```bash
TP_SCHEMA_COMPATIBLE=1 bash scripts/release_wsl.sh deploy <ARTIFACT_DIR> <SHA>   # 先确认迁移与旧代码兼容
TP_SCHEMA_COMPATIBLE=1 bash scripts/release_wsl.sh rollback <SHA>               # 回滚到已通过健康检查的版本
scripts/release_wsl.sh status
scripts/release_wsl.sh stop
```

回滚额外条件：目标版本必须曾经通过健康检查（有 `.deployed` 标记）；必须设置 `TP_SCHEMA_COMPATIBLE=1` 明确确认旧代码兼容当前数据库，并通过目标版本 `migrate --check`。该检查本身不证明 schema 向后兼容。回滚不执行迁移，不自动恢复业务库。发布健康检查失败时，只有设置此兼容确认且存在旧版本，才自动切回旧代码；否则明确失败供人工处理。

### 2.2 发布流程（deploy 命令自动执行）

1. 校验发布包：`release.json.sha` 与入参 SHA 一致、SHA256SUMS 全量校验通过
2. 安全解压到 `releases/<sha>/`（拒绝 `../` 逃逸、符号链接、设备文件成员）
3. 共享 `.env`/`media` 以符号链接接入版本目录（首次发布自动复制项目根 `.env` 到 shared）
4. 创建独立 venv 并安装依赖（任一步失败即非 0 退出，**不影响运行中的服务**）
5. `mysqldump` 备份数据库到 `backups/`（权限 600，密码只经环境变量传递，不落日志）
6. 检查 `ExecutionHistory` 无 `running` 记录，存在则拒绝切换
7. 单次 `migrate` + `collectstatic`
8. 停旧服务（精确 PID + 工作目录归属校验，绝不做模糊 pkill）→ 启新服务
9. 健康门禁：`GET /health/ready/` 必须精确 200，celery worker `inspect ping` 必须通过；任一不过则非 0 退出

首次部署防护：从未托管过且目标端口已被外来进程监听时，拒绝自动接管并打印手工迁移步骤（在旧目录内 kill 精确 PID、确认端口释放后重试）。

并发防护：deploy/rollback 全程持有 `flock`（`$TP_STATE_DIR/deploy.lock`），并发发布会立即失败。

### 2.3 日常启停（单版本模式，非发布流）

```bash
wsl -d Ubuntu -- bash <项目根>/scripts/wsl_deploy.sh start    # 只拉应用层，不碰 MySQL/Redis
wsl -d Ubuntu -- bash <项目根>/scripts/wsl_deploy.sh status   # 各进程 + /health/ready/
wsl -d Ubuntu -- bash <项目根>/scripts/wsl_deploy.sh restart
wsl -d Ubuntu -- bash <项目根>/scripts/wsl_deploy.sh stop     # 只停应用层，MySQL/Redis 保持运行
```

`wsl_deploy.sh` 停止仅针对 pidfile 中且工作目录归属正确的进程；PID 与目录不符时拒绝停止并要求人工核查。健康探测使用 `GET /health/ready/`（精确 200），不再打登录接口。

### 2.4 已知限制

WSL 无 systemd：MySQL/Redis 启停由管理员手工完成；应用层无开机自启，需 WSL 重启后手动 start。

### 2.5 GitHub CI/CD 接入

- `Platform CI` 在 PR/main push 上运行隔离后端、前端、浏览器和容器验证；只有成功 main push 才产出 `platform-<SHA>` 发布包。
- `Publish platform image` 对应成功 main CI 构建 GHCR 的 `sha-<SHA>` 标签，仓库需允许 GITHUB_TOKEN 写 packages。
- 在 WSL 使用非 root 专用账号注册 GitHub self-hosted runner，标签 `test-platform-wsl`；不要把该 runner 用于 PR 作业。仓库目前为公开仓库，应使用专用机器/账号并保护 workflow 修改。
- 在 GitHub 创建 `wsl-production` environment，限制 main、配置人工审批。配置变量 `TP_RELEASE_ROOT`（绝对路径）及可选 `TP_SHARED_DIR`。先在 shared 中准备受限权限 `.env` 和原媒体数据；runner 不需要数据库密码写入 GitHub secrets。
- Actions 中手动运行 `Deploy platform to WSL`，输入已成功 main CI 的 run ID，并在人工核实迁移兼容性后勾选 `schema_compatible`。准备作业核实工作流来源、事件、仓库、SHA 和产物；部署作业受 concurrency 与 flock 双重互斥。
- 当前提交尚未上传/执行这些工作流；runner 注册、environment 配置和首次接管现有8000实例需单独完成。WSL 必须保持运行，停机期间 runner 不会发布。
- 本轮发布脚本采用短维护窗口，非零停机方案。迁移前仍需确认新旧 schema 兼容性并规划写入暂停，不能把存在备份当成迁移可任意回退。

---

## 方式三：开发模式

```bash
# 后端（Windows 本地）
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 0.0.0.0:8000

# Celery（Windows 需 --pool=solo）
python -m celery -A Django worker --loglevel=info --pool=solo

# 前端 dev server（API 自动代理到 8000）
cd frontend && npm install && npm run dev   # http://localhost:5173
```

开发模式默认 sqlite（`db.sqlite3`），无需 MySQL/Redis 即可起 Web（异步任务除外）。

---

## 环境变量说明

### 核心配置（.env / .env.docker 通用）

| 变量 | 必填 | 说明 |
|------|------|------|
| `SECRET_KEY` | 生产必填 | Django 密钥，生产（DEBUG=False）缺失直接拒绝启动 |
| `DEBUG` | 建议 False | 生产必须 False |
| `ALLOWED_HOSTS` | 生产必填 | 域名/IP 列表，禁止 `*` |
| `CORS_ALLOWED_ORIGINS` | 生产必填 | 前端来源白名单，逗号分隔 |
| `ENCRYPTION_KEY` | 必填 | Fernet 密钥，加密执行机密码等敏感字段 |
| `ADMIN_USERNAME/PASSWORD/EMAIL` | 可选 | 初始管理员（幂等创建） |

### 数据库与 Redis

| 变量 | 说明 |
|------|------|
| `DB_ENGINE` | `django.db.backends.mysql` 启用 MySQL；不设则用 sqlite |
| `DB_NAME/DB_USER/DB_PASSWORD/DB_HOST/DB_PORT` | MySQL 连接信息 |
| `REDIS_HOST/PORT/PASSWORD` | Redis 连接（容器内 compose 自动注入主机名） |

### Redis 库分配（资源隔离）

| 库编号 | 用途 |
|--------|------|
| 0 | Django 缓存 + 任务分布式锁（`automation:task_lock:*`） |
| 1 | Celery 消息代理（Broker） |
| 2 | Celery 结果后端（Result Backend） |

---

## 故障排查

| 现象 | 排查 |
|------|------|
| web 容器反复重启 | `docker compose logs web` 看初始化报错；多为数据库未就绪或 SECRET_KEY 缺失 |
| 登录 401/400 | ADMIN_PASSWORD 未按 .env.docker 设置的值；或重新 up 后管理员已存在但密码变了 |
| 任务一直排队不执行 | worker 未就绪；`docker compose logs worker` 确认 celery ready；Redis 不可达时任务拒绝执行（fail-closed 设计） |
| 前端空白页 | 确认镜像构建包含 frontend/dist（多阶段构建产物）；Ctrl+F5 强刷 |
| 端口冲突 | 改 `WEB_PORT`；WSL 裸机部署与容器部署共用 8000，二选一 |
| mysqlclient 编译失败 | 缺 `default-libmysqlclient-dev pkg-config gcc`（镜像内已处理，裸机部署需自装） |
