#!/bin/bash
# 生成部署用 .env（WSL Ubuntu 环境）
set -e
cd ~/test_platform_deploy

VENV_PY=~/test_platform_venv/bin/python
SKEY=$($VENV_PY -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())")
EKEY=$($VENV_PY -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

cat > .env <<EOF
DEBUG=True
SECRET_KEY=$SKEY
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
DB_ENGINE=django.db.backends.mysql
DB_NAME=test_platform
DB_USER=tpuser
DB_PASSWORD=TpUser@2026
DB_HOST=127.0.0.1
DB_PORT=3306
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0
REDIS_PASSWORD=
CELERY_BROKER_URL=redis://127.0.0.1:6379/1
CELERY_RESULT_BACKEND=redis://127.0.0.1:6379/2
ENCRYPTION_KEY=$EKEY
ADMIN_USERNAME=admin
ADMIN_PASSWORD=Admin@2026
ADMIN_EMAIL=admin@example.com
EOF

echo "OK: .env generated with random SECRET_KEY/ENCRYPTION_KEY"
