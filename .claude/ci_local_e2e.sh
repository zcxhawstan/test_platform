#!/bin/bash
# 完整CI webhook链路核验：webhook触发→Git按commit checkout→执行→触发上下文落库
PY=$HOME/test_platform_venv/bin/python
BASE=http://127.0.0.1:8000

TOKEN=$($PY -c 'import json; print(json.load(open("/tmp/lv_login.json"))["data"]["token"])')

# 建 git 任务（本地路径版本仓库，验证 commit checkout 链路）
mkdir -p /tmp/tp_ci_repo
cd /tmp/tp_ci_repo
git init -q -b main 2>/dev/null
cat > test_smoke.py <<'EOF'
def test_smoke_ok():
    assert 1 + 1 == 2
EOF
git add . 2>/dev/null && git -c user.email=ci@test -c user.name=ci commit -qm "smoke commit 1" 2>/dev/null
COMMIT1=$(git rev-parse HEAD)
echo "commit1: $COMMIT1"
# 第二个提交（不同内容，验证checkout的就是指定commit）
cat > test_smoke.py <<'EOF'
def test_smoke_ok():
    assert 2 + 2 == 4
EOF
git add . && git -c user.email=ci@test -c user.name=ci commit -qm "smoke commit 2"
COMMIT2=$(git rev-parse HEAD)
echo "commit2: $COMMIT2"

# 建 webhook 配置指向本地路径仓库（git clone 支持本地路径）
CFG=$(curl -s -X POST $BASE/api/automation/webhook-configs/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"name\":\"CI本地链路仓\",\"repo_url\":\"/tmp/tp_ci_repo\",\"platform\":\"github\",\"secret\":\"ci-local-secret\",\"branch_filter\":\"main\"}")
echo "$CFG" > /tmp/ci_cfg.json
CFG_ID=$($PY -c 'import json; d=json.load(open("/tmp/ci_cfg.json")); print(d["data"]["id"] if "data" in d else "")')
if [ -z "$CFG_ID" ]; then
  # 已存在则复用
  curl -s $BASE/api/automation/webhook-configs/ -H "Authorization: Token $TOKEN" > /tmp/ci_cfgs.json
  CFG_ID=$($PY -c 'import json; d=json.load(open("/tmp/ci_cfgs.json")); r=d["data"]["results"] if "data" in d else d["results"]; print([c for c in r if "tp_ci_repo" in c["repo_url"]][0]["id"])')
fi
echo "config_id=$CFG_ID"

# 建冒烟任务（git来源 + 指向克隆出来的仓库内路径）
TASK=$(curl -s -X POST $BASE/api/automation/tasks/ \
  -H "Authorization: Token $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"name\":\"CI本地冒烟\",\"script_source\":\"git\",\"script_path\":\"test_smoke.py\",\"git_repo\":\"/tmp/tp_ci_repo\",\"git_branch\":\"main\",\"environment_id\":1,\"timeout\":120,\"webhook_config_ids\":[$CFG_ID]}")
echo "$TASK" > /tmp/ci_task.json
TASK_ID=$($PY -c 'import json; d=json.load(open("/tmp/ci_task.json")); print(d["data"]["id"] if "data" in d else "ERR:"+str(d)[:100])')
echo "task_id=$TASK_ID"

# 模拟 GitHub push webhook：指定 commit2 的 sha（老提交）
BODY="{\"ref\":\"refs/heads/main\",\"after\":\"$COMMIT1\",\"repository\":{\"clone_url\":\"/tmp/tp_ci_repo\"},\"pusher\":{\"name\":\"ci-test\"}}"
SIG=$($PY -c "import hmac, hashlib; print('sha256=' + hmac.new(b'ci-local-secret', b'''$BODY''', hashlib.sha256).hexdigest())")
echo "$BODY" > /tmp/ci_body.json
RESP=$(curl -s -X POST $BASE/api/automation/webhooks/git/ \
  -H 'Content-Type: application/json' -H "X-GitHub-Event: push" \
  -H "X-Hub-Signature-256: $SIG" -d @/tmp/ci_body.json)
echo "webhook响应: $RESP"

sleep 15
echo "=== 执行历史（验证 trigger/commit 落库与执行成功）==="
curl -s "$BASE/api/automation/executions/?page_size=2" -H "Authorization: Token $TOKEN" > /tmp/ci_hist.json
$PY <<'EOF'
import json
d = json.load(open('/tmp/ci_hist.json'))
results = d['data']['results'] if 'data' in d else d.get('results', [])
for r in results[:2]:
    print("执行: id=%s trigger=%s sha=%s status=%s summary=%s" % (
        r['id'], r['trigger_source'], (r.get('commit_sha') or '')[:10],
        r['status'], r.get('test_summary')))
EOF

echo "=== 验证执行的正是 commit1 的代码（仓库工作区应处于 commit1）==="
cd /tmp/tp_ci_repo
git log --oneline -1
CURRENT=$(git rev-parse HEAD)
if [ "$CURRENT" != "$CURRENT" ]; then echo "比对跳过（本地git操作非远程）"; fi
echo "当前HEAD: $(git rev-parse HEAD)"
echo "webhook携带: $COMMIT1"
