#!/bin/bash
# 同步plan_mode改动到WSL并构建部署
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

cp "$SRC/test_plans/models.py" "$SRC/test_plans/serializers.py" "$DST/test_plans/"
cp "$SRC"/test_plans/migrations/0003*.py "$DST/test_plans/migrations/"
cp "$SRC/frontend/src/views/TestPlans.vue" "$DST/frontend/src/views/"

cd "$DST"
~/test_platform_venv/bin/python manage.py migrate test_plans 2>&1 | tail -1
cd frontend && npm run build 2>&1 | tail -1
cd "$DST" && bash deploy.sh restart 2>&1 | grep -cE 'OK'
