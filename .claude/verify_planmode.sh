#!/bin/bash
# 部署环境验证：plan_mode创建/展示/构成统计
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/pm_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/pm_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 1. 创建混合计划
curl -s -X POST $BASE/api/testplans/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"类型验证计划","plan_mode":"mixed","start_date":"2026-10-01","end_date":"2026-10-31"}' > /tmp/pm_plan.json

# 2. 列表展示
curl -s "$BASE/api/testplans/?search=类型验证" -H "$AUTH" > /tmp/pm_list.json

$PY <<'EOF'
import json
lines = []
p = json.load(open('/tmp/pm_plan.json'))['data']
lines.append(f"1. 创建: plan_mode={p['plan_mode']} 显示={p['plan_mode_display']}")
lst = json.load(open('/tmp/pm_list.json'))
rows = lst['data']['results'] if isinstance(lst.get('data'), dict) else []
row = next((r for r in rows if r['name'] == '类型验证计划'), None)
if row:
    lines.append(f"2. 列表: 手动{row['manual_count']}/自动{row['automation_count']} 总{row['cases_count']} 显示={row['plan_mode_display']}")
with open('/mnt/c/MyProject/test_platform/.claude/verify_planmode.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cat /mnt/c/MyProject/test_platform/.claude/verify_planmode.txt
# 清理
PLAN_ID=$($PY -c 'import json; print(json.load(open("/tmp/pm_plan.json"))["data"]["id"])')
curl -s -X DELETE $BASE/api/testplans/$PLAN_ID/ -H "$AUTH" > /dev/null
echo "已清理"
