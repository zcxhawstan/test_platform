import openpyxl
import json
import sys

wb = openpyxl.load_workbook(r'C:\MyProject\test_platform\demon\测试用例导入模板.xlsx')
ws = wb.active
tpl = [c.value for c in ws[1]]
with open(r'C:\MyProject\test_platform\.claude\tpl_headers.txt', 'w', encoding='utf-8') as f:
    json.dump(tpl, f, ensure_ascii=False)
print('written')
