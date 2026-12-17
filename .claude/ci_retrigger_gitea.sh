#!/bin/bash
# 重触发 Gitea push（script_source修正后）
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
SECRET='gitea-live-secret'

COMMIT=$(cd /tmp/tp_gitea_repo && git rev-parse HEAD)
printf '{"ref":"refs/heads/main","after":"%s","repository":{"clone_url":"http://gitea.local/team/repo.git"}}' "$COMMIT" > /tmp/gt_body.json
SIG=$($PY -c "import hmac, hashlib; print('sha256=' + hmac.new(b'$SECRET', open('/tmp/gt_body.json','rb').read(), hashlib.sha256).hexdigest())")

RESP=$(curl -s -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' -H "X-Gitea-Event: push" \
  -H "X-Hub-Signature-256: $SIG" -d @/tmp/gt_body.json)
echo "webhook: $RESP"

sleep 15
curl -s "$BASE/api/automation/executions/?page_size=2" -H "Authorization: Token $($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')" > /tmp/gt_hist.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/gt_hist.json'))
results = d['data']['results'] if 'data' in d else d.get('results', [])
for r in results[:2]:
    print("执行: id=%s trigger=%s sha=%s status=%s summary=%s" % (
        r['id'], r['trigger_source'], (r.get('commit_sha') or '')[:10],
        r['status'], r.get('test_summary')))
EOF
