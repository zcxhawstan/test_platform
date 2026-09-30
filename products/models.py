"""
产品项目管理模型：产品 → 项目 → 版本 → 关联测试用例

层级说明：
- Product（产品）：顶层，如"XX算力卡"
- Project（子项目）：产品下的业务子项，如"驱动适配"、"PCIe链路"
- Version（子版本）：项目的迭代版本，如"V1.0"、"V2.3-RC1"
- VersionTestCase：版本与测试用例的关联（含执行状态）
"""
from django.db import models
from django.contrib.auth import get_user_model

User = get_user_model()


class Product(models.Model):
    """产品"""
    STATUS_CHOICES = (
        ('active', '进行中'),
        ('maintenance', '维护中'),
        ('eol', '已停产'),
    )

    name = models.CharField(max_length=100, unique=True, verbose_name='产品名称')
    code = models.CharField(max_length=50, unique=True, verbose_name='产品编码')
    description = models.TextField(blank=True, null=True, verbose_name='产品描述')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', verbose_name='状态')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='products', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'products_product'
        verbose_name = '产品'
        verbose_name_plural = '产品'
        ordering = ['-created_at']

    def __str__(self):
        return self.name


class Project(models.Model):
    """子项目（隶属产品）"""
    STATUS_CHOICES = (
        ('active', '进行中'),
        ('suspended', '已暂停'),
        ('completed', '已完成'),
    )

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='projects', verbose_name='所属产品')
    name = models.CharField(max_length=100, verbose_name='项目名称')
    description = models.TextField(blank=True, null=True, verbose_name='项目描述')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active', verbose_name='状态')
    owner = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                              related_name='owned_projects', verbose_name='项目负责人')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='projects', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'products_project'
        verbose_name = '子项目'
        verbose_name_plural = '子项目'
        ordering = ['-created_at']
        # 同一产品下项目名唯一
        unique_together = [('product', 'name')]

    def __str__(self):
        return f'{self.product.name} / {self.name}'


class Version(models.Model):
    """子版本（隶属项目）"""
    STATUS_CHOICES = (
        ('planning', '规划中'),
        ('testing', '测试中'),
        ('released', '已发布'),
        ('archived', '已归档'),
    )

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='versions', verbose_name='所属项目')
    name = models.CharField(max_length=50, verbose_name='版本号')
    description = models.TextField(blank=True, null=True, verbose_name='版本说明')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planning', verbose_name='状态')
    release_date = models.DateField(null=True, blank=True, verbose_name='计划发布日期')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, related_name='versions', verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'products_version'
        verbose_name = '子版本'
        verbose_name_plural = '子版本'
        ordering = ['-created_at']
        # 同一项目下版本号唯一
        unique_together = [('project', 'name')]

    def __str__(self):
        return f'{self.project.name} / {self.name}'


class VersionTestCase(models.Model):
    """版本关联的测试用例（含该版本下的执行状态）"""
    EXECUTION_STATUS_CHOICES = (
        ('not_run', '未执行'),
        ('passed', '通过'),
        ('failed', '失败'),
        ('blocked', '阻塞'),
    )

    version = models.ForeignKey(Version, on_delete=models.CASCADE,
                                related_name='version_cases', verbose_name='版本')
    test_case = models.ForeignKey('test_cases.TestCase', on_delete=models.CASCADE,
                                  related_name='version_cases', verbose_name='测试用例')
    execution_status = models.CharField(max_length=20, choices=EXECUTION_STATUS_CHOICES,
                                        default='not_run', verbose_name='执行状态')
    note = models.CharField(max_length=500, blank=True, default='', verbose_name='备注')
    added_by = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='添加人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='关联时间')

    class Meta:
        db_table = 'products_version_test_case'
        verbose_name = '版本用例关联'
        verbose_name_plural = '版本用例关联'
        ordering = ['test_case__case_number']
        unique_together = [('version', 'test_case')]

    def __str__(self):
        return f'{self.version} / {self.test_case.case_number}'
