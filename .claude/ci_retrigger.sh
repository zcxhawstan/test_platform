#!/bin/bash
# 触发一次指定commit的webhook（修复script_source后复测）
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
SECRET='ci-local-secret'

COMMIT1=$(cd /tmp/tp_ci_repo && git log --format=%H | tail -1)
echo "webhook携带commit: $COMMIT1"

printf '{"ref":"refs/heads/main","after":"%s","repository":{"clone_url":"/tmp/tp_ci_repo"}}' "$COMMIT1" > /tmp/ci_body2.json
SIG=$($PY <<EOF
import hmac, hashlib
body = open('/tmp/ci_body2.json', 'rb').read()
print('sha256=' + hmac.new(b'$SECRET', body, hashlib.sha256).hexdigest())
EOF
)

curl -s -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' -H "X-GitHub-Event: push" \
  -H "X-Hub-Signature-256: $SIG" -d @/tmp/ci_body2.json
echo
sleep 15
bash /mnt/c/MyProject/test_platform/.claude/show_execs.sh
echo "=== 验证 checkout 的是老commit ==="
echo "本地仓库克隆目录HEAD: $(cd ~/test_platform_deploy/automation/local_repos/tp_ci_repo 2>/dev/null && git rev-parse HEAD 2>/dev/null || echo 未克隆)"
