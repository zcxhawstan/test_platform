#!/bin/bash
# 查指定执行ID的日志
EXEC_ID=${1:-8}
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')
curl -s "$BASE/api/automation/executions/$EXEC_ID/logs/" -H "Authorization: Token $TOKEN" > /tmp/lv_exec_logs.json
$PY /mnt/c/MyProject/test_platform/.claude/parse_exec_logs.py
