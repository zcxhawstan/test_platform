#!/bin/bash
# 同步产品模块到 WSL 部署目录并构建部署
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

# 后端
mkdir -p "$DST/products/migrations"
for f in __init__.py apps.py models.py serializers.py views.py urls.py; do
    cp "$SRC/products/$f" "$DST/products/"
done
cp "$SRC"/products/migrations/*.py "$DST/products/migrations/"
cp "$SRC/Django/settings.py" "$SRC/Django/urls.py" "$DST/Django/"

# 前端
mkdir -p "$DST/frontend/src/api" "$DST/frontend/src/views"
cp "$SRC/frontend/src/api/products.js" "$DST/frontend/src/api/"
cp "$SRC/frontend/src/views/Products.vue" "$DST/frontend/src/views/"
cp "$SRC/frontend/src/router/index.js" "$DST/frontend/src/router/"
cp "$SRC/frontend/src/layouts/MainLayout.vue" "$DST/frontend/src/layouts/"

echo "同步完成"
