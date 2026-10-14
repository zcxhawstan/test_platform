"""测试用例导入/编号规则测试"""
import openpyxl
from io import BytesIO

from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from test_cases.models import TestCase
from django.contrib.auth import get_user_model

User = get_user_model()


def build_excel(rows, headers=None):
    """生成内存xlsx（rows为list of list）"""
    headers = headers or ['模块', '用例编号', '用例名称', '用例说明', '前置条件',
                          '优先级', '测试步骤', '预期结果', '测试数据来源']
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(headers)
    for r in rows:
        ws.append(r)
    bio = BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio


class ImportAndNumberTestBase(DjangoTestCase):
    """公共：登录并返回带token的APIClient"""

    def _login(self, username='tc-user'):
        self.user = User.objects.create_user(
            username=username, password='x123456', email='t@b.c', role='tester')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client


class TestImportExcel(ImportAndNumberTestBase):
    """导入接口测试"""

    def test_import_with_template_rows(self):
        """用模板同构数据导入：编号留空自动分配、创建人自动填充"""
        client = self._login()
        f = build_excel([
            ['c2c_sys', '', '验证登录', '描述A', '已部署', '高',
             '1. 打开登录页\n2. 输入账号', '登录成功', 'test_user'],
            ['c2c_sys', '', '验证登出', '', '', 'P2', '1. 点击登出', '回到登录页', ''],
        ])
        resp = client.post(reverse('testcase-import-excel'),
                           {'file': f}, format='multipart')
        assert resp.status_code == 200
        data = resp.json()['data']
        assert data['count'] == 2
        assert data['errors'] == []
        cases = TestCase.objects.order_by('id')
        assert cases.count() == 2
        first = cases.first()
        # 编号自动分配且符合业内规范
        assert first.case_number == 'test_c2c_sys_001.py'
        # 创建人自动取登录用户
        assert first.created_by == self.user
        # 优先级中文映射
        assert first.priority == 'P1'
        assert cases.last().priority == 'P2'
        # 步骤按行拆分
        assert first.steps == ['1. 打开登录页', '2. 输入账号']

    def test_import_explicit_number_conflict_rejected(self):
        """填写编号：与已有冲突的行失败并报行号，其余行正常"""
        client = self._login()
        f1 = build_excel([['mod1', 'test_mod1_001.py', '用例A', '', '', '', '', '结果', '']])
        resp = client.post(reverse('testcase-import-excel'),
                           {'file': f1}, format='multipart')
        assert resp.status_code == 200

        # 同编号再导入 → 该行失败
        f2 = build_excel([
            ['mod1', 'test_mod1_001.py', '用例B', '', '', '', '', '结果', ''],
            ['mod1', 'test_mod1_002.py', '用例C', '', '', '', '', '结果', ''],
        ])
        resp = client.post(reverse('testcase-import-excel'),
                           {'file': f2}, format='multipart')
        data = resp.json()['data']
        assert data['count'] == 1
        assert len(data['errors']) == 1
        assert data['errors'][0]['row'] == 2  # Excel行号（含表头）
        assert 'test_mod1_001.py' in data['errors'][0]['reason']

    def test_import_bad_number_format(self):
        """编号格式不合法报错"""
        client = self._login()
        f = build_excel([['mod1', 'BADNUM', '用例D', '', '', '', '', '结果', '']])
        resp = client.post(reverse('testcase-import-excel'),
                           {'file': f}, format='multipart')
        data = resp.json()['data']
        assert data['count'] == 0
        assert '格式不合法' in data['errors'][0]['reason']

    def test_import_auto_number_continues_sequence(self):
        """自动分配编号在已有编号后连续递增"""
        client = self._login()
        f1 = build_excel([
            ['lane', '', '用例1', '', '', '', '', 'r', ''],
            ['lane', '', '用例2', '', '', '', '', 'r', ''],
            ['lane', '', '用例3', '', '', '', '', 'r', ''],
        ])
        client.post(reverse('testcase-import-excel'), {'file': f1}, format='multipart')
        numbers = list(TestCase.objects.filter(module='lane')
                       .order_by('case_number').values_list('case_number', flat=True))
        assert numbers == ['test_lane_001.py', 'test_lane_002.py', 'test_lane_003.py']

    def test_template_download_and_roundtrip(self):
        """模板下载 → 回环导入验证"""
        client = self._login()
        resp = client.get(reverse('testcase-import-template'))
        assert resp.status_code == 200
        assert 'test_case_import_template.xlsx' in resp['Content-Disposition']

        # 下载的模板直接导入（含示例行）
        content = b''.join(resp.streaming_content) if hasattr(resp, 'streaming_content') else resp.getvalue()
        bio = BytesIO(content)
        wb = openpyxl.load_workbook(bio)
        assert wb.sheetnames[0] == '测试用例'
        assert wb.sheetnames[1] == '填写说明'

        # 模板回环导入：示例行应成功导入（编号test_demo_001.py）
        bio.seek(0)
        resp = client.post(reverse('testcase-import-excel'),
                           {'file': bio}, format='multipart')
        assert resp.status_code == 200
        assert resp.json()['data']['count'] == 1
        assert TestCase.objects.filter(case_number='test_demo_001.py').exists()


class TestCaseNumberRules(ImportAndNumberTestBase):
    """编号规则：API创建与手动修改"""

    def test_create_without_number_auto_assigns(self):
        """创建不传编号 → 自动分配"""
        client = self._login()
        resp = client.post(reverse('testcase-list'),
                           {'title': '用例X', 'module': 'gpu',
                            'expected_result': 'ok'}, format='json')
        assert resp.status_code in (200, 201)
        assert TestCase.objects.get(title='用例X').case_number == 'test_gpu_001.py'

    def test_create_with_explicit_unique_number(self):
        """创建传唯一编号 → 使用传入值"""
        client = self._login()
        resp = client.post(reverse('testcase-list'),
                           {'title': '用例Y', 'module': 'gpu',
                            'case_number': 'test_gpu_100.py', 'expected_result': 'ok'},
                           format='json')
        assert resp.status_code in (200, 201)
        assert TestCase.objects.get(title='用例Y').case_number == 'test_gpu_100.py'

    def test_create_duplicate_number_rejected(self):
        """创建传重复编号 → 拒绝"""
        client = self._login()
        client.post(reverse('testcase-list'),
                    {'title': 'A1', 'module': 'gpu',
                     'case_number': 'test_gpu_200.py', 'expected_result': 'ok'}, format='json')
        resp = client.post(reverse('testcase-list'),
                           {'title': 'A2', 'module': 'gpu',
                            'case_number': 'test_gpu_200.py', 'expected_result': 'ok'},
                           format='json')
        assert resp.status_code == 400
        assert '已存在' in str(resp.content, encoding='utf-8')

    def test_update_number_keeps_unique(self):
        """手动改编号 → 唯一性校验生效（排除自身）"""
        client = self._login()
        client.post(reverse('testcase-list'),
                    {'title': 'B1', 'module': 'gpu', 'expected_result': 'ok'},
                    format='json')
        case_id = TestCase.objects.get(title='B1').id
        # 改成合法新编号
        resp = client.patch(reverse('testcase-detail', args=[case_id]),
                            {'case_number': 'test_gpu_300.py'}, format='json')
        assert resp.status_code == 200
        # 改成与他人冲突
        client.post(reverse('testcase-list'),
                    {'title': 'C1', 'module': 'gpu',
                     'case_number': 'test_gpu_301.py', 'expected_result': 'ok'}, format='json')
        resp = client.patch(reverse('testcase-detail', args=[case_id]),
                            {'case_number': 'test_gpu_301.py'}, format='json')
        assert resp.status_code == 400
        # 改回自己原值（不冲突）
        resp = client.patch(reverse('testcase-detail', args=[case_id]),
                            {'case_number': 'test_gpu_300.py'}, format='json')
        assert resp.status_code == 200
