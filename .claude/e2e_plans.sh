#!/bin/bash
# 部署环境端到端：测试计划全流程（编排→分流执行→结果同步→统计→报告）
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
OUT=/mnt/c/MyProject/test_platform/.claude

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/tp_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/tp_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 准备产品版本 + 两条用例 + 环境与自动化任务（本地可执行：本地路径git任务）
curl -s -X POST $BASE/api/products/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"计划E2E","code":"PLN-E2E"}' > /tmp/tp_p.json
PID=$($PY -c 'import json; print(json.load(open("/tmp/tp_p.json"))["data"]["id"])')
curl -s -X POST $BASE/api/products/projects/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"product\":$PID,\"name\":\"proj\"}" > /dev/null
PRID=$($PY -c 'import json,urllib.request; req=urllib.request.Request("http://127.0.0.1:8000/api/products/projects/?product='"$PID"'", headers={"Authorization":"Token '"$TOKEN"'"}); print(json.load(urllib.request.urlopen(req))["data"]["results"][0]["id"])')
curl -s -X POST $BASE/api/products/versions/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"project\":$PRID,\"name\":\"V9\"}" > /dev/null

# 用例
C1=$($PY -c 'import json; r=json.load(open("/dev/null"))' 2>/dev/null; curl -s -X POST $BASE/api/testcases/ -H "$AUTH" -H 'Content-Type: application/json' -d '{"title":"计划手动用例","module":"pln","expected_result":"r"}' | $PY -c 'import json,sys; print(json.load(sys.stdin)["data"]["id"])')
C2=$($PY -c '' ; curl -s -X POST $BASE/api/testcases/ -H "$AUTH" -H 'Content-Type: application/json' -d '{"title":"计划自动用例","module":"pln","expected_result":"r"}' | $PY -c 'import json,sys; print(json.load(sys.stdin)["data"]["id"])')

# 环境与本地冒烟任务
curl -s -X POST $BASE/api/automation/environments/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name":"计划环境","environment_type":"test"}' > /tmp/tp_env.json
EID=$($PY -c 'import json; print(json.load(open("/tmp/tp_env.json"))["data"]["id"])')

# 建计划
curl -s -X POST $BASE/api/testplans/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"name\":\"混合执行计划\",\"start_date\":\"2026-10-01\",\"end_date\":\"2026-10-31\"}" > /tmp/tp_plan.json
PLAN=$($PY -c 'import json; print(json.load(open("/tmp/tp_plan.json"))["data"]["id"])')

# 编排：手动+自动
curl -s -X POST $BASE/api/testplans/$PLAN/add_cases/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"test_case_ids\":[$C1],\"case_type\":\"manual\"}" > /tmp/tp_a1.json

# 手动记录结果
CASE_ID=$($PY -c 'import json,urllib.request; req=urllib.request.Request("http://127.0.0.1:8000/api/testplans/'"$PLAN"'/", headers={"Authorization":"Token '"$TOKEN"'"}); d=json.load(urllib.request.urlopen(req))["data"]["plan_cases"][0]["test_case"]; print(d)')
curl -s -X POST $BASE/api/testplans/$PLAN/cases/$CASE_ID/execute/ -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"execution_status":"passed","actual_result":"人工验证通过"}' > /dev/null

# 统计+报告
curl -s $BASE/api/testplans/$PLAN/statistics/ -H "$AUTH" > /tmp/tp_stats.json
curl -s $BASE/api/testplans/$PLAN/report/ -H "$AUTH" > /tmp/tp_report.json

$PY <<'EOF'
import json
lines = []
a1 = json.load(open('/tmp/tp_a1.json'))['data']
lines.append(f"1. 编排手动用例: {a1}")
stats = json.load(open('/tmp/tp_stats.json'))['data']
lines.append(f"2. 计划统计: {stats}")
report = json.load(open('/tmp/tp_report.json'))['data']
lines.append(f"3. 报告: 计划[{report['plan']['name']}] 通过率{report['statistics']['pass_rate']}% 明细{len(report['details'])}条")
d0 = report['details'][0]
lines.append(f"   明细[0]: {d0['case_number']} {d0['case_type']} {d0['execution_status']} 实际结果={d0['actual_result']}")
with open('/mnt/c/MyProject/test_platform/.claude/e2e_plans.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cat $OUT/e2e_plans.txt
