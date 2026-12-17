#!/bin/bash
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/l5.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/l5.json"))["data"]["token"])')
echo "--- 任务11详情 ---"
curl -s "$BASE/api/automation/tasks/11/" -H "Authorization: Token $TOKEN" > /tmp/t11.json
$PY -c 'import json; d=json.load(open("/tmp/t11.json"))["data"]; print("script_source:", repr(d["script_source"]), "| git_repo:", repr(d["git_repo"]), "| script_path:", repr(d["script_path"]))'
