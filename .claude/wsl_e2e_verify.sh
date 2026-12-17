#!/bin/bash
# 端到端验证：登录 -> 建环境 -> 建任务 -> 执行 -> 查状态
set -e
PY=~/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

# 1. 登录拿 token
TOKEN=$(curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' | $PY -c 'import sys,json; print(json.load(sys.stdin)["data"]["token"])')
echo "1. 登录成功，token: ${TOKEN:0:8}..."

# 2. 造本地测试脚本
mkdir -p /tmp/tp_test_repo
cat > /tmp/tp_test_repo/test_smoke.py <<'EOF'
def test_ok():
    assert 1 + 1 == 2
EOF

# 3. 建环境（不填执行机IP -> 任务走本地执行路径）
ENV_RESP=$(curl -s -X POST $BASE/api/automation/environments/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"本地验证环境","environment_type":"test","executor_username":"","docker_image":"python:3.11"}')
ENV_ID=$(echo "$ENV_RESP" | $PY -c 'import sys,json; print(json.load(sys.stdin)["data"]["id"])')
echo "2. 环境创建成功 env_id=$ENV_ID"

# 4. 建任务
TASK_RESP=$(curl -s -X POST $BASE/api/automation/tasks/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"name\":\"冒烟任务\",\"script_source\":\"git\",\"script_path\":\"/tmp/tp_test_repo/test_smoke.py\",\"git_repo\":\"\",\"environment_id\":$ENV_ID,\"timeout\":120}")
echo "3. 任务响应: $(echo "$TASK_RESP" | head -c 200)"
TASK_ID=$(echo "$TASK_RESP" | $PY -c 'import sys,json; print(json.load(sys.stdin)["data"]["id"])' 2>/dev/null || echo FAIL)
echo "   task_id=$TASK_ID"

if [ "$TASK_ID" != "FAIL" ]; then
  # 5. 触发执行
  EXEC_RESP=$(curl -s -X POST $BASE/api/automation/tasks/$TASK_ID/execute/ -H "Authorization: Token $TOKEN")
  echo "4. 执行触发: $(echo "$EXEC_RESP" | head -c 150)"
  sleep 12
  # 6. 查任务状态
  STATUS_RESP=$(curl -s $BASE/api/automation/tasks/$TASK_ID/ -H "Authorization: Token $TOKEN")
  echo "5. 任务状态: $(echo "$STATUS_RESP" | $PY -c 'import sys,json; d=json.load(sys.stdin)["data"]; print(d["status"])')"
  # 7. 查执行历史
  HIST_RESP=$(curl -s "$BASE/api/automation/executions/" -H "Authorization: Token $TOKEN")
  echo "6. 执行历史: $(echo "$HIST_RESP" | head -c 300)"
fi
