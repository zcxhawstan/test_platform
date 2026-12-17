#!/bin/bash
# 查执行日志找失败输出
PY=~/test_platform_venv/bin/python
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
EXEC_ID=${1:-5}
curl -s -m 10 "http://127.0.0.1:8000/api/automation/executions/$EXEC_ID/logs/" \
  -H "Authorization: Token $TOKEN" > /tmp/logs.json
$PY - <<'PYEOF'
import json
d = json.load(open("/tmp/logs.json"))["data"]
for log in d:
    try:
        msg = json.loads(log["message"])
    except (json.JSONDecodeError, TypeError):
        print(log["level"], str(log["message"])[:200])
        continue
    ctx = msg.get("context", {}) or {}
    interesting = {k: v for k, v in ctx.items() if any(s in k for s in ("stdout", "stderr", "error", "exit"))}
    print(log["level"], "|", msg["message"][:80])
    for k, v in interesting.items():
        print("   ", k, "=", str(v)[:500])
PYEOF
