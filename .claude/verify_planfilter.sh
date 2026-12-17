#!/bin/bash
# 验证计划筛选（后端API）+ UI
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/pf_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/pf_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 造三种类型的计划
for m in manual automation mixed; do
  curl -s -X POST $BASE/api/testplans/ -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"name\":\"筛选_$m\",\"plan_mode\":\"$m\",\"start_date\":\"2026-10-01\",\"end_date\":\"2026-10-31\"}" > /dev/null
done

# 按类型过滤
curl -s "$BASE/api/testplans/?plan_mode=automation&page_size=50" -H "$AUTH" > /tmp/pf_auto.json
curl -s "$BASE/api/testplans/?search=筛选_mixed" -H "$AUTH" > /tmp/pf_search.json

$PY <<'EOF'
import json
auto = json.load(open('/tmp/pf_auto.json'))
rows = auto['data']['results'] if isinstance(auto.get('data'), dict) else []
names = [r['name'] for r in rows]
ok1 = all(r['plan_mode'] == 'automation' for r in rows) and '筛选_automation' in names
search = json.load(open('/tmp/pf_search.json'))
rows2 = search['data']['results'] if isinstance(search.get('data'), dict) else []
ok2 = len(rows2) == 1 and rows2[0]['plan_mode'] == 'mixed'
with open('/mnt/c/MyProject/test_platform/.claude/verify_filter.txt', 'w', encoding='utf-8') as f:
    f.write(f"plan_mode=automation过滤: {'PASS' if ok1 else 'FAIL'}（{len(rows)}条）\n")
    f.write(f"search=mixed搜索: {'PASS' if ok2 else 'FAIL'}（{len(rows2)}条）\n")
EOF
cat /mnt/c/MyProject/test_platform/.claude/verify_filter.txt

# 清理
for m in manual automation mixed; do
  ID=$($PY -c 'import json,urllib.request; req=urllib.request.Request("http://127.0.0.1:8000/api/testplans/?search=筛选_'"$m"'", headers={"Authorization":"Token '"$TOKEN"'"}); print(json.load(urllib.request.urlopen(req))["data"]["results"][0]["id"])')
  curl -s -X DELETE $BASE/api/testplans/$ID/ -H "$AUTH" > /dev/null
done
echo "已清理"
