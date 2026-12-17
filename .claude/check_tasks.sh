#!/bin/bash
# 确认任务列表数据（可能是空的导致无编辑按钮）
PY=$HOME/test_platform_venv/bin/python
curl -s -X POST http://127.0.0.1:8000/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/lv_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')
curl -s "http://127.0.0.1:8000/api/automation/tasks/" -H "Authorization: Token $TOKEN" | $PY -c "import json,sys; d=json.load(sys.stdin); r=d.get('results', d.get('data',{}).get('results',[])); print('任务数:', len(r)); [print(' -', t['id'], t['name'], 'webhook绑定:', [c['name'] for c in (t.get('webhook_configs') or [])]) for t in r[:5]]"
