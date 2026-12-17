#!/bin/bash
# 实测：模拟 GitHub webhook 推送到已部署平台（真实 HTTP + HMAC 签名 + celery 异步）
set -e
BASE=http://127.0.0.1:8000
PY=~/test_platform_venv/bin/python
SECRET='live-test-secret'

echo "=== 1. 管理员登录，创建 WebhookConfig + 绑定冒烟任务 ==="
curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/lv_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')
echo "token=${TOKEN:0:8}..."

# 建webhook配置（幂等：已存在则复用）
curl -s -X POST $BASE/api/automation/webhook-configs/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"name\":\"CI实测算仓\",\"repo_url\":\"https://github.com/zcxhawstan/test_platform.git\",\"platform\":\"github\",\"secret\":\"$SECRET\",\"branch_filter\":\"main\"}" > /tmp/lv_cfg.json
if ! $PY -c 'import json,sys; json.load(open("/tmp/lv_cfg.json"))["data"]["id"]' 2>/dev/null; then
  echo "配置已存在，查询获取id"
  curl -s $BASE/api/automation/webhook-configs/ -H "Authorization: Token $TOKEN" > /tmp/lv_cfgs.json
  $PY -c 'import json,shutil; d=json.load(open("/tmp/lv_cfgs.json")); results=d["data"]["results"] if "data" in d else d["results"]; cfg=[c for c in results if "test_platform" in c["repo_url"]][0]; open("/tmp/lv_cfg.json","w").write(json.dumps({"data":cfg}))'
fi
echo "配置OK"

# 找到已有任务并绑定（任务列表是裸分页结构：count/results）
TASKS=$(curl -s $BASE/api/automation/tasks/ -H "Authorization: Token $TOKEN")
echo "$TASKS" > /tmp/lv_tasks.json
TASK_ID=$($PY -c 'import json; d=json.load(open("/tmp/lv_tasks.json")); print(d["results"][0]["id"] if d.get("results") else "")')
CFG_ID=$($PY -c 'import json; print(json.load(open("/tmp/lv_cfg.json"))["data"]["id"])')
echo "task_id=$TASK_ID config_id=$CFG_ID"

curl -s -X PATCH $BASE/api/automation/tasks/$TASK_ID/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"webhook_config_ids\": [$CFG_ID]}" > /tmp/lv_bind.json
echo "绑定响应: $(head -c 120 /tmp/lv_bind.json)"

echo ""
echo "=== 2. 模拟 GitHub push webhook（带正确签名）==="
BODY='{"ref":"refs/heads/main","after":"fake-ci-commit-0001","repository":{"clone_url":"https://github.com/zcxhawstan/test_platform.git","html_url":"https://github.com/zcxhawstan/test_platform"},"pusher":{"name":"hawstan"}}'
SIG=$($PY -c "import hmac, hashlib; print('sha256=' + hmac.new(b'$SECRET', b'''$BODY''', hashlib.sha256).hexdigest())")
echo "$BODY" > /tmp/lv_body.json
curl -s -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' \
  -H "X-GitHub-Event: push" \
  -H "X-Hub-Signature-256: $SIG" \
  -d @/tmp/lv_body.json > /tmp/lv_resp.json
echo "webhook响应: $(cat /tmp/lv_resp.json)"

echo ""
echo "=== 3. 等待celery异步执行，查投递记录与执行历史 ==="
sleep 8
curl -s $BASE/api/automation/webhook-deliveries/ -H "Authorization: Token $TOKEN" > /tmp/lv_del.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/lv_del.json'))
results = d['data']['results'] if 'data' in d else d.get('results', [])
for r in results[:3]:
    print("投递: id=%s event=%s status=%s sha=%s 触发=%s" % (
        r["id"], r["event"], r["status"], (r["commit_sha"] or "")[:12], r["triggered_tasks"]))
EOF

curl -s "$BASE/api/automation/executions/?page_size=3" -H "Authorization: Token $TOKEN" > /tmp/lv_hist.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/lv_hist.json'))
results = d['data']['results'] if 'data' in d else d.get('results', [])
for r in results[:3]:
    print("执行: id=%s trigger=%s sha=%s branch=%s status=%s" % (
        r["id"], r["trigger_source"], (r.get("commit_sha") or "")[:12], r.get("branch"), r["status"]))
EOF

echo ""
echo "=== 4. 篡改签名验证拒绝 ==="
curl -s -o /dev/null -w "错误签名: HTTP %{http_code}\n" -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' \
  -H "X-GitHub-Event: push" \
  -H "X-Hub-Signature-256: sha256=0000000000000000000000000000000000000000000000000000000000000000" \
  -d @/tmp/lv_body.json
