#!/bin/bash
# 部署环境验证模块字典（重写稳定版）
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/l3.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/l3.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 1. 建模块
create_code=$(curl -s -o /tmp/c1.json -w '%{http_code}' -X POST $BASE/api/testcases/modules/ \
  -H "$AUTH" -H 'Content-Type: application/json' -d '{"name":"PCIE链路","code":"pcie_lane","sort_order":1}')
MODULE_ID=$($PY -c 'import json; print(json.load(open("/tmp/c1.json"))["data"]["id"])')

# 2. 坏编码被拒
bad_code=$(curl -s -o /dev/null -w '%{http_code}' -X POST $BASE/api/testcases/modules/ \
  -H "$AUTH" -H 'Content-Type: application/json' -d '{"name":"X","code":"PCIE-LANE"}')

# 3. 用例建在该模块下 → 删除被保护
curl -s -X POST $BASE/api/testcases/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"title":"模块字典验证用例","module":"PCIE链路","expected_result":"r"}' > /dev/null
del_code=$(curl -s -o /tmp/d1.json -w '%{http_code}' -X DELETE \
  $BASE/api/testcases/modules/$MODULE_ID/ -H "$AUTH")
del_msg=$(head -c 200 /tmp/d1.json)

# 4. 删除验证用例后 → 模块可删
CASE_ID=$(curl -s "$BASE/api/testcases/?search=模块字典验证" -H "$AUTH" | $PY -c 'import sys,json; r=json.load(sys.stdin)["data"]["results"]; print(r[0]["id"] if r else "")')
[ -n "$CASE_ID" ] && curl -s -X DELETE $BASE/api/testcases/$CASE_ID/ -H "$AUTH" > /dev/null
del2_code=$(curl -s -o /dev/null -w '%{http_code}' -X DELETE $BASE/api/testcases/modules/$MODULE_ID/ -H "$AUTH")

printf '%s\n' "1. 创建模块: HTTP $create_code (id=$MODULE_ID)" \
  "2. 坏编码(Pcie-LANE)拒绝: HTTP $bad_code" \
  "3. 有关联用例删除被拒: HTTP $del_code" \
  "   原因: $del_msg" \
  "4. 清掉用例后删除成功: HTTP $del2_code" > /mnt/c/MyProject/test_platform/.claude/verify_module.txt 2>/dev/null \
  || true
# WSL里没有/mnt/c这个写法，落/tmp再cat
printf '%s\n' "1. 创建模块: HTTP $create_code (id=$MODULE_ID)" \
  "2. 坏编码(PCIE-LANE)拒绝: HTTP $bad_code" \
  "3. 有关联用例删除被拒: HTTP $del_code" \
  "   响应: $del_msg" \
  "4. 清掉用例后删除: HTTP $del2_code" | tee /mnt/c/MyProject/test_platform/.claude/verify_module.txt
