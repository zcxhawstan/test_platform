"""
Test case models.
"""

import re

from django.db import models
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction

User = get_user_model()

# 平台统一用例编号规范（与pytest脚本文件名一致）：
#   编号 = pytest脚本文件名本身，如 test_tc_lane_001.py
#   必须以 test_ 开头（pytest自动发现规则）、全小写字母/数字/下划线、以 .py 结尾
#   命名建议：test_<模块>_<序号>，如 test_lane_001.py、test_gpu_smi_010.py
# 编号即脚本名：执行机仓库中按文件名定位脚本，automation_script 存仓库内相对路径（含目录）
CASE_NUMBER_PATTERN = re.compile(r'^test_[a-z0-9_]+\.py$')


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
    # 关联的pytest脚本（执行机仓库内相对路径，如 tests/test_lane_001.py）
    # 编号即脚本文件名；automation_script 记录脚本在仓库中的相对路径（目录部分）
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
        """编号格式校验：即pytest脚本文件名，如 test_lane_001.py"""
        if not case_number or not CASE_NUMBER_PATTERN.match(case_number):
            raise ValueError(
                f'用例编号格式不合法: {case_number}，统一规范为 pytest 脚本文件名：'
                f'test_ 开头、全小写字母/数字/下划线、以 .py 结尾，如 test_lane_001.py')

    @staticmethod
    def case_number_to_script_name(case_number):
        """编号 → pytest脚本文件名（编号即脚本名，恒等返回）"""
        return case_number

    @staticmethod
    def script_to_case_number_candidates(script_name):
        """脚本文件名 → 候选用例编号列表（编号即脚本名，恒等映射）"""
        if CASE_NUMBER_PATTERN.match(script_name):
            return [script_name]
        return []

    @classmethod
    def next_case_number(cls, module):
        """按模块分配下一个编号：test_<模块小写>_<3位序号>.py，跳过已占用序号

        编号 = pytest脚本文件名（pytest只自动发现 test_*.py）。
        并发场景下数据库唯一索引兜底（插入冲突报IntegrityError由调用方处理）。
        """
        module_key = re.sub(r'[^a-z0-9_]', '_', (module or 'mod').lower())
        prefix = f'test_{module_key}_'
        # 已有同前缀编号 → 找最大序号+1；否则从001开始
        existing = cls.objects.filter(case_number__startswith=prefix).values_list('case_number', flat=True)
        max_seq = 0
        for num in existing:
            match = re.match(r'^test_[a-z0-9_]+_(\d+)\.py$', num)
            if match:
                max_seq = max(max_seq, int(match.group(1)))
        return f'{prefix}{max_seq + 1:03d}.py'

    @classmethod
    def create_with_number(cls, module='', case_number=None, **kwargs):
        """创建用例：编号缺省自动分配，提供则校验格式与唯一性

        module 同时会写入对象（避免调用方漏传），可被 kwargs 中的同名键覆盖。
        """
        explicit_number = bool(case_number)
        if explicit_number:
            cls.validate_case_number(case_number)
            if cls.objects.filter(case_number=case_number).exists():
                raise ValueError(f'用例编号已存在: {case_number}')
        else:
            case_number = cls.next_case_number(module)
        kwargs.setdefault('module', module or 'MOD')
        # 用独立保存点处理唯一约束冲突，不破坏调用者的事务。
        try:
            with transaction.atomic():
                return cls.objects.create(case_number=case_number, **kwargs)
        except IntegrityError:
            if explicit_number:
                if cls.objects.filter(case_number=case_number).exists():
                    raise ValueError(f'用例编号已存在: {case_number}')
                raise
            case_number = cls.next_case_number(module)
            with transaction.atomic():
                return cls.objects.create(case_number=case_number, **kwargs)

# 基础配置模型（模块字典）延迟导入避免循环——放在文件尾部
from .dict_models import Module  # noqa: E402,F401
