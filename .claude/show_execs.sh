#!/bin/bash
# 查最新执行历史（token自动登录获取）
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/lv_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')

curl -s "$BASE/api/automation/executions/?page_size=3" -H "Authorization: Token $TOKEN" > /tmp/ci_hist.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/ci_hist.json'))
results = d['data']['results'] if 'data' in d else d.get('results', [])
for r in results[:3]:
    print("执行: id=%s trigger=%s sha=%s status=%s summary=%s" % (
        r['id'], r['trigger_source'], (r.get('commit_sha') or '')[:10],
        r['status'], r.get('test_summary')))
EOF
