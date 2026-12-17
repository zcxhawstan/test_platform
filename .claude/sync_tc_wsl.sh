#!/bin/bash
# 同步测试用例模块改动到 WSL 裸机部署目录
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

cp "$SRC/test_cases/models.py" "$SRC/test_cases/serializers.py" "$SRC/test_cases/views.py" "$DST/test_cases/"
cp "$SRC"/test_cases/migrations/0*.py "$DST/test_cases/migrations/"
echo "后端已同步"
