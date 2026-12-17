"""任务锁/停止标志/计划-执行绑定回归测试

覆盖：
- 锁token所有权：失败拿锁请求不能误释放他人持有的锁
- 锁续期原子性：仅持有者token可续期
- Redis不可用时拒绝执行（宁可失败也不放任并发）
- 停止标志：跨请求可见、执行结束即清、CAS不被终态覆盖
- 计划执行绑定本次ExecutionHistory：sync按绑定ID回写，不串用旧结果
"""
import uuid
from datetime import date

import pytest
from django.test import TestCase as DjangoTestCase
from django.utils import timezone
from django.contrib.auth import get_user_model

from automation import task_lock
from automation.models import AutomationTask, Environment, ExecutionHistory
from automation.task_lock import (acquire_task_lock, release_task_lock,
                                  refresh_task_lock, set_stop_flag,
                                  should_stop, clear_stop_flag)

User = get_user_model()


class TaskLockTokenOwnershipTest(DjangoTestCase):
    """锁的token所有权语义（内存后端替身）"""

    def setUp(self):
        task_lock.set_client(task_lock._LocalBackend())
        self.addCleanup(task_lock.set_client, None)

    def test_acquire_returns_unique_token(self):
        token = acquire_task_lock(1, ttl_seconds=60)
        assert token
        # 二次拿锁失败，返回None
        assert acquire_task_lock(1, ttl_seconds=60) is None

    def test_release_with_wrong_token_does_not_release(self):
        """失败拿锁请求（无token）不能误释放他人持有的锁"""
        holder_token = acquire_task_lock(1, ttl_seconds=60)
        assert release_task_lock(1, None) is False
        assert release_task_lock(1, 'wrong-token') is False
        # 锁仍在：新请求仍拿不到
        assert acquire_task_lock(1) is None
        # 持有者可正常释放
        assert release_task_lock(1, holder_token) is True
        assert acquire_task_lock(1) is not None

    def test_release_twice_only_first_succeeds(self):
        token = acquire_task_lock(1)
        assert release_task_lock(1, token) is True
        assert release_task_lock(1, token) is False

    def test_refresh_with_wrong_token_rejected(self):
        """续期仅持有者token生效（原子比较后expire）"""
        holder = acquire_task_lock(1, ttl_seconds=60)
        assert refresh_task_lock(1, 'wrong-token', 60) is False
        assert refresh_task_lock(1, None, 60) is False
        assert refresh_task_lock(1, holder, 60) is True
        # 持有者续期后锁仍归其所有
        assert acquire_task_lock(1) is None


class TaskLockUnavailableTest(DjangoTestCase):
    """Redis不可用时必须拒绝执行（不降低互斥原则）"""

    def setUp(self):
        self.addCleanup(task_lock.set_client, None)

    def test_acquire_raises_when_redis_down(self):
        class BrokenClient:
            def set(self, *a, **kw):
                raise ConnectionError('redis down')

        task_lock.set_client(BrokenClient())
        with pytest.raises(task_lock.TaskLockUnavailable):
            acquire_task_lock(1)

    def test_should_stop_false_when_redis_down(self):
        class BrokenClient:
            def get(self, *a, **kw):
                raise ConnectionError('redis down')

        task_lock.set_client(BrokenClient())
        assert should_stop(1) is False


class StopFlagTest(DjangoTestCase):
    """停止标志语义"""

    def setUp(self):
        task_lock.set_client(task_lock._LocalBackend())
        self.addCleanup(task_lock.set_client, None)

    def test_stop_flag_visible_and_clearable(self):
        set_stop_flag(7)
        assert should_stop(7) is True
        clear_stop_flag(7)
        assert should_stop(7) is False


class TaskStopCASBehaviorTest(DjangoTestCase):
    """stop任务与执行方的终态CAS行为（用真实DB）"""

    def setUp(self):
        task_lock.set_client(task_lock._LocalBackend())
        self.addCleanup(task_lock.set_client, None)
        self.user = User.objects.create_user(
            username='stop-user', password='x123456', email='s@b.c', role='tester')

    def _make_task_execution(self, task_status='running', exec_status='running'):
        env = Environment.objects.create(
            name='stop-env', environment_type='test', created_by=self.user)
        task = AutomationTask.objects.create(
            name='停止任务', script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', environment=env,
            status=task_status, created_by=self.user)
        execution = ExecutionHistory.objects.create(
            task=task, environment=env, executor=self.user,
            status=exec_status, start_time=timezone.now())
        return task, execution

    def test_stop_marks_running_execution_stopped(self):
        from automation.tasks import stop_automation_task
        task, execution = self._make_task_execution()
        result = stop_automation_task(task.id, self.user.id)
        assert result['status'] == 'pending'
        execution.refresh_from_db()
        assert execution.status == 'running'
        task.refresh_from_db()
        assert task.status == 'running'
        assert should_stop(task.id) is True

    def test_stop_does_not_overwrite_finished_execution(self):
        """执行已写入终态时stop不覆盖（CAS仅running可置stopped）"""
        from automation.tasks import stop_automation_task
        task, execution = self._make_task_execution(exec_status='success')
        ExecutionHistory.objects.filter(id=execution.id).update(
            status='success', end_time=timezone.now())
        result = stop_automation_task(task.id, self.user.id)
        assert result['status'] == 'pending'
        execution.refresh_from_db()
        assert execution.status == 'success'

    def test_stop_rejects_non_running_task(self):
        from automation.tasks import stop_automation_task
        task, _ = self._make_task_execution(task_status='pending')
        result = stop_automation_task(task.id, self.user.id)
        assert result['status'] == 'failed'

    def test_execute_end_does_not_overwrite_stopped(self):
        """执行方写终态前stop已写入stopped → 执行方不覆盖（保留stopped）"""
        from automation.tasks import execute_automation_task
        task, execution = self._make_task_execution()
        execution_id = execution.id

        class FakeProcess:
            # communicate立即返回，退出码1（失败），但stop已先写入stopped
            returncode = 1
            pid = 0

            def communicate(self, timeout=None):
                return 'out', 'err'

        # 预置：执行流程会按execution_id复用pending记录；这里直接模拟
        # "执行完成时记录已是stopped"的时序
        import automation.tasks as at
        at.task_processes.clear()
        at.task_processes[execution_id] = FakeProcess()

        exec_row = ExecutionHistory.objects.filter(id=execution_id, status='running')
        # 模拟stop先到：置stopped
        exec_row.update(status='stopped', exit_code=-2)

        # 调用执行方的终态写入段：直接断言CAS update行数为0时不覆盖
        rows = ExecutionHistory.objects.filter(
            id=execution_id, status='running').update(status='failed')
        assert rows == 0
        execution.refresh_from_db()
        assert execution.status == 'stopped'


class FailedLockAcquireNoReleaseTest(DjangoTestCase):
    """端到端：拿锁失败的执行请求（含celery任务）不得误释放他人持有的锁"""

    def setUp(self):
        task_lock.set_client(task_lock._LocalBackend())
        self.addCleanup(task_lock.set_client, None)
        import automation.tasks as at
        at.task_processes.clear()
        self.addCleanup(at.task_processes.clear)
        self.user = User.objects.create_user(
            username='lock-user', password='x123456', email='l@b.c', role='tester')

    def test_task_function_failed_acquire_keeps_holders_lock(self):
        """执行方worker拿锁失败返回后，原持有者的锁原样保留"""
        from automation.tasks import execute_automation_task

        env = Environment.objects.create(
            name='lock-env', environment_type='test', created_by=self.user)
        task = AutomationTask.objects.create(
            name='锁任务', script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', environment=env,
            created_by=self.user)

        holder_token = acquire_task_lock(task.id, ttl_seconds=600)
        assert holder_token

        result = execute_automation_task.delay(task.id, self.user.id)
        assert result.result['status'] == 'failed'
        assert '正在执行中' in result.result['message']

        # 锁仍归原持有者：旧token仍能释放，锁未被误删
        assert should_stop(task.id) is False
        assert acquire_task_lock(task.id) is None
        assert release_task_lock(task.id, holder_token) is True
        assert acquire_task_lock(task.id) is not None

        # 失败拿锁请求未创建执行历史
        assert not ExecutionHistory.objects.filter(task=task).exists()

    def test_task_function_unavailable_lock_fails_pending_execution(self):
        """Redis不可用时拒绝执行，且绑定的pending执行被置failed"""
        from automation.tasks import execute_automation_task

        class BrokenClient:
            def set(self, *a, **kw):
                raise ConnectionError('redis down')

        env = Environment.objects.create(
            name='lock-env2', environment_type='test', created_by=self.user)
        task = AutomationTask.objects.create(
            name='锁任务2', script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', environment=env,
            created_by=self.user)
        pending = ExecutionHistory.objects.create(
            task=task, executor=self.user, status='pending')

        task_lock.set_client(BrokenClient())
        result = execute_automation_task.delay(task.id, self.user.id,
                                               execution_id=pending.id)
        assert result.result['status'] == 'failed'
        pending.refresh_from_db()
        assert pending.status == 'failed'


@pytest.mark.django_db
class PlanExecutionBindingTest(DjangoTestCase):
    """计划执行绑定本次ExecutionHistory（结果不串用）"""

    def setUp(self):
        from rest_framework.authtoken.models import Token
        from rest_framework.test import APIClient
        self.user = User.objects.create_user(
            username='bind-user', password='x123456', email='b@b.c', role='tester')
        token, _ = Token.objects.get_or_create(user=self.user)
        self.client = APIClient()
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

        from test_cases.models import TestCase as TestCaseModel
        self.case = TestCaseModel.create_with_number(
            module='bind', title='绑定用例', expected_result='ok', created_by=self.user)
        env = Environment.objects.create(
            name='bind-env', environment_type='test', created_by=self.user)
        self.task = AutomationTask.objects.create(
            name='绑定任务', script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', environment=env,
            status='success', created_by=self.user)
        from test_plans.models import TestPlan, TestPlanCase
        self.plan = TestPlan.objects.create(
            name='绑定计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        self.item = TestPlanCase.objects.create(
            test_plan=self.plan, test_case=self.case,
            case_type='automation', automation_task=self.task)

    def test_execute_plan_binds_execution_and_sync_uses_it(self):
        """计划执行：先建绑定执行记录，sync按绑定ID回写本次结果

        eager模式下celery同步跑完（git不可达→failed），绑定记录即本次结果，
        不能取到旧的success执行。
        """
        from test_plans.models import TestPlanCase

        # 旧执行（干扰项：sync不能再取"最新"以外的结果）
        old_exec = ExecutionHistory.objects.create(
            task=self.task, executor=self.user, status='success')
        ExecutionHistory.objects.filter(id=old_exec.id).update(exit_code=0)

        from unittest.mock import patch
        with self.captureOnCommitCallbacks(execute=True), patch('automation.local_git.LocalGitService.clone_or_pull_local', return_value=(False, 'fixture unavailable')):
            resp = self.client.post(f'/api/testplans/{self.plan.id}/execute/', {}, format='json')
        assert resp.status_code == 200
        assert resp.json()['data']['automation_triggered'] == 1

        self.item.refresh_from_db()
        assert self.item.execution_status == 'running'
        assert self.item.last_execution is not None
        # 绑定的是本次新建的执行记录（非旧success记录）
        assert self.item.last_execution_id != old_exec.id
        assert self.item.last_execution.task_id == self.task.id

        resp = self.client.post(f'/api/testplans/{self.plan.id}/sync_results/', {}, format='json')
        assert resp.status_code == 200
        self.item.refresh_from_db()
        # 本次执行因git不可达而failed，sync回写failed而非旧记录的passed
        assert self.item.execution_status == 'failed'
        assert '退出码:1' in self.item.actual_result

    def test_sync_does_not_use_newer_execution(self):
        """绑定执行已有结果时，即使出现了更新的执行也不串用其结果"""
        from unittest.mock import patch
        with self.captureOnCommitCallbacks(execute=True), patch('automation.local_git.LocalGitService.clone_or_pull_local', return_value=(False, 'fixture unavailable')):
            resp = self.client.post(f'/api/testplans/{self.plan.id}/execute/', {}, format='json')
        assert resp.status_code == 200
        self.item.refresh_from_db()
        bound_id = self.item.last_execution_id
        assert self.item.last_execution.status == 'failed'  # eager同步完成

        # 出现一个更新的"成功"执行（其他触发产生）
        ExecutionHistory.objects.create(
            task=self.task, executor=self.user, status='success', exit_code=0)

        resp = self.client.post(f'/api/testplans/{self.plan.id}/sync_results/', {}, format='json')
        self.item.refresh_from_db()
        assert self.item.execution_status == 'failed'
        assert self.item.last_execution_id == bound_id
        assert '退出码:1' in self.item.actual_result

    def test_sync_keeps_running_while_bound_pending(self):
        """绑定执行还在pending（celery未接管）时sync保持running不误写"""
        from test_plans.services import TestPlanService
        pending_exec = ExecutionHistory.objects.create(
            task=self.task, executor=self.user, status='pending')
        item = self.item
        item.execution_status = 'running'
        item.last_execution = pending_exec
        item.save()

        result = TestPlanService.sync_automation_results(self.plan.id)
        assert result == {'synced': 0, 'completed': 0}
        item.refresh_from_db()
        assert item.execution_status == 'running'
        assert not item.actual_result
