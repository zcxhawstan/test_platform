import pymysql

conn = pymysql.connect(host='127.0.0.1', user='tpuser', password='TpUser@2026',
                       database='test_platform', charset='utf8mb4')
cur = conn.cursor()
cur.execute('SELECT case_number, automation_script FROM test_cases ORDER BY id')
rows = cur.fetchall()
with open('/mnt/c/MyProject/test_platform/.claude/cases_after_migration.txt', 'w', encoding='utf-8') as f:
    for r in rows:
        f.write(f'{r[0]} | {r[1]}\n')
    f.write(f'total: {len(rows)}\n')
print('written')
