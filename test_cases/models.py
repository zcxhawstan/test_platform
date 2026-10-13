"""
Test case models.
"""

import re

from django.db import models
from django.contrib.auth import get_user_model
from django.db import IntegrityError

User = get_user_model()

# 平台统一用例编号规范（与脚本自动匹配约定严格一致）：
#   TC-<模块>-<3位以上序号>，模块仅允许大写字母/数字/下划线，如 TC-LANE-001
# 对应脚本：test_ + 编号小写 + 连字符转下划线 + .py，如 test_tc_lane_001.py
# 注意：模块段不允许连字符（否则无法反解回编号）
CASE_NUMBER_PATTERN = re.compile(r'^TC-[A-Z0-9_]+-\d{3,}$')


class TestCase(models.Model):
    # 业内规范：P0(最高/紧急) ~ P3(最低)
    PRIORITY_CHOICES = (
        ('P0', 'P0'),
        ('P1', 'P1'),
        ('P2', 'P2'),
        ('P3', 'P3'),
    )

    STATUS_CHOICES = (
        ('draft', '草稿'),
        ('active', '激活'),
        ('archived', '归档'),
    )

    # 全平台唯一（代码层校验唯一性并兜底数据库层唯一索引）
    case_number = models.CharField(max_length=50, unique=True, verbose_name='用例编号')
    title = models.CharField(max_length=200, verbose_name='用例标题')
    description = models.TextField(blank=True, null=True, verbose_name='用例描述')
    module = models.CharField(max_length=100, verbose_name='所属模块')
    priority = models.CharField(max_length=20, choices=PRIORITY_CHOICES, default='P2', verbose_name='优先级')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name='状态')
    preconditions = models.TextField(blank=True, null=True, verbose_name='前置条件')
    steps = models.JSONField(default=list, verbose_name='测试步骤')
    expected_result = models.TextField(verbose_name='预期结果')
    # 产品/项目/版本维度归属（可空：平台级公共用例不挂任何产品线）
    product = models.ForeignKey('products.Product', on_delete=models.SET_NULL,
                                null=True, blank=True, related_name='test_cases', verbose_name='归属产品')
    project = models.ForeignKey('products.Project', on_delete=models.SET_NULL,
                                null=True, blank=True, related_name='test_cases', verbose_name='归属项目')
    version = models.ForeignKey('products.Version', on_delete=models.SET_NULL,
                                null=True, blank=True, related_name='test_cases', verbose_name='归属版本')
    # 关联的pytest脚本（执行机仓库内相对路径，如 tests/test_tc_lane_001.py）
    # 匹配约定：脚本文件名 = test_ + case_number小写（TC-LANE-001 → test_tc_lane_001.py）
    automation_script = models.CharField(max_length=500, blank=True, null=True,
                                         verbose_name='关联脚本路径')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='test_cases', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'test_cases'
        verbose_name = '测试用例'
        verbose_name_plural = '测试用例'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['module']),
            models.Index(fields=['priority']),
            models.Index(fields=['status']),
        ]

    def __str__(self):
        return f'{self.case_number} {self.title}'

    @staticmethod
    def validate_case_number(case_number):
        """编号格式校验：TC-<模块>-<3位以上序号>"""
        if not case_number or not CASE_NUMBER_PATTERN.match(case_number):
            raise ValueError(
                f'用例编号格式不合法: {case_number}，统一规范为 TC-<模块>-<序号(至少3位)>，'
                f'模块仅允许大写字母/数字/下划线，如 TC-LANE-001')

    @staticmethod
    def case_number_to_script_name(case_number):
        """编号 → pytest脚本文件名（平台统一约定）

        TC-LANE-001 → test_tc_lane_001.py
        （pytest只自动发现 test_*.py / *_test.py，所以约定加 test_ 前缀；
        编号中的连字符转下划线、统一小写）
        """
        return 'test_' + case_number.lower().replace('-', '_') + '.py'

    @staticmethod
    def script_to_case_number_candidates(script_name):
        """脚本文件名 → 候选用例编号列表（反向映射，用于导入仓库脚本批量建用例）

        test_tc_lane_001.py → ['TC-LANE-001']
        """
        import re as _re
        match = _re.match(r'^test_tc_(.+)\.py$', script_name)
        if not match:
            return []
        # tc_lane_001 → 按最后一个下划线拆模块与序号，重组统一编号
        parts = match.group(1).rsplit('_', 1)
        if len(parts) != 2 or not parts[1].isdigit():
            return []
        module, seq = parts
        return [f'TC-{module.upper()}-{seq}']

    @classmethod
    def next_case_number(cls, module):
        """按模块分配下一个编号：TC-<模块大写>-<3位序号>，跳过已占用序号

        并发场景下数据库唯一索引兜底（插入冲突报IntegrityError由调用方处理）。
        """
        module_key = re.sub(r'[^A-Z0-9_]', '_', (module or 'MOD').upper())
        prefix = f'TC-{module_key}-'
        # 已有同前缀编号 → 找最大序号+1；否则从001开始
        existing = cls.objects.filter(case_number__startswith=prefix).values_list('case_number', flat=True)
        max_seq = 0
        for num in existing:
            match = re.match(r'^TC-[A-Z0-9_]+-(\d+)$', num)
            if match:
                max_seq = max(max_seq, int(match.group(1)))
        return f'{prefix}{max_seq + 1:03d}'

    @classmethod
    def create_with_number(cls, module='', case_number=None, **kwargs):
        """创建用例：编号缺省自动分配，提供则校验格式与唯一性

        module 同时会写入对象（避免调用方漏传），可被 kwargs 中的同名键覆盖。
        """
        if case_number:
            cls.validate_case_number(case_number)
            if cls.objects.filter(case_number=case_number).exists():
                raise ValueError(f'用例编号已存在: {case_number}')
        else:
            case_number = cls.next_case_number(module)
        # module作为默认值合入kwargs（调用方未显式传module时保证字段有值）
        kwargs.setdefault('module', module or 'MOD')
        # 唯一索引兜底并发竞态：冲突时重试一次自增分配
        try:
            return cls.objects.create(case_number=case_number, **kwargs)
        except IntegrityError:
            if case_number is None:
                raise
            case_number = cls.next_case_number(module)
            return cls.objects.create(case_number=case_number, **kwargs)
