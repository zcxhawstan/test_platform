#!/bin/bash
# 部署环境实测：导入用户真实模板文件
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/tc_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/tc_login.json"))["data"]["token"])')

echo "=== 1. 真实模板导入 ==="
curl -s -X POST $BASE/api/testcases/import_excel/ \
  -H "Authorization: Token $TOKEN" \
  -F "file=@/mnt/c/MyProject/test_platform/demon/测试用例导入模板.xlsx" > /tmp/tc_import.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/tc_import.json'))
out = {'status_code': d.get('code'), 'count': d['data']['count'] if d.get('data') else 0,
       'errors': d['data']['errors'] if d.get('data') else d.get('message')}
with open('/tmp/tc_import_result.txt', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False)
EOF
cp /tmp/tc_import_result.txt /mnt/c/MyProject/test_platform/.claude/live_import_result.txt

echo "=== 2. 重复导入（编号冲突测试） ==="
curl -s -X POST $BASE/api/testcases/import_excel/ \
  -H "Authorization: Token $TOKEN" \
  -F "file=@/mnt/c/MyProject/test_platform/demon/测试用例导入模板.xlsx" > /tmp/tc_import2.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/tc_import2.json'))
out = {'count': d['data']['count'] if d.get('data') else 0,
       'errors': [{'row': e['row'], 'reason': e['reason']} for e in (d['data']['errors'] if d.get('data') else [])]}
with open('/tmp/tc_dup_result.txt', 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
EOF
cp /tmp/tc_dup_result.txt /mnt/c/MyProject/test_platform/.claude/live_dup_result.txt

echo "=== 3. 落库数据 ==="
curl -s "$BASE/api/testcases/?page_size=10" -H "Authorization: Token $TOKEN" > /tmp/tc_list.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/tc_list.json'))
rows = d['data']['results'] if isinstance(d.get('data'), dict) else d.get('results', [])
lines = [f"{r['case_number']} | {r['title'][:16]} | 模块:{r['module']} | 创建人:{r['created_by_name']}" for r in rows]
with open('/tmp/tc_db.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(lines))
EOF
cp /tmp/tc_db.txt /mnt/c/MyProject/test_platform/.claude/live_db.txt
echo "done"
