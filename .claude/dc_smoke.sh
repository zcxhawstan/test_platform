#!/bin/bash
# 容器化部署端到端冒烟：登录→建环境→建任务→触发执行→查结果
set -e
BASE=http://127.0.0.1:8000
PY=python3

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/dc_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/dc_login.json"))["data"]["token"])')
echo "1. 登录OK token=${TOKEN:0:8}..."

ENV=$(curl -s -X POST $BASE/api/automation/environments/ -H "Authorization: Token $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"name":"容器本地环境","environment_type":"test","docker_image":"python:3.11"}')
echo "$ENV" > /tmp/dc_env.json
ENV_ID=$($PY -c 'import json; print(json.load(open("/tmp/dc_env.json"))["data"]["id"])')
echo "2. 环境创建OK env_id=$ENV_ID"

TASK=$(curl -s -X POST $BASE/api/automation/tasks/ -H "Authorization: Token $TOKEN" \
  -H 'Content-Type: application/json' \
  -d "{\"name\":\"容器冒烟\",\"script_source\":\"\",\"script_path\":\"/tmp/tp_smoke/test_ok.py\",\"git_repo\":\"\",\"environment_id\":$ENV_ID,\"timeout\":60}")
echo "$TASK" > /tmp/dc_task.json
TASK_ID=$($PY -c 'import json; print(json.load(open("/tmp/dc_task.json"))["data"]["id"])')
echo "3. 任务创建OK task_id=$TASK_ID"

EXEC=$(curl -s -X POST $BASE/api/automation/tasks/$TASK_ID/execute/ -H "Authorization: Token $TOKEN")
echo "4. 执行触发: $(echo $EXEC | head -c 80)"

sleep 15
curl -s "$BASE/api/automation/executions/?page_size=5" -H "Authorization: Token $TOKEN" > /tmp/dc_hist.json
echo "5. 执行历史:"
$PY -c 'import json; d=json.load(open("/tmp/dc_hist.json"))["data"]["results"]; [print("   exec=%s status=%s exit=%s summary=%s" % (r["id"], r["status"], r["exit_code"], r.get("test_summary"))) for r in d[:3]]'
