# -*- coding: utf-8 -*-
"""存量用例编号迁移为pytest脚本名 + automation_script同步改写"""
import re
from django.db import migrations


def forwards(apps, schema_editor):
    TestCase = apps.get_model('test_cases', 'TestCase')
    for case in TestCase.objects.all():
        old = case.case_number or ''
        # 旧格式 TC-XXX-001 → test_xxx_001.py；已是脚本名格式则不动
        if CASE_NUMBER_PATTERN.match(old):
            continue
        m = re.match(r'^TC-([A-Z0-9_]+)-(\d+)$', old)
        if m:
            module, seq = m.group(1).lower(), m.group(2)
            new = f'test_{module}_{int(seq):03d}.py'
        else:
            # 无法解析的兜底：test_case_<id>.py
            new = f'test_case_{case.id:03d}.py'
        # 冲突保护：重名加后缀
        final, suffix = new, 1
        while TestCase.objects.filter(case_number=final).exclude(id=case.id).exists():
            final = new.replace('.py', f'_{suffix}.py')
            suffix += 1
        case.case_number = final
        # automation_script同步改写文件名部分（目录保留）
        if case.automation_script:
            d, _, fname = case.automation_script.rpartition('/')
            case.automation_script = f'{d}/{final}' if d else final
        case.save(update_fields=['case_number', 'automation_script'])


CASE_NUMBER_PATTERN = re.compile(r'^test_[a-z0-9_]+\.py$')


def backwards(apps, schema_editor):
    """回滚不还原编号（格式反向转换有歧义，回滚以数据为准放弃）"""
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('test_cases', '0005_testcase_automation_script_alter_testcase_priority'),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
