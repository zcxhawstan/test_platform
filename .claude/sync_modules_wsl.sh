#!/bin/bash
# 同步模块字典改动到WSL并构建部署
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

cp "$SRC/test_cases/models.py" "$SRC/test_cases/urls.py" "$DST/test_cases/"
cp "$SRC/test_cases/dict_models.py" "$SRC/test_cases/module_views.py" "$DST/test_cases/"
cp "$SRC"/test_cases/migrations/0007*.py "$DST/test_cases/migrations/"

mkdir -p "$DST/frontend/src/views"
cp "$SRC/frontend/src/views/Modules.vue" "$SRC/frontend/src/views/TestCases.vue" "$SRC/frontend/src/views/Defects.vue" "$DST/frontend/src/views/"
cp "$SRC/frontend/src/api/testcase.js" "$DST/frontend/src/api/"
cp "$SRC/frontend/src/router/index.js" "$DST/frontend/src/router/"
cp "$SRC/frontend/src/layouts/MainLayout.vue" "$DST/frontend/src/layouts/"

cd "$DST"
~/test_platform_venv/bin/python manage.py migrate test_cases 2>&1 | tail -1
cd frontend && npm run build 2>&1 | tail -1
cd "$DST" && bash deploy.sh restart 2>&1 | grep -cE 'OK'
