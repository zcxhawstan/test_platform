#!/bin/bash
# 深挖 execution 5 的统计与输出
PY=~/test_platform_venv/bin/python
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
curl -s -m 10 "http://127.0.0.1:8000/api/automation/executions/5/logs/" \
  -H "Authorization: Token $TOKEN" > /tmp/logs.json
$PY - <<'PYEOF'
import json
d = json.load(open("/tmp/logs.json"))["data"]
for log in d:
    msg = json.loads(log["message"])
    m = msg["message"]
    if "用例统计" in m:
        print("STATS:", json.dumps(msg.get("context", {}), ensure_ascii=False))
    if m.startswith("标准输出"):
        for line in msg["context"].get("stdout_preview", []):
            print("OUT:", line)
PYEOF
# 查库里的 test_summary
cd ~/test_platform_deploy
$PY -c "
import os, django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Django.settings')
django.setup()
from automation.models import ExecutionHistory
e = ExecutionHistory.objects.get(id=5)
print('DB test_summary:', e.test_summary)
"
