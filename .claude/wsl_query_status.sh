#!/bin/bash
# 查询任务执行结果
PY=~/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

RESP=$(curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}')
TOKEN=$(echo "$RESP" | $PY -c 'import sys,json; print(json.load(sys.stdin)["data"]["token"])')
echo "TOKEN长度: ${#TOKEN}"

echo "--任务状态--"
curl -s $BASE/api/automation/tasks/1/ -H "Authorization: Token $TOKEN" \
  | $PY -c 'import sys,json; print(json.load(sys.stdin)["data"]["status"])'

echo "--执行历史--"
curl -s "$BASE/api/automation/executions/" -H "Authorization: Token $TOKEN" \
  | $PY -c 'import sys,json; r=json.load(sys.stdin)["data"]["results"][0]; print("id=%s status=%s exit_code=%s duration=%.2fs" % (r["id"], r["status"], r["exit_code"], r["duration"]))'

echo "--日志--"
curl -s "$BASE/api/automation/executions/1/logs/" -H "Authorization: Token $TOKEN" | head -c 300
echo
