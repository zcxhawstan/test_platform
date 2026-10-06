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
    """版本关联的测试用例（含该版本下的执行状态）

    scope 区分两类关联：
    - baseline：版本基线（全量用例集合，版本回归测试的基础）
    - set：属于某个子用例集（TestSet，如冒烟集/回归集——引用基线内的用例）
    同一用例在同 scope 的同一目标（版本或集合）下只保留一条。
    """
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
    scope = models.CharField(max_length=20, default='baseline', verbose_name='关联范围')
    test_set = models.ForeignKey('products.TestSet', on_delete=models.CASCADE,
                                  null=True, blank=True, related_name='set_cases',
                                  verbose_name='所属用例集')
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
        constraints = [
            # 基线：同版本同用例一条
            models.UniqueConstraint(fields=['version', 'test_case'],
                                    condition=models.Q(scope='baseline'),
                                    name='uniq_baseline_version_case'),
            # 集合：同集合同用例一条
            models.UniqueConstraint(fields=['test_set', 'test_case'],
                                    condition=models.Q(scope='set'),
                                    name='uniq_set_case'),
        ]

    def __str__(self):
        return f'{self.test_set or self.version} / {self.test_case.case_number}'


class TestSet(models.Model):
    """子用例集：版本下的命名用例分组（冒烟集、专项回归集等）

    用例来源两种：
    - 引用基线：从版本基线中挑选（引用关系，用例本身仍在基线）
    - 新建同步：在集合中创建新用例后自动加入版本基线（保证基线全量性）
    """
    version = models.ForeignKey(Version, on_delete=models.CASCADE,
                                related_name='test_sets', verbose_name='所属版本')
    name = models.CharField(max_length=100, verbose_name='集合名称')
    description = models.TextField(blank=True, null=True, verbose_name='集合说明')
    created_by = models.ForeignKey(User, on_delete=models.CASCADE, verbose_name='创建人')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='创建时间')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='更新时间')

    class Meta:
        db_table = 'products_test_set'
        verbose_name = '子用例集'
        verbose_name_plural = '子用例集'
        ordering = ['-created_at']
        unique_together = [('version', 'name')]

    def __str__(self):
        return f'{self.version.name} / {self.name}'
