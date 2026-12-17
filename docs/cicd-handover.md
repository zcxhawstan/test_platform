# 本轮 CI/CD 接入前检查

本地代码与脚本已准备，真实部署尚未执行。详细实现和限制见 `DEPLOYMENT.md`、评审结论见 `docs/platform-review.md`。

1. 提交并推送本轮变更后，先观察 `Platform CI` 在 GitHub 的完整结果；SQLite、MySQL、浏览器、容器四个分支全部通过才生成发布包。
2. 设置分支保护，至少要求 Platform CI 的后端、前端、浏览器、容器检查通过。
3. 核实 GHCR 包写入权限，成功 main CI 后才运行镜像发布。镜像使用 SHA 标签，WSL 裸机部署仍消费同 run 的发布包。
4. 现有仓库为 public；使用专用 WSL 非 root 用户注册 runner，并只赋予部署目录和必要数据库备份权限。标签为 `test-platform-wsl`，不得运行来自外部 PR 的代码。
5. 创建 `wsl-production` environment，限制 main 和人工审批；设置 `TP_RELEASE_ROOT`、可选 `TP_SHARED_DIR`，在 WSL 本地准备 `.env`、media 和数据库备份权限。
6. 第一次接管旧8000实例前，先核实旧主进程 PID/工作目录、备份数据并安排维护窗口。脚本会拒绝自动杀掉未托管实例。
7. 核实迁移兼容性后手动 dispatch，填写成功 CI run ID 并确认 `schema_compatible`。失败会返回非0；健康失败仅在明确兼容条件下回切旧应用，不恢复数据库备份。
8. 发布后验证 `/health/ready/`、Celery ping、真实登录、任务执行和报告。不要只依据首页200验收。

未完成的真实环境验收必须保留在发布记录：Docker daemon/镜像构建、远程 Actions、runner注册、真实 MySQL 升级迁移、备份恢复演练。
