"""用例脚本自动匹配测试（编号=pytest脚本文件名 + 多路径聚合 + 匹配服务逻辑）"""
from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient

from test_cases.models import TestCase
from test_cases.script_match import ScriptMatchService
from automation.models import Environment, AutomationTask
from django.contrib.auth import get_user_model

User = get_user_model()


class ScriptNamingTest(DjangoTestCase):
    """编号即脚本文件名（恒等映射）"""

    def test_case_number_to_script_name(self):
        # 编号即脚本名，恒等返回
        assert TestCase.case_number_to_script_name('test_lane_001.py') == 'test_lane_001.py'
        assert TestCase.case_number_to_script_name('test_gpu_smi_010.py') == 'test_gpu_smi_010.py'

    def test_script_to_case_number(self):
        """脚本名即用例编号（恒等候选）"""
        assert TestCase.script_to_case_number_candidates('test_lane_001.py') == ['test_lane_001.py']
        # 非pytest命名返回空
        assert TestCase.script_to_case_number_candidates('conftest.py') == []
        assert TestCase.script_to_case_number_candidates('utils.py') == []
        assert TestCase.script_to_case_number_candidates('helpers.py') == []

    def test_round_trip_identity(self):
        """编号→脚本→编号恒等（编号即脚本名）"""
        for cn in ['test_lane_001.py', 'test_gpu_smi_010.py',
                   'test_mod1_001.py', 'test_c2c_sys_001.py']:
            script = TestCase.case_number_to_script_name(cn)
            assert script == cn
            assert TestCase.script_to_case_number_candidates(script) == [cn]

    def test_old_tc_format_rejected(self):
        """旧TC-格式编号不再支持——统一为pytest脚本名"""
        for old in ['TC-LANE-001', 'TC-GPU_SMI-010', 'TC-C2C-SYS-001']:
            try:
                TestCase.validate_case_number(old)
                raise AssertionError(f'{old} 旧格式应被拒绝')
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
    """匹配服务：唯一命中/缺失/多候选（编号即文件名）"""

    def test_match_cases_all_scenarios(self):
        ssh = MockSSH([
            'tests/test_lane_001.py',
            'tests/test_bw_002.py',
            'sub/test_bw_002.py',       # 多候选
            # test_pcie_003.py 无脚本
        ])
        result = ScriptMatchService.match_cases(
            ssh, '/opt/automation/repos/MockRepo',
            ['test_lane_001.py', 'test_bw_002.py', 'test_pcie_003.py'])

        assert result['matched']['test_lane_001.py'] == 'tests/test_lane_001.py'
        assert result['matched']['test_bw_002.py'] == 'tests/test_bw_002.py'  # 取第一个
        assert 'test_pcie_003.py' in result['missing']
        assert set(result['ambiguous']['test_bw_002.py']) == {
            'tests/test_bw_002.py', 'sub/test_bw_002.py'}

    def test_scan_repository(self):
        ssh = MockSSH([
            'tests/test_lane_001.py',
            'tests/test_bw_002.py',
            'tests/conftest.py',           # pytest配置文件，非用例
            'tests/helpers.py',            # 非test_前缀
        ])
        scans, err = ScriptMatchService.scan_repository_scripts(
            ssh, '/opt/automation/repos/MockRepo')
        assert err is None
        # 只扫 test_*.py 且通过编号校验的脚本
        by_path = dict((p, c) for p, c in scans)
        assert by_path['tests/test_lane_001.py'] == ['test_lane_001.py']
        assert by_path['tests/test_bw_002.py'] == ['test_bw_002.py']
        assert 'tests/conftest.py' not in by_path
        assert len(scans) == 2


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
            case_number='test_lane_001.py', automation_script='tests/test_lane_001.py')
        c2 = TestCase.create_with_number(
            module='bw', title='用例B', expected_result='ok', created_by=self.user,
            case_number='test_bw_001.py', automation_script='pcie/test_bw_001.py')
        c3 = TestCase.create_with_number(
            module='x', title='未匹配用例', expected_result='ok', created_by=self.user)

        resp = client.post(
            reverse('automation-task-build-script-path-from-cases', args=[task.id]),
            {'case_ids': [c1.id, c2.id, c3.id]}, format='json')
        data = resp.json()['data']
        assert data['matched_count'] == 2
        assert data['script_path'] == 'tests/test_lane_001.py pcie/test_bw_001.py'
        assert data['missing'] == [c3.case_number]
        task.refresh_from_db()
        assert task.script_path == 'tests/test_lane_001.py pcie/test_bw_001.py'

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
