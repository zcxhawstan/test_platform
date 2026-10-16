"""
基础配置模型：平台级字典（模块等）

模块字典被测试用例、缺陷管理共用，保证统计口径一致。
"""
import re

from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()

# 模块编码规范：小写字母/数字/下划线（与pytest脚本名风格一致，
# 编号自动分配用模块名，编码即脚本名中的模块段）
MODULE_CODE_PATTERN = re.compile(r'^[a-z0-9_]+$')


class Module(models.Model):
    """测试模块字典：测试用例/缺陷共用的模块口径"""
    name = models.CharField(max_length=100, unique=True, verbose_name='模块名称')
    # 编码用于pytest脚本名段（自动分配编号 test_<code>_<序号>.py）
    code = models.CharField(max_length=50, unique=True, verbose_name='模块编码')
    description = models.TextField(blank=True, null=True, verbose_name='模块描述')
    enabled = models.BooleanField(default=True, verbose_name='启用')
    sort_order = models.IntegerField(default=0, verbose_name='排序')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE,
                                    related_name='modules', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'test_cases_module'
        verbose_name = '测试模块'
        verbose_name_plural = '测试模块'
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name

    @staticmethod
    def validate_code(code):
        """编码校验：小写字母/数字/下划线（pytest脚本名风格）"""
        if not code or not MODULE_CODE_PATTERN.match(code):
            raise ValueError(
                f'模块编码格式不合法: {code}，应为小写字母/数字/下划线，'
                f'如 lane、pcie_bw（用于自动分配编号 test_<编码>_<序号>.py）')

    # ---- 关联保护：有在用数据时不可删除 ----
    @property
    def in_use(self):
        from test_cases.models import TestCase
        from defects.models import Defect
        return (TestCase.objects.filter(module=self.name).exists()
                or Defect.objects.filter(module=self.name).exists())

    @property
    def case_count(self):
        from test_cases.models import TestCase
        return TestCase.objects.filter(module=self.name).count()

    @property
    def defect_count(self):
        from defects.models import Defect
        return Defect.objects.filter(module=self.name).count()
