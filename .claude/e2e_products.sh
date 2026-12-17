#!/bin/bash
# 部署环境端到端：产品→项目→版本→绑定用例→改状态→统计
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
OUT=/mnt/c/MyProject/test_platform/.claude

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/pm_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/pm_login.json"))["data"]["token"])')

# 先造2条用例（导入真实模板）
curl -s -X POST $BASE/api/testcases/import_excel/ -H "Authorization: Token $TOKEN" \
  -F "file=@/mnt/c/MyProject/test_platform/demon/测试用例导入模板.xlsx" > /dev/null || true

# 1. 建产品
curl -s -X POST $BASE/api/products/ -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d '{"name":"智算卡E2E","code":"GPU-E2E"}' > /tmp/pm_p.json
PID=$($PY -c 'import json; print(json.load(open("/tmp/pm_p.json"))["data"]["id"])')

# 2. 建项目
curl -s -X POST $BASE/api/products/projects/ -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"product\":$PID,\"name\":\"驱动适配\"}" > /tmp/pm_pr.json
PRID=$($PY -c 'import json; print(json.load(open("/tmp/pm_pr.json"))["data"]["id"])')

# 3. 建版本
curl -s -X POST $BASE/api/products/versions/ -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"project\":$PRID,\"name\":\"V1.0\"}" > /tmp/pm_v.json
VID=$($PY -c 'import json; print(json.load(open("/tmp/pm_v.json"))["data"]["id"])')

# 4. 绑定全部用例
CASE_IDS=$($PY -c 'import json,urllib.request; req=urllib.request.Request("http://127.0.0.1:8000/api/testcases/?page_size=50", headers={"Authorization":"Token '"$TOKEN"'"}); d=json.load(urllib.request.urlopen(req)); print(json.dumps([r["id"] for r in d["data"]["results"]]))')
curl -s -X POST $BASE/api/products/versions/$VID/bind_cases/ -H "Authorization: Token $TOKEN" \
  -H 'Content-Type: application/json' -d "{\"case_ids\":$CASE_IDS}" > /tmp/pm_bind.json

# 5. 改第一条为passed
REL_ID=$($PY -c 'import json,urllib.request; req=urllib.request.Request("http://127.0.0.1:8000/api/products/versions/'"$VID"'/cases/", headers={"Authorization":"Token '"$TOKEN"'"}); d=json.load(urllib.request.urlopen(req)); print(d["data"][0]["id"])')
curl -s -X POST $BASE/api/products/versions/$VID/update_case_status/ -H "Authorization: Token $TOKEN" \
  -H 'Content-Type: application/json' -d "{\"relation_id\":$REL_ID,\"execution_status\":\"passed\"}" > /dev/null

# 6. 统计与树
curl -s $BASE/api/products/versions/$VID/case_statistics/ -H "Authorization: Token $TOKEN" > /tmp/pm_stats.json
curl -s $BASE/api/products/tree/ -H "Authorization: Token $TOKEN" > /tmp/pm_tree.json

$PY <<'EOF'
import json
lines = []
bind = json.load(open('/tmp/pm_bind.json'))
lines.append(f"绑定结果: {bind['data']}")
stats = json.load(open('/tmp/pm_stats.json'))
lines.append(f"版本统计: {stats['data']}")
tree = json.load(open('/tmp/pm_tree.json'))
for p in tree['data']:
    if p['code'] == 'GPU-E2E':
        pr = p['projects'][0]
        v = pr['versions'][0]
        lines.append(f"树: {p['name']} → {pr['name']} → {v['name']} (用例数:{v['case_count']})")
with open('/mnt/c/MyProject/test_platform/.claude/e2e_products.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cat $OUT/e2e_products.txt 2>/dev/null || echo "见 $OUT/e2e_products.txt"
