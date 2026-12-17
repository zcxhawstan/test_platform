#!/bin/bash
# 验证报告预览接口
BASE=http://127.0.0.1:8000
TOKEN=$(~/test_platform_venv/bin/python -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
echo "TOKEN: ${TOKEN:0:8}..."
curl -s -m 10 -o /dev/null -w 'reports列表: HTTP %{http_code}\n' "$BASE/api/automation/reports/" -H "Authorization: Token $TOKEN"
curl -s -m 10 -o /tmp/preview.html -w 'report/1/preview: HTTP %{http_code}\n' "$BASE/api/automation/reports/1/preview/" -H "Authorization: Token $TOKEN"
head -c 200 /tmp/preview.html
echo
