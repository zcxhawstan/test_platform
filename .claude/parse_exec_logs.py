import json
d = json.load(open('/tmp/lv_exec_logs.json'))['data']
for l in d:
    try:
        msg = json.loads(l['message']).get('message', '')[:110]
    except (json.JSONDecodeError, TypeError):
        msg = str(l['message'])[:110]
    print(f"[{l['level']}] {msg}")
