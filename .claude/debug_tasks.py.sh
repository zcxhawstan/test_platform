#!/bin/bash
# 排查任务列表响应结构
PY=$HOME/test_platform_venv/bin/python
$PY <<'EOF'
import json
d = json.load(open('/tmp/lv_tasks.json'))
print('顶层keys:', list(d.keys()))
if 'data' in d:
    inner = d['data']
    print('data keys:', list(inner.keys()) if isinstance(inner, dict) else type(inner))
    results = inner.get('results', [])
else:
    results = d.get('results', [])
print('任务IDs:', [t['id'] for t in results])
EOF
