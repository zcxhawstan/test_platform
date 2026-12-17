#!/bin/bash
# WSL 端到端验证 junitxml 用例统计全链路
PY=~/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

# 造一个带成功+失败用例的测试文件
mkdir -p /tmp/tp_junit
cat > /tmp/tp_junit/test_mixed.py <<'EOF'
def test_pass():
    assert True

def test_fail():
    assert 1 + 1 == 3
EOF

curl -s -m 10 -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/login_resp.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')

# 建任务（复用已有环境1，走本地执行路径）
TASK_RESP=$(curl -s -m 10 -X POST $BASE/api/automation/tasks/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"junit统计验证","script_source":"git","script_path":"/tmp/tp_junit/test_mixed.py","git_repo":"","environment_id":1,"timeout":120}')
TASK_ID=$(echo "$TASK_RESP" | $PY -c 'import sys,json; print(json.load(sys.stdin)["data"]["id"])')
echo "task_id=$TASK_ID"

# 触发执行
curl -s -m 10 -X POST $BASE/api/automation/tasks/$TASK_ID/execute/ -H "Authorization: Token $TOKEN" | head -c 100
echo
sleep 15

# 查执行历史里的 test_summary
echo "=== 执行历史与用例统计 ==="
curl -s -m 10 "$BASE/api/automation/executions/" -H "Authorization: Token $TOKEN" > /tmp/hist.json
$PY -c '
import json
d = json.load(open("/tmp/hist.json"))["data"]["results"]
for r in d:
    print("exec=%s task=%s status=%s exit=%s summary=%s" % (
        r["id"], r["task"]["name"][:20], r["status"], r["exit_code"], r.get("test_summary")))
'
