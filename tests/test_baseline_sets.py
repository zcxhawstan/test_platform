"""版本基线 + 子用例集测试"""
from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from products.models import Product, Project, Version, VersionTestCase, TestSet
from test_cases.models import TestCase
from django.contrib.auth import get_user_model

User = get_user_model()


class BaselineSetTestBase(DjangoTestCase):
    def _login(self, username='bs-user'):
        self.user = User.objects.create_user(
            username=username, password='x123456', email='b@b.c', role='tester')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client

    def _make_version(self):
        product = Product.objects.create(name='产品BS', code='PBS', created_by=self.user)
        project = Project.objects.create(product=product, name='项目BS', created_by=self.user)
        version = Version.objects.create(project=project, name='V1.0', created_by=self.user)
        return product, project, version

    def _make_case(self, title, **kw):
        return TestCase.create_with_number(
            module='bs', title=title, expected_result='ok',
            created_by=self.user, **kw)


class TestBaseline(BaselineSetTestBase):
    """版本基线"""

    def test_baseline_bind_and_scope_isolation(self):
        """基线绑定用例；scope隔离（基线与集合互不干扰）"""
        client = self._login()
        _, _, version = self._make_version()
        case = self._make_case('基线用例A')

        # 绑定到基线
        resp = client.post(reverse('version-bind-cases', args=[version.id]),
                           {'case_ids': [case.id]}, format='json')
        assert resp.json()['data']['created'] == 1
        # 基线列表只含baseline
        resp = client.get(reverse('version-cases', args=[version.id]))
        cases = resp.json()['data']
        assert len(cases) == 1
        assert cases[0]['scope'] == 'baseline'

    def test_create_case_in_version_auto_baseline(self):
        """版本下新建用例 → 自动入基线 + 归属挂版本"""
        client = self._login()
        product, project, version = self._make_version()
        resp = client.post(reverse('version-create-case-in-version', args=[version.id]),
                           {'title': '版本新建用例', 'expected_result': 'r',
                            'description': 'd', 'steps': ['1. x']}, format='json')
        assert resp.status_code in (200, 201)
        case = TestCase.objects.get(title='版本新建用例')
        # 归属三联动
        assert case.product_id == product.id
        assert case.project_id == project.id
        assert case.version_id == version.id
        # 已在基线
        assert VersionTestCase.objects.filter(
            version=version, test_case=case, scope='baseline').exists()

    def test_sync_sets_to_baseline(self):
        """集合中的用例同步进基线（已是基线的跳过）"""
        client = self._login()
        _, _, version = self._make_version()
        case_in_baseline = self._make_case('已在基线')
        case_only_in_set = self._make_case('仅集合')

        test_set = TestSet.objects.create(version=version, name='冒烟集', created_by=self.user)
        # case_in_baseline 进基线
        VersionTestCase.objects.create(version=version, test_case=case_in_baseline,
                                       scope='baseline', added_by=self.user)
        # case_only_in_set 仅进集合
        VersionTestCase.objects.create(version=version, test_set=test_set,
                                       test_case=case_only_in_set, scope='set',
                                       added_by=self.user)

        resp = client.post(reverse('version-sync-sets-to-baseline', args=[version.id]), {}, format='json')
        assert resp.json()['data']['synced'] == 1
        # 缺失的那条进了基线
        assert VersionTestCase.objects.filter(
            version=version, test_case=case_only_in_set, scope='baseline').exists()
        # 已在基线的不重复
        assert VersionTestCase.objects.filter(
            version=version, test_case=case_in_baseline, scope='baseline').count() == 1


class TestTestSet(BaselineSetTestBase):
    """子用例集：从基线引入 + 集合内新建同步基线"""

    def test_add_cases_from_baseline_only(self):
        """集合只能引入基线内用例；基线外报错"""
        client = self._login()
        _, _, version = self._make_version()
        in_baseline = self._make_case('基线内')
        not_in_baseline = self._make_case('基线外')
        VersionTestCase.objects.create(version=version, test_case=in_baseline,
                                       scope='baseline', added_by=self.user)

        test_set = TestSet.objects.create(version=version, name='回归集', created_by=self.user)
        # 引入基线内 → 成功
        resp = client.post(reverse('test-set-add-cases', args=[test_set.id]),
                           {'case_ids': [in_baseline.id]}, format='json')
        assert resp.json()['data']['created'] == 1
        # 引入基线外 → 拒绝并提示
        resp = client.post(reverse('test-set-add-cases', args=[test_set.id]),
                           {'case_ids': [not_in_baseline.id]}, format='json')
        assert resp.status_code == 400
        assert '不在版本基线中' in str(resp.content, encoding='utf-8')

    def test_create_case_in_set_syncs_baseline(self):
        """集合内新建用例 → 入集合 + 同步入基线"""
        client = self._login()
        product, project, version = self._make_version()
        test_set = TestSet.objects.create(version=version, name='冒烟集', created_by=self.user)
        resp = client.post(reverse('test-set-create-case', args=[test_set.id]),
                           {'title': '集合新建用例', 'expected_result': 'r'}, format='json')
        assert resp.status_code in (200, 201)
        case = TestCase.objects.get(title='集合新建用例')
        # 在集合
        assert VersionTestCase.objects.filter(
            test_set=test_set, test_case=case, scope='set').exists()
        # 同步进了基线
        assert VersionTestCase.objects.filter(
            version=version, test_case=case, scope='baseline').exists()
        # 用例归属挂版本
        assert case.version_id == version.id

    def test_remove_case_from_set_keeps_baseline(self):
        """从集合移除不影响基线"""
        client = self._login()
        _, _, version = self._make_version()
        case = self._make_case('双归属用例')
        test_set = TestSet.objects.create(version=version, name='冒烟集', created_by=self.user)
        VersionTestCase.objects.create(version=version, test_case=case,
                                       scope='baseline', added_by=self.user)
        rel = VersionTestCase.objects.create(version=version, test_set=test_set,
                                              test_case=case, scope='set', added_by=self.user)
        resp = client.post(reverse('test-set-remove-case', args=[test_set.id]),
                           {'relation_id': rel.id}, format='json')
        assert resp.status_code == 200
        # 集合记录删了，基线还在
        assert not VersionTestCase.objects.filter(
            test_set=test_set, test_case=case, scope='set').exists()
        assert VersionTestCase.objects.filter(
            version=version, test_case=case, scope='baseline').exists()

    def test_set_name_unique_per_version(self):
        """同版本集合名唯一"""
        client = self._login()
        _, _, version = self._make_version()
        r1 = client.post(reverse('test-set-list'),
                         {'version': version.id, 'name': '同名集'}, format='json')
        assert r1.status_code in (200, 201)
        r2 = client.post(reverse('test-set-list'),
                         {'version': version.id, 'name': '同名集'}, format='json')
        assert r2.status_code == 400

    def test_case_product_version_dimension(self):
        """用例创建带产品/项目/版本维度（API侧）"""
        client = self._login()
        product, project, version = self._make_version()
        resp = client.post(reverse('testcase-list'),
                           {'title': '维度用例', 'module': 'dim',
                            'expected_result': 'ok',
                            'product': product.id, 'project': project.id,
                            'version': version.id}, format='json')
        assert resp.status_code in (200, 201)
        case = TestCase.objects.get(title='维度用例')
        assert case.product_id == product.id
        assert case.version_id == version.id
        # 按版本过滤用例
        resp = client.get(reverse('testcase-list'), {'version': version.id})
        titles = [c['title'] for c in resp.json()['data']['results']]
        assert '维度用例' in titles
