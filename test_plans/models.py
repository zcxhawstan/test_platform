"""
Test plan models.
"""

from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class TestPlan(models.Model):
    STATUS_CHOICES = (
        ('draft', '草稿'),
        ('active', '进行中'),
        ('completed', '已完成'),
        ('cancelled', '已取消'),
    )

    name = models.CharField(max_length=200, verbose_name='计划名称')
    description = models.TextField(blank=True, null=True, verbose_name='计划描述')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft', verbose_name='状态')
    # 计划的测试类型声明：手动 / 自动化 / 混合（决定编排时的默认用例类型与执行侧重点）
    PLAN_MODE_CHOICES = (
        ('manual', '手动测试'),
        ('automation', '自动化测试'),
        ('mixed', '手动+自动化'),
    )
    plan_mode = models.CharField(max_length=20, choices=PLAN_MODE_CHOICES, default='manual', verbose_name='测试类型')
    start_date = models.DateField(verbose_name='开始日期')
    end_date = models.DateField(verbose_name='结束日期')
    # 计划可关联产品版本（版本级测试计划）
    version = models.ForeignKey('products.Version', on_delete=models.SET_NULL,
                                null=True, blank=True, related_name='test_plans', verbose_name='关联版本')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='test_plans', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'test_plans'
        verbose_name = '测试计划'
        verbose_name_plural = '测试计划'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status']),
            models.Index(fields=['start_date']),
        ]

    def __str__(self):
        return self.name


class TestPlanCase(models.Model):
    """计划编排项：手动项记录人工执行结果；自动项绑定自动化任务由平台执行

    case_type 区分执行层分流：manual（页面逐条记录）/ automation（celery跑任务并回写）
    """
    CASE_TYPE_CHOICES = (
        ('manual', '手动'),
        ('automation', '自动化'),
    )
    EXECUTION_STATUS_CHOICES = (
        ('not_run', '未执行'),
        ('running', '执行中'),
        ('passed', '通过'),
        ('failed', '失败'),
        ('blocked', '阻塞'),
        ('skipped', '跳过'),
    )

    test_plan = models.ForeignKey(TestPlan, on_delete=models.CASCADE, related_name='plan_cases', verbose_name='测试计划')
    test_case = models.ForeignKey('test_cases.TestCase', on_delete=models.CASCADE, related_name='plan_cases', verbose_name='测试用例')
    case_type = models.CharField(max_length=20, choices=CASE_TYPE_CHOICES, default='manual', verbose_name='用例类型')
    # 自动化项：绑定自动化任务（执行入口）
    automation_task = models.ForeignKey('automation.AutomationTask', on_delete=models.SET_NULL,
                                        null=True, blank=True, related_name='plan_cases',
                                        verbose_name='自动化任务')
    execution_status = models.CharField(max_length=20, choices=EXECUTION_STATUS_CHOICES, default='not_run', verbose_name='执行状态')
    actual_result = models.TextField(blank=True, null=True, verbose_name='实际结果')
    # 自动化项最近一次执行历史（结果回写来源）
    last_execution = models.ForeignKey('automation.ExecutionHistory', on_delete=models.SET_NULL,
                                       null=True, blank=True, related_name='plan_cases',
                                       verbose_name='最近执行')
    executed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, verbose_name='执行人')
    executed_at = models.DateTimeField(null=True, blank=True, verbose_name='执行时间')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'test_plan_cases'
        verbose_name = '测试计划用例'
        verbose_name_plural = '测试计划用例'
        ordering = ['test_plan', 'id']
        unique_together = ['test_plan', 'test_case']
        indexes = [
            models.Index(fields=['execution_status']),
        ]

    def __str__(self):
        return f'{self.test_plan.name} - {self.test_case.title}'
