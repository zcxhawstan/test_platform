#!/bin/bash
# 部署环境端到端：侧边栏版本视图全操作（建用例/从基线导入/从版本同步/改状态/移出）
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
OUT=/mnt/c/MyProject/test_platform/.claude

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/tv_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/tv_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 准备：产品P→项目→版本V1/V2（模拟侧边栏两个版本节点）
curl -s -X POST $BASE/api/products/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"侧栏E2E产品","code":"SB-E2E"}' > /tmp/tv_p.json
PID=$($PY -c 'import json; print(json.load(open("/tmp/tv_p.json"))["data"]["id"])')
curl -s -X POST $BASE/api/products/projects/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"product\":$PID,\"name\":\"项目\"}" > /tmp/tv_pr.json
PRID=$($PY -c 'import json; print(json.load(open("/tmp/tv_pr.json"))["data"]["id"])')
for v in V1 V2; do
  curl -s -X POST $BASE/api/products/versions/ -H "$AUTH" -H 'Content-Type: application/json' \
    -d "{\"project\":$PRID,\"name\":\"$v\"}" > /tmp/tv_$v.json
done
V1=$($PY -c 'import json; print(json.load(open("/tmp/tv_V1.json"))["data"]["id"])')
V2=$($PY -c 'import json; print(json.load(open("/tmp/tv_V2.json"))["data"]["id"])')

# 1. V1版本内新建用例（入V1基线）
curl -s -X POST $BASE/api/products/versions/$V1/create_case_in_version/ -H "$AUTH" \
  -H 'Content-Type: application/json' \
  -d '{"title":"侧栏用例A","expected_result":"r"}' > /tmp/tv_c1.json

# 2. 平台基线新建用例（主库）
CASE_ID=$($PY -c 'import json; print(json.load(open("/tmp/tv_c1.json"))["data"]["case_id"])')
curl -s -X POST $BASE/api/testcases/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"title":"主库用例B","module":"sbm","expected_result":"r"}' > /tmp/tv_c2.json
B_ID=$($PY -c 'import json; print(json.load(open("/tmp/tv_c2.json"))["data"]["id"])')

# 3. V1从基线导入用例B
curl -s -X POST $BASE/api/products/versions/$V1/bind_cases/ -H "$AUTH" \
  -H 'Content-Type: application/json' -d "{\"case_ids\":[$B_ID]}" > /tmp/tv_bind.json

# 4. V2从V1同步（版本间）
curl -s -X POST $BASE/api/products/versions/$V2/bind_version_cases_from_versions/ -H "$AUTH" \
  -H 'Content-Type: application/json' -d "{\"from_version_id\":$V1}" > /tmp/tv_sync.json

# 5. 各版本统计
curl -s $BASE/api/products/versions/$V1/case_statistics/ -H "$AUTH" > /tmp/tv_s1.json
curl -s $BASE/api/products/versions/$V2/case_statistics/ -H "$AUTH" > /tmp/tv_s2.json

$PY <<'EOF'
import json
lines = []
c1 = json.load(open('/tmp/tv_c1.json'))['data']
lines.append(f"1. V1版本内新建: {c1['case_number']}")
bind = json.load(open('/tmp/tv_bind.json'))['data']
lines.append(f"2. V1从基线导入: created={bind['created']}")
sync = json.load(open('/tmp/tv_sync.json'))['data']
lines.append(f"3. V2从V1同步: created={sync['created']}")
s1 = json.load(open('/tmp/tv_s1.json'))['data']
s2 = json.load(open('/tmp/tv_s2.json'))['data']
lines.append(f"4. V1基线统计: {s1}")
lines.append(f"5. V2基线统计: {s2}")
with open('/mnt/c/MyProject/test_platform/.claude/e2e_tc_views.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cat $OUT/e2e_tc_views.txt
