#!/bin/bash
# 同步用例-脚本匹配改动到WSL并构建部署
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

cp "$SRC/test_cases/models.py" "$SRC/test_cases/serializers.py" "$SRC/test_cases/views.py" "$DST/test_cases/"
cp "$SRC/test_cases/script_match.py" "$DST/test_cases/"
cp "$SRC"/test_cases/migrations/0005*.py "$DST/test_cases/migrations/"
cp "$SRC/automation/views.py" "$DST/automation/"
cp "$SRC/frontend/src/views/TestCases.vue" "$DST/frontend/src/views/"

cd "$DST"
~/test_platform_venv/bin/python manage.py migrate test_cases 2>&1 | tail -1
cd frontend && npm run build 2>&1 | tail -1
cd "$DST" && bash deploy.sh restart 2>&1 | grep -cE 'OK'
