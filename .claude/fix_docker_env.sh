#!/bin/bash
# 修复 .env.docker 中为空的 SECRET_KEY / ENCRYPTION_KEY（生成随机值填入）
set -e
cd ~/test_platform_deploy
PY=~/test_platform_venv/bin/python

fix_key() {
    local var=$1 gen=$2
    current=$(grep "^${var}=" .env.docker | cut -d= -f2-)
    if [ -z "$current" ]; then
        val=$(eval "$gen")
        sed -i "s|^${var}=.*|${var}=${val}|" .env.docker
        echo "[OK] ${var} 已生成"
    else
        echo "[--] ${var} 已有值，跳过"
    fi
}

fix_key SECRET_KEY "$PY -c 'import secrets; print(secrets.token_urlsafe(50))'"
fix_key ENCRYPTION_KEY "$PY -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
