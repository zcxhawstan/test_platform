#!/bin/bash
# 查 webhook 触发的执行日志（确认失败原因是假仓库clone失败，而非链路问题）
PY=$HOME/test_platform_venv/bin/python
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')
curl -s "http://127.0.0.1:8000/api/automation/executions/7/logs/" -H "Authorization: Token $TOKEN" > /tmp/lv_exec_logs.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/lv_exec_logs.json'))
logs = d['data']['results'] if isinstance(d, dict) and 'data' in d else (d.get('results', []) if isinstance(d, dict) else d)
for l in logs[:6]:
    msg = l['message'][:150] if isinstance(l.get('message'), str) else str(l.get('message'))[:150]
    print("[%s] %s" % (l.get('level'), msg))
EOF
