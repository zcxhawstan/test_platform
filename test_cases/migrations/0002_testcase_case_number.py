# -*- coding: utf-8 -*-
"""为存量用例分配编号的数据迁移：TC-<模块>-<序号>"""
import re

import django.db.models as models
from django.db import migrations


def assign_case_numbers(apps, schema_editor):
    TestCase = apps.get_model('test_cases', 'TestCase')
    for case in TestCase.objects.all().order_by('id'):
        module_key = re.sub(r'[^A-Z0-9_]', '_', (case.module or 'MOD').upper())
        prefix = f'TC-{module_key}-'
        existing = TestCase.objects.filter(case_number__startswith=prefix).values_list('case_number', flat=True)
        max_seq = 0
        for num in existing:
            m = re.match(r'^TC-[A-Z0-9_]+-(\d+)$', num)
            if m:
                max_seq = max(max_seq, int(m.group(1)))
        case.case_number = f'{prefix}{max_seq + 1:03d}'
        case.save(update_fields=['case_number'])


def backwards(apps, schema_editor):
    # 回滚无需处理（字段将随schema回退删除）
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('test_cases', '0001_initial'),
    ]

    operations = [
        # 先加可空字段 → 数据迁移填编号 → 再收紧为非空唯一
        migrations.AddField(
            model_name='testcase',
            name='case_number',
            field=models.CharField(max_length=50, null=True, verbose_name='用例编号'),
        ),
        migrations.RunPython(assign_case_numbers, backwards),
        migrations.AlterField(
            model_name='testcase',
            name='case_number',
            field=models.CharField(max_length=50, unique=True, verbose_name='用例编号'),
        ),
    ]
