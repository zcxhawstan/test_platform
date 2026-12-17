#!/bin/bash
# 同步基线/集合改动到WSL并构建部署
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

# 后端
for f in models.py serializers.py views.py urls.py; do
    cp "$SRC/products/$f" "$DST/products/"
done
cp "$SRC"/products/migrations/0002*.py "$DST/products/migrations/"
cp "$SRC"/test_cases/migrations/0003*.py "$DST/test_cases/migrations/"
cp "$SRC/test_cases/models.py" "$SRC/test_cases/serializers.py" "$SRC/test_cases/views.py" "$DST/test_cases/"

# 前端
cp "$SRC/frontend/src/api/products.js" "$DST/frontend/src/api/"
cp "$SRC/frontend/src/views/Products.vue" "$DST/frontend/src/views/"

cd "$DST"
~/test_platform_venv/bin/python manage.py migrate 2>&1 | tail -2
cd frontend && npm run build 2>&1 | tail -2
cd "$DST" && bash deploy.sh restart 2>&1 | grep -cE 'OK'
