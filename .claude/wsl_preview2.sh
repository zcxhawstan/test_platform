#!/bin/bash
# 跟随重定向验证预览
BASE=http://127.0.0.1:8000
TOKEN=$(~/test_platform_venv/bin/python -c 'import json; print(json.load(open("/tmp/login_resp.json"))["data"]["token"])')
# 先看重定向去哪
curl -s -m 10 -D - -o /dev/null "$BASE/api/automation/reports/1/preview/" -H "Authorization: Token $TOKEN" | grep -iE '^HTTP|^location' | head -3
# 带 token 跟到最终页面
curl -s -m 10 -L -o /tmp/final.html -w '最终: %{http_code} %{url_effective}\n' "$BASE/api/automation/reports/1/preview/" -H "Authorization: Token $TOKEN"
head -c 150 /tmp/final.html
echo
