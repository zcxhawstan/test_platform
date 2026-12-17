#!/bin/bash
# 重跑任务 + 验证 Allure 报告全链路
PY=~/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -m 10 -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/login_resp.json
TOKEN=$(~/test_platform_venv/bin/python -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
echo "TOKEN: ${TOKEN:0:8}..."

echo "=== 触发执行 ==="
curl -s -m 10 -X POST $BASE/api/automation/tasks/1/execute/ -H "Authorization: Token $TOKEN" | head -c 120
echo
sleep 15

echo "=== 执行历史 ==="
curl -s -m 10 "$BASE/api/automation/executions/" -H "Authorization: Token $TOKEN" > /tmp/hist.json
~/test_platform_venv/bin/python -c 'import json; d=json.load(open("/tmp/hist.json"))["data"]["results"]; [print("execution=%s status=%s exit=%s" % (r["id"], r["status"], r["exit_code"])) for r in d]'

echo "=== 报告记录 ==="
curl -s -m 10 "$BASE/api/automation/reports/" -H "Authorization: Token $TOKEN" > /tmp/reports.json
~/test_platform_venv/bin/python -c 'import json; d=json.load(open("/tmp/reports.json"))["data"]; print(json.dumps(d, ensure_ascii=False)[:400])' 2>/dev/null || cat /tmp/reports.json | head -c 300

echo "=== 报告目录 ==="
ls ~/test_platform_deploy/media/reports/allure/ 2>/dev/null || echo "(无报告目录)"

echo "=== celery 最近日志 ==="
grep -E 'succeeded|failed|ERROR' /tmp/celery_worker.log | tail -4
