#!/bin/bash
# 生成 .env.docker（随机密钥版）
cd ~/test_platform_deploy
PY=~/test_platform_venv/bin/python

SK=$($PY -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(50))")
EK=$($PY -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

sed -i "s|^SECRET_KEY=.*|$SK|" .env.docker
sed -i "s|^ENCRYPTION_KEY=.*|ENCRYPTION_KEY=$EK|" .env.docker

echo "生成的密钥（前缀预览）:"
grep -E 'SECRET_KEY|ENCRYPTION_KEY' .env.docker | cut -c1-45
