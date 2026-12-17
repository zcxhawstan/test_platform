#!/bin/bash
# 排查登录响应体（上次脚本变量传递丢失问题，全部单行直查）
BASE=http://127.0.0.1:8000

echo "=== 登录原始响应 ==="
curl -s -m 10 -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/login_resp.json
cat /tmp/login_resp.json | head -c 300
echo

TOKEN=$(~/test_platform_venv/bin/python -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
echo "=== TOKEN: ${TOKEN:0:8}... (长度${#TOKEN}) ==="

echo "=== 任务详情 ==="
curl -s -m 10 $BASE/api/automation/tasks/1/ -H "Authorization: Token $TOKEN" > /tmp/task_resp.json
cat /tmp/task_resp.json | head -c 300
echo

echo "=== 执行历史 ==="
curl -s -m 10 "$BASE/api/automation/executions/" -H "Authorization: Token $TOKEN" > /tmp/hist_resp.json
cat /tmp/hist_resp.json | head -c 400
echo
