"""用例脚本自动匹配测试（命名约定 + 多路径聚合 + 匹配服务逻辑）"""
from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from test_cases.models import TestCase
from test_cases.script_match import ScriptMatchService
from automation.models import Environment, AutomationTask
from django.contrib.auth import get_user_model

User = get_user_model()


class ScriptNamingTest(DjangoTestCase):
    """命名约定的双向映射（统一规范：模块仅大写字母/数字/下划线）"""

    def test_case_number_to_script_name(self):
        assert TestCase.case_number_to_script_name('TC-LANE-001') == 'test_tc_lane_001.py'
        assert TestCase.case_number_to_script_name('TC-GPU_SMI-010') == 'test_tc_gpu_smi_010.py'

    def test_script_to_case_number(self):
        """脚本名反解用例编号（用于扫描仓库批量建用例）"""
        assert TestCase.script_to_case_number_candidates('test_tc_lane_001.py') == ['TC-LANE-001']
        # 非约定命名返回空
        assert TestCase.script_to_case_number_candidates('test_login.py') == []
        assert TestCase.script_to_case_number_candidates('utils.py') == []

    def test_round_trip_strict_reversible(self):
        """编号→脚本→编号 round-trip 严格可逆（统一规范后无歧义）"""
        for cn in ['TC-LANE-001', 'TC-GPU_SMI-010', 'TC-MOD1-001', 'TC-C2C_SYS-001']:
            script = TestCase.case_number_to_script_name(cn)
            assert TestCase.script_to_case_number_candidates(script) == [cn], \
                f'{cn} round-trip 不一致'

    def test_old_format_with_hyphen_module_rejected(self):
        """旧格式（模块段含连字符）不再支持——统一规范"""
        try:
            TestCase.validate_case_number('TC-C2C-SYS-001')
            raise AssertionError('旧格式应被拒绝')
        except ValueError:
            pass
        try:
            TestCase.validate_case_number('TC-PCIE-BW-001')
            raise AssertionError('旧格式应被拒绝')
        except ValueError:
            pass


class MockSSH:
    """模拟SSH执行：预置文件列表响应find命令（支持通配符名）"""

    def __init__(self, files_in_repo):
        self.files = files_in_repo

    def execute_command(self, cmd):
        import fnmatch
        import re
        m = re.search(r"-name '([^']+)'", cmd)
        if not m:
            return True, '', None
        wanted = m.group(1)
        # find按basename匹配（fnmatch不处理路径斜杠，所以对文件名匹配）
        hits = [f'/opt/automation/repos/MockRepo/{f}'
                for f in self.files
                if fnmatch.fnmatch(f.rsplit('/', 1)[-1], wanted)]
        return True, '\n'.join(hits), None


class ScriptMatchServiceTest(DjangoTestCase):
    """匹配服务：唯一命中/缺失/多候选"""

    def test_match_cases_all_scenarios(self):
        ssh = MockSSH([
            'tests/test_tc_lane_001.py',
            'tests/test_tc_bw_002.py',
            'sub/test_tc_bw_002.py',       # 多候选
            # TC-PCIE-003 无脚本
        ])
        result = ScriptMatchService.match_cases(
            ssh, '/opt/automation/repos/MockRepo',
            ['TC-LANE-001', 'TC-BW-002', 'TC-PCIE-003'])

        assert result['matched']['TC-LANE-001'] == 'tests/test_tc_lane_001.py'
        assert result['matched']['TC-BW-002'] == 'tests/test_tc_bw_002.py'  # 取第一个
        assert 'TC-PCIE-003' in result['missing']
        assert set(result['ambiguous']['TC-BW-002']) == {
            'tests/test_tc_bw_002.py', 'sub/test_tc_bw_002.py'}

    def test_scan_repository(self):
        ssh = MockSSH([
            'tests/test_tc_lane_001.py',
            'tests/test_tc_bw_002.py',
            'tests/conftest.py',           # 非约定命名
            'tests/test_login.py',        # 非tc编号命名
        ])
        scans, err = ScriptMatchService.scan_repository_scripts(
            ssh, '/opt/automation/repos/MockRepo')
        assert err is None
        # 只扫约定命名的脚本
        assert len(scans) == 2
        # 反解出用例编号
        by_path = dict(scans)
        assert by_path['tests/test_tc_lane_001.py'] == ['TC-LANE-001']


class BuildScriptPathTest(DjangoTestCase):
    """任务按用例集聚合脚本路径"""

    def _login(self):
        self.user = User.objects.create_user(
            username='bp-user', password='x123456', email='b@b.c', role='tester')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client

    def test_build_from_matched_cases(self):
        """三个已匹配用例 → script_path聚合为空格分隔的pytest路径"""
        client = self._login()
        env = Environment.objects.create(
            name='env', environment_type='test',
            executor_ip='1.2.3.4', executor_port=22, executor_username='root',
            docker_image='python:3.11', created_by=self.user)
        task = AutomationTask.objects.create(
            name='聚合任务', script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', git_branch='main',
            environment=env, created_by=self.user)

        c1 = TestCase.create_with_number(
            module='lane', title='用例A', expected_result='ok', created_by=self.user,
            automation_script='tests/test_tc_lane_001.py')
        c2 = TestCase.create_with_number(
            module='bw', title='用例B', expected_result='ok', created_by=self.user,
            automation_script='pcie/test_tc_bw_001.py')
        c3 = TestCase.create_with_number(
            module='x', title='未匹配用例', expected_result='ok', created_by=self.user)

        resp = client.post(
            reverse('automation-task-build-script-path-from-cases', args=[task.id]),
            {'case_ids': [c1.id, c2.id, c3.id]}, format='json')
        data = resp.json()['data']
        assert data['matched_count'] == 2
        assert data['script_path'] == 'tests/test_tc_lane_001.py pcie/test_tc_bw_001.py'
        assert data['missing'] == [c3.case_number]
        task.refresh_from_db()
        assert task.script_path == 'tests/test_tc_lane_001.py pcie/test_tc_bw_001.py'

    def test_all_unmatched_rejected(self):
        """全部未匹配 → 拒绝并提示"""
        client = self._login()
        env = Environment.objects.create(
            name='env2', environment_type='test',
            executor_ip='1.2.3.4', executor_port=22, executor_username='root',
            docker_image='python:3.11', created_by=self.user)
        task = AutomationTask.objects.create(
            name='空任务', script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', environment=env, created_by=self.user)
        c = TestCase.create_with_number(
            module='m', title='未匹配', expected_result='ok', created_by=self.user)

        resp = client.post(
            reverse('automation-task-build-script-path-from-cases', args=[task.id]),
            {'case_ids': [c.id]}, format='json')
        assert resp.status_code == 400
