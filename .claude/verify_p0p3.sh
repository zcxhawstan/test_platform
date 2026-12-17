#!/bin/bash
# 部署环境验证：存量优先级已迁移 + 新导入P0-P3 + API过滤
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
OUT=/mnt/c/MyProject/test_platform/.claude

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/p0_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/p0_login.json"))["data"]["token"])')
AUTH="Authorization: Token $TOKEN"

# 1. 导入真实模板（优先级列是P2/P1/P2）
curl -s -X POST $BASE/api/testcases/import_excel/ -H "$AUTH" \
  -F "file=@/mnt/c/MyProject/test_platform/demon/测试用例导入模板.xlsx" > /tmp/p0_import.json

# 2. 按P1过滤（模板第3条是P1）
curl -s "$BASE/api/testcases/?priority=P1&page_size=50" -H "$AUTH" > /tmp/p0_filter.json

# 3. 全部用例的优先级分布
curl -s "$BASE/api/testcases/statistics/" -H "$AUTH" > /tmp/p0_stats.json

$PY <<'EOF'
import json
lines = []
imp = json.load(open('/tmp/p0_import.json'))
lines.append(f"1. 真实模板导入: count={imp['data']['count']} errors={imp['data']['errors']}")
flt = json.load(open('/tmp/p0_filter.json'))
results = flt['data']['results'] if isinstance(flt.get('data'), dict) else []
lines.append(f"2. 按P1过滤: {len(results)}条 -> {[(r['case_number'], r['priority']) for r in results]}")
stats = json.load(open('/tmp/p0_stats.json'))
lines.append(f"3. 统计: {stats['data']}")
with open('/mnt/c/MyProject/test_platform/.claude/verify_p0p3.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cat $OUT/verify_p0p3.txt
