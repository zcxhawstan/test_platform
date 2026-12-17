#!/bin/bash
# 部署环境端到端：基线 → 集合引用 → 集合新建同步基线 → 集合同步 → 统计
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/bs_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/bs_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 准备：产品→项目→版本
curl -s -X POST $BASE/api/products/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"基线产品","code":"BL-P"}' > /tmp/bs_p.json
PID=$($PY -c 'import json; print(json.load(open("/tmp/bs_p.json"))["data"]["id"])')
curl -s -X POST $BASE/api/products/projects/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"product\":$PID,\"name\":\"基线项目\"}" > /tmp/bs_pr.json
PRID=$($PY -c 'import json; print(json.load(open("/tmp/bs_pr.json"))["data"]["id"])')
curl -s -X POST $BASE/api/products/versions/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"project\":$PRID,\"name\":\"V3.0\"}" > /tmp/bs_v.json
VID=$($PY -c 'import json; print(json.load(open("/tmp/bs_v.json"))["data"]["id"])')

# 1. 版本下新建用例（自动入基线 + 归属联动）
curl -s -X POST $BASE/api/products/versions/$VID/create_case_in_version/ -H "$AUTH" \
  -H 'Content-Type: application/json' \
  -d '{"title":"基线新建用例A","expected_result":"r","steps":["1. a","2. b"]}' > /tmp/bs_c1.json

# 2. 建集合
curl -s -X POST $BASE/api/products/test-sets/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"version\":$VID,\"name\":\"冒烟集\"}" > /tmp/bs_set.json
SID=$($PY -c 'import json; print(json.load(open("/tmp/bs_set.json"))["data"]["id"])')

# 3. 集合从基线引入（case从步骤1来）
CASE_ID=$($PY -c 'import json; print(json.load(open("/tmp/bs_c1.json"))["data"]["case_id"])')
curl -s -X POST $BASE/api/products/test-sets/$SID/add_cases/ -H "$AUTH" \
  -H 'Content-Type: application/json' -d "{\"case_ids\":[$CASE_ID]}" > /tmp/bs_add.json

# 4. 集合内新建用例（应同步入基线）
curl -s -X POST $BASE/api/products/test-sets/$SID/create_case/ -H "$AUTH" \
  -H 'Content-Type: application/json' \
  -d '{"title":"集合新建用例B","expected_result":"r"}' > /tmp/bs_c2.json

# 5. 统计与结构核验
curl -s $BASE/api/products/versions/$VID/case_statistics/ -H "$AUTH" > /tmp/bs_stats.json
curl -s $BASE/api/products/versions/$VID/cases/ -H "$AUTH" > /tmp/bs_baseline.json
curl -s $BASE/api/products/test-sets/$SID/cases/ -H "$AUTH" > /tmp/bs_setcases.json

$PY <<'EOF'
import json
lines = []
c1 = json.load(open('/tmp/bs_c1.json'))['data']
lines.append(f"1. 版本新建: {c1['case_number']}（自动入基线）")
add = json.load(open('/tmp/bs_add.json'))['data']
lines.append(f"2. 集合引入基线用例: created={add['created']}")
c2 = json.load(open('/tmp/bs_c2.json'))['data']
lines.append(f"3. 集合新建: {c2['case_number']}（应同步基线）")
stats = json.load(open('/tmp/bs_stats.json'))['data']
lines.append(f"4. 基线统计: {stats}")
baseline = json.load(open('/tmp/bs_baseline.json'))['data']
lines.append(f"5. 基线用例: {[c['case_number'] for c in baseline]}")
setcases = json.load(open('/tmp/bs_setcases.json'))['data']
lines.append(f"6. 集合用例: {[c['case_number'] for c in setcases]}")
with open('/mnt/c/MyProject/test_platform/.claude/e2e_baseline.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cat /mnt/c/MyProject/test_platform/.claude/e2e_baseline.txt
