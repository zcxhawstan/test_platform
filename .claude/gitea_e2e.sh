#!/bin/bash
# Gitea webhook 实测：模拟 Gitea 的 push 事件（X-Gitea-Event 头 + X-Hub-Signature-256 签名）
set -e
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000
SECRET='gitea-live-secret'

curl -s -X POST $BASE/api/auth/users/login/ -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"Admin@2026"}' > /tmp/lv_login.json
TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')

# 建 gitea 平台配置（幂等）
CFG=$(curl -s -X POST $BASE/api/automation/webhook-configs/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"name\":\"Gitea实测仓\",\"repo_url\":\"http://gitea.local/team/repo.git\",\"platform\":\"gitea\",\"secret\":\"$SECRET\",\"branch_filter\":\"main\"}")
echo "$CFG" > /tmp/gt_cfg.json
CFG_ID=$($PY -c 'import json; d=json.load(open("/tmp/gt_cfg.json")); print(d["data"]["id"] if "data" in d else "")')
if [ -z "$CFG_ID" ]; then
  curl -s $BASE/api/automation/webhook-configs/ -H "Authorization: Token $TOKEN" > /tmp/gt_cfgs.json
  CFG_ID=$($PY -c 'import json; d=json.load(open("/tmp/gt_cfgs.json")); r=d["data"]["results"] if "data" in d else d["results"]; print([c for c in r if c["platform"]=="gitea"][0]["id"])')
fi
echo "gitea config_id=$CFG_ID"

# 建 git 冒烟任务并绑定（本地仓库，验证完整执行链路）
mkdir -p /tmp/tp_gitea_repo
cd /tmp/tp_gitea_repo
git init -q -b main 2>/dev/null
printf 'def test_gitea_ci():\n    assert True\n' > test_ci.py
git add . && git -c user.email=ci@gitea -c user.name=ci commit -qm "gitea ci commit" 2>/dev/null
COMMIT=$(git rev-parse HEAD)
echo "commit: $COMMIT"

TASK=$(curl -s -X POST $BASE/api/automation/tasks/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"name\":\"Gitea冒烟实测\",\"script_source\":\"git\",\"script_path\":\"test_ci.py\",\"git_repo\":\"/tmp/tp_gitea_repo\",\"git_branch\":\"main\",\"environment_id\":1,\"timeout\":60,\"webhook_config_ids\":[$CFG_ID]}")
echo "$TASK" > /tmp/gt_task.json
TASK_ID=$($PY -c 'import json; d=json.load(open("/tmp/gt_task.json")); print(d["data"]["id"] if "data" in d else "ERR")')
echo "task_id=$TASK_ID"
# script_source 是read_only默认git，确认
$PY -c "import json; print('任务script_source:', json.load(open('/tmp/gt_task.json'))['data']['script_source'])"

# 模拟 Gitea push（Gitea格式：X-Gitea-Event + X-Hub-Signature-256）
printf '{"ref":"refs/heads/main","after":"%s","repository":{"clone_url":"http://gitea.local/team/repo.git"}}' "$COMMIT" > /tmp/gt_body.json
SIG=$($PY -c "import hmac, hashlib; print('sha256=' + hmac.new(b'$SECRET', open('/tmp/gt_body.json','rb').read(), hashlib.sha256).hexdigest())")

RESP=$(curl -s -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' \
  -H "X-Gitea-Event: push" \
  -H "X-Hub-Signature-256: $SIG" \
  -d @/tmp/gt_body.json)
echo "webhook响应: $RESP"

sleep 15
echo "=== 执行结果 ==="
curl -s "$BASE/api/automation/executions/?page_size=2" -H "Authorization: Token $TOKEN" > /tmp/gt_hist.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/gt_hist.json'))
results = d['data']['results'] if 'data' in d else d.get('results', [])
for r in results[:2]:
    print("执行: id=%s trigger=%s sha=%s status=%s summary=%s" % (
        r['id'], r['trigger_source'], (r.get('commit_sha') or '')[:10],
        r['status'], r.get('test_summary')))
EOF

echo "=== 错误签名拒绝 ==="
curl -s -o /dev/null -w "HTTP %{http_code}\n" -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' -H "X-Gitea-Event: push" \
  -H "X-Hub-Signature-256: sha256=deadbeef" \
  -d @/tmp/gt_body.json
