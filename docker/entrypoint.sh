#!/bin/bash
# 容器入口：等待数据库；init 命令单独执行迁移，其余命令直接启动。
set -e

# wait_for_db 不依赖命令注册（Django项目包不在INSTALLED_APPS），
# 直接用等效内联逻辑：循环探测数据库连接
python - <<'EOF'
import os, time, sys
import django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Django.settings')
django.setup()
from django.db import connection
from django.db.utils import OperationalError

deadline = time.time() + 30
while time.time() < deadline:
    try:
        connection.ensure_connection()
        print('数据库已就绪')
        sys.exit(0)
    except OperationalError:
        time.sleep(1)
print('数据库30秒内未就绪', file=sys.stderr)
sys.exit(1)
EOF

# 初始化由 Compose init 服务单独执行，worker/beat 不并发迁移。
if [ "${1:-}" = "init" ]; then
    python manage.py migrate --noinput
    python manage.py ensure_admin
    python manage.py collectstatic --noinput
    exit 0
fi

exec "$@"
