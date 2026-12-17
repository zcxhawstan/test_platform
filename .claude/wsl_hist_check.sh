#!/bin/bash
# 查最新执行历史的统计
PY=~/test_platform_venv/bin/python
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
curl -s -m 10 "http://127.0.0.1:8000/api/automation/executions/" \
  -H "Authorization: Token $TOKEN" > /tmp/hist.json
$PY - <<'PYEOF'
import json
for r in json.load(open("/tmp/hist.json"))["data"]["results"][:4]:
    print(r["id"], r["task"]["name"][:16], r["status"], "exit=", r["exit_code"], "summary=", r.get("test_summary"))
PYEOF
