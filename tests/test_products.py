"""产品项目管理模块测试：层级CRUD + 版本用例关联"""
from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from products.models import Product, Project, Version, VersionTestCase
from test_cases.models import TestCase
from django.contrib.auth import get_user_model

User = get_user_model()


class ProductModuleTestBase(DjangoTestCase):
    def _login(self, username='pm-user'):
        self.user = User.objects.create_user(
            username=username, password='x123456', email='p@b.c', role='tester')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client


class TestProductHierarchy(ProductModuleTestBase):
    """三层结构：产品→项目→版本"""

    def test_full_hierarchy_crud(self):
        client = self._login()
        # 产品
        resp = client.post(reverse('product-list'),
                           {'name': '智算卡A100', 'code': 'GPU-A100'}, format='json')
        assert resp.status_code in (200, 201)
        product_id = resp.json()['data']['id']

        # 项目
        resp = client.post(reverse('project-list'),
                           {'product': product_id, 'name': '驱动适配'}, format='json')
        assert resp.status_code in (200, 201)
        project_id = resp.json()['data']['id']

        # 版本
        resp = client.post(reverse('version-list'),
                           {'project': project_id, 'name': 'V1.0'}, format='json')
        assert resp.status_code in (200, 201)
        version_id = resp.json()['data']['id']
        assert Version.objects.get(id=version_id).name == 'V1.0'

    def test_project_name_unique_within_product(self):
        """同一产品下项目名唯一，不同产品可重名"""
        client = self._login()
        p1 = Product.objects.create(name='产品1', code='P1', created_by=self.user)
        p2 = Product.objects.create(name='产品2', code='P2', created_by=self.user)
        r1 = client.post(reverse('project-list'),
                         {'product': p1.id, 'name': '公共项目'}, format='json')
        assert r1.status_code in (200, 201)
        # 同产品重名 → 拒绝
        r2 = client.post(reverse('project-list'),
                         {'product': p1.id, 'name': '公共项目'}, format='json')
        assert r2.status_code == 400
        # 不同产品同名 → 允许
        r3 = client.post(reverse('project-list'),
                         {'product': p2.id, 'name': '公共项目'}, format='json')
        assert r3.status_code in (200, 201)

    def test_version_name_unique_within_project(self):
        """同一项目下版本号唯一"""
        client = self._login()
        product = Product.objects.create(name='产品X', code='PX', created_by=self.user)
        project = Project.objects.create(product=product, name='项目X', created_by=self.user)
        r1 = client.post(reverse('version-list'),
                         {'project': project.id, 'name': 'V2.0'}, format='json')
        assert r1.status_code in (200, 201)
        r2 = client.post(reverse('version-list'),
                         {'project': project.id, 'name': 'V2.0'}, format='json')
        assert r2.status_code == 400

    def test_product_tree(self):
        """树形接口：产品→项目→版本一次拉全"""
        client = self._login()
        product = Product.objects.create(name='产品T', code='PT', created_by=self.user)
        project = Project.objects.create(product=product, name='项目T', created_by=self.user)
        Version.objects.create(project=project, name='V1', created_by=self.user)
        Version.objects.create(project=project, name='V2', created_by=self.user)

        resp = client.get(reverse('product-tree'))
        tree = resp.json()['data']
        assert len(tree) == 1
        assert tree[0]['name'] == '产品T'
        assert len(tree[0]['projects']) == 1
        assert len(tree[0]['projects'][0]['versions']) == 2


class TestVersionCaseBinding(ProductModuleTestBase):
    """版本与用例关联"""

    def setUp(self):
        self.client_ = self._login('bind-user')
        self.product = Product.objects.create(name='产品B', code='PB', created_by=self.user)
        self.project = Project.objects.create(product=self.product, name='项目B', created_by=self.user)
        self.version = Version.objects.create(project=self.project, name='V1.0', created_by=self.user)
        self.case1 = TestCase.create_with_number(
            module='pcie', title='链路训练用例', expected_result='ok', created_by=self.user)
        self.case2 = TestCase.create_with_number(
            module='pcie', title='带宽测试用例', expected_result='ok', created_by=self.user)

    def test_bind_cases_idempotent(self):
        """批量关联用例幂等：重复关联跳过"""
        resp = self.client_.post(
            reverse('version-bind-cases', args=[self.version.id]),
            {'case_ids': [self.case1.id, self.case2.id]}, format='json')
        data = resp.json()['data']
        assert data['created'] == 2

        # 重复绑定
        resp = self.client_.post(
            reverse('version-bind-cases', args=[self.version.id]),
            {'case_ids': [self.case1.id, self.case2.id]}, format='json')
        data = resp.json()['data']
        assert data['created'] == 0
        assert data['skipped'] == 2
        assert VersionTestCase.objects.filter(version=self.version).count() == 2

    def test_list_bind_update_unbind(self):
        """关联列表→状态更新→解绑全流程"""
        # 绑定
        self.client_.post(reverse('version-bind-cases', args=[self.version.id]),
                          {'case_ids': [self.case1.id]}, format='json')
        relation = VersionTestCase.objects.get(version=self.version, test_case=self.case1)

        # 列表（含用例信息）
        resp = self.client_.get(reverse('version-cases', args=[self.version.id]))
        cases = resp.json()['data']
        assert len(cases) == 1
        assert cases[0]['case_number'] == self.case1.case_number
        assert cases[0]['execution_status'] == 'not_run'

        # 更新状态
        resp = self.client_.post(
            reverse('version-update-case-status', args=[self.version.id]),
            {'relation_id': relation.id, 'execution_status': 'passed'}, format='json')
        relation.refresh_from_db()
        assert relation.execution_status == 'passed'

        # 非法状态
        resp = self.client_.post(
            reverse('version-update-case-status', args=[self.version.id]),
            {'relation_id': relation.id, 'execution_status': 'bogus'}, format='json')
        assert resp.status_code == 400

        # 解绑
        resp = self.client_.post(
            reverse('version-unbind-case', args=[self.version.id]),
            {'relation_id': relation.id}, format='json')
        assert VersionTestCase.objects.filter(version=self.version).count() == 0

    def test_case_statistics(self):
        """版本用例执行统计"""
        self.client_.post(reverse('version-bind-cases', args=[self.version.id]),
                          {'case_ids': [self.case1.id, self.case2.id]}, format='json')
        VersionTestCase.objects.filter(version=self.version, test_case=self.case1) \
            .update(execution_status='passed')
        VersionTestCase.objects.filter(version=self.version, test_case=self.case2) \
            .update(execution_status='failed')

        resp = self.client_.get(reverse('version-case-statistics', args=[self.version.id]))
        stats = resp.json()['data']
        assert stats == {'total': 2, 'not_run': 0, 'passed': 1, 'failed': 1, 'blocked': 0}
