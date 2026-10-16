"""模块字典测试：CRUD + 删除保护 + 下拉数据源"""
from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from test_cases.dict_models import Module
from test_cases.models import TestCase
from django.contrib.auth import get_user_model

User = get_user_model()


class ModuleDictTestBase(DjangoTestCase):
    def _login_admin(self, username='md-admin'):
        self.user = User.objects.create_user(
            username=username, password='x123456', email='m@b.c', role='admin')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client


class TestModuleCRUD(ModuleDictTestBase):
    """模块字典管理"""

    def test_create_module(self):
        client = self._login_admin()
        resp = client.post(reverse('module-list'),
                           {'name': 'PCIE链路', 'code': 'pcie_lane', 'sort_order': 1}, format='json')
        assert resp.status_code in (200, 201)
        data = resp.json()['data']
        assert data['name'] == 'PCIE链路'
        assert data['code'] == 'pcie_lane'
        assert data['enabled'] is True

    def test_code_format_validation(self):
        """编码仅允许小写字母/数字/下划线（pytest脚本名风格）"""
        client = self._login_admin()
        for bad in ['PCIE-LANE', 'Lane', 'pcie lane', 'pcie-lane']:
            resp = client.post(reverse('module-list'),
                               {'name': 'X', 'code': bad}, format='json')
            assert resp.status_code == 400, f'{bad} 应被拒绝'

    def test_delete_protection(self):
        """有关联用例的模块不可删除"""
        client = self._login_admin()
        module = Module.objects.create(name='LANE', code='lane', created_by=self.user)
        TestCase.create_with_number(
            module='LANE', title='用例A', expected_result='ok', created_by=self.user)

        resp = client.delete(reverse('module-detail', args=[module.id]))
        assert resp.status_code == 400
        assert '已被使用' in str(resp.content, encoding='utf-8')
        assert Module.objects.filter(id=module.id).exists()

    def test_delete_unprotected(self):
        """无关联数据的模块可删除"""
        client = self._login_admin()
        module = Module.objects.create(name='X', code='x', created_by=self.user)
        resp = client.delete(reverse('module-detail', args=[module.id]))
        assert resp.status_code == 200
        assert not Module.objects.filter(id=module.id).exists()

    def test_enabled_only_for_dropdown(self):
        """enabled_only=true仅返回启用模块（下拉数据源）"""
        client = self._login_admin()
        Module.objects.create(name='启用模块', code='on_mod', enabled=True, created_by=self.user)
        Module.objects.create(name='停用模块', code='off_mod', enabled=False, created_by=self.user)

        resp = client.get(reverse('module-list'), {'enabled_only': 'true'})
        names = [m['name'] for m in resp.json()['data']]
        assert '启用模块' in names
        assert '停用模块' not in names

    def test_non_admin_cannot_write(self):
        """非管理员只读"""
        tester = User.objects.create_user(
            username='md-tester', password='x123456', email='t@b.c', role='tester')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=tester)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

        resp = client.post(reverse('module-list'),
                           {'name': 'X', 'code': 'x'}, format='json')
        assert resp.status_code == 403
        # 可读
        resp = client.get(reverse('module-list'))
        assert resp.status_code == 200
