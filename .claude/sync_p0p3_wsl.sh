#!/bin/bash
# 同步优先级P0-P3改动到WSL并构建部署
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

cp "$SRC/test_cases/models.py" "$SRC/test_cases/views.py" "$SRC/test_cases/services.py" "$DST/test_cases/"
cp "$SRC/test_cases/serializers.py" "$DST/test_cases/"
cp "$SRC/test_cases/migrations/0004_priority_p0p3.py" "$DST/test_cases/migrations/"
cp "$SRC/frontend/src/views/TestCases.vue" "$SRC/frontend/src/views/Products.vue" "$DST/frontend/src/views/"

cd "$DST"
~/test_platform_venv/bin/python manage.py migrate test_cases 2>&1 | tail -1
cd frontend && npm run build 2>&1 | tail -1
cd "$DST" && bash deploy.sh restart 2>&1 | grep -cE 'OK'
