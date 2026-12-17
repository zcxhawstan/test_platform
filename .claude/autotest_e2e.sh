#!/bin/bash
# 全链路打通：仓库关联 + 用例关联脚本 + 建任务 + 执行 + 结果
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/at_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/at_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"
REPO=https://github.com/zcxhawstan/Auto_Test.git

# 0. 现有用例
curl -s "$BASE/api/testcases/?page_size=20" -H "$AUTH" > /tmp/at_cases.json

# 1. 更新用例 automation_script 指向仓库脚本
CASE_ID=$($PY -c 'import json; r=json.load(open("/tmp/at_cases.json"))["data"]["results"]; print(r[0]["id"] if r else "")')
CN=$($PY -c 'import json; r=json.load(open("/tmp/at_cases.json"))["data"]["results"]; print(r[0]["case_number"] if r else "")')
echo "现有用例: id=$CASE_ID 编号=$CN"
curl -s -X PATCH "$BASE/api/testcases/$CASE_ID/" -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"automation_script": "test_cases/system_test/test_home_file_001.py"}' > /tmp/at_patch.json

# 2. 建环境（本地执行：不填executor_ip → 走本地执行路径）
curl -s -X POST $BASE/api/automation/environments/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"本地执行环境","environment_type":"test","docker_image":"python:3.11"}' > /tmp/at_env.json
ENV_ID=$($PY -c 'import json; print(json.load(open("/tmp/at_env.json"))["data"]["id"])')

# 3. 建自动化任务（git来源 + 指向仓库 + 脚本路径）
curl -s -X POST $BASE/api/automation/tasks/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"name\":\"Auto_Test冒烟\",\"script_source\":\"git\",\"script_path\":\"test_cases/system_test/test_home_file_001.py\",\"git_repo\":\"$REPO\",\"git_branch\":\"main\",\"environment_id\":$ENV_ID,\"timeout\":600}" > /tmp/at_task.json
TASK_ID=$($PY -c 'import json; print(json.load(open("/tmp/at_task.json"))["data"]["id"])')
echo "任务ID: $TASK_ID"

# 4. 触发执行
curl -s -X POST "$BASE/api/automation/tasks/$TASK_ID/execute/" -H "$AUTH" > /tmp/at_exec.json
echo "触发: $(head -c 100 /tmp/at_exec.json)"

# 5. 等待 + 查结果（本地git clone github可能较慢，等久一点）
sleep 90
curl -s "$BASE/api/automation/executions/?page_size=3" -H "$AUTH" > /tmp/at_hist.json
$PY <<'EOF'
import json
patch = json.load(open('/tmp/at_patch.json'))
d = patch.get('data') or {}
print('1. 用例关联脚本:', d.get('automation_script'))
hist = json.load(open('/tmp/at_hist.json'))['data']['results']
for r in hist[:3]:
    print(f"2. 执行: id={r['id']} status={r['status']} exit={r['exit_code']} summary={r.get('test_summary')}")
EOF
