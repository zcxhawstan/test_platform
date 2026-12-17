#!/bin/bash
# 同步 Windows 侧 automation 代码到 WSL 裸机部署目录
set -e
SRC=/mnt/c/MyProject/test_platform
DST=~/test_platform_deploy

for f in models.py services.py tasks.py views.py serializers.py urls.py webhooks.py local_git.py; do
    cp "$SRC/automation/$f" "$DST/automation/"
done
# 迁移文件
cp "$SRC"/automation/migrations/0*.py "$DST/automation/migrations/" 2>/dev/null || true
echo "代码已同步"
