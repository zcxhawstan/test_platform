# -*- coding: utf-8 -*-
"""优先级存量数据迁移：low/medium/high/critical → P3/P2/P1/P0"""
from django.db import migrations


PRIORITY_MAP = {'critical': 'P0', 'high': 'P1', 'medium': 'P2', 'low': 'P3',
                'P0': 'P0', 'P1': 'P1', 'P2': 'P2', 'P3': 'P3'}


def forwards(apps, schema_editor):
    TestCase = apps.get_model('test_cases', 'TestCase')
    for old, new in PRIORITY_MAP.items():
        TestCase.objects.filter(priority=old).update(priority=new)


def backwards(apps, schema_editor):
    TestCase = apps.get_model('test_cases', 'TestCase')
    rev = {'P0': 'critical', 'P1': 'high', 'P2': 'medium', 'P3': 'low'}
    for old, new in rev.items():
        TestCase.objects.filter(priority=old).update(priority=new)


class Migration(migrations.Migration):

    dependencies = [
        ('test_cases', '0003_testcase_product_testcase_project_testcase_version'),
    ]

    operations = [
        # 先放开choices校验（Django不强制DB层，但保险起见分两步改字段再迁移数据）
        migrations.RunPython(forwards, backwards),
    ]
