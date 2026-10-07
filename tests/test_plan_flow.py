"""测试计划模块：手动+自动化统一编排/分流执行/结果聚合"""
from django.test import TestCase as DjangoTestCase
from django.urls import reverse
from rest_framework.test import APIClient
from datetime import date

from test_plans.models import TestPlan, TestPlanCase
from test_cases.models import TestCase
from products.models import Product, Project, Version
from automation.models import Environment
from automation.models import AutomationTask
from django.contrib.auth import get_user_model

User = get_user_model()


class PlanFlowTestBase(DjangoTestCase):
    def _login(self, username='plan-user'):
        self.user = User.objects.create_user(
            username=username, password='x123456', email='p@b.c', role='tester')
        from rest_framework.authtoken.models import Token
        token, _ = Token.objects.get_or_create(user=self.user)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        return client

    def _make_case(self, title):
        return TestCase.create_with_number(
            module='pln', title=title, expected_result='ok', created_by=self.user)

    def _make_automation_task(self, name='冒烟任务'):
        env = Environment.objects.create(
            name='env', environment_type='test',
            executor_ip='1.2.3.4', executor_port=22, executor_username='root',
            docker_image='python:3.11', created_by=self.user)
        return AutomationTask.objects.create(
            name=name, script_source='git', script_path='tests/',
            git_repo='https://git.local/x/y.git', environment=env, created_by=self.user)


class TestPlanOrchestration(PlanFlowTestBase):
    """编排：手动/自动统一入计划"""

    def test_create_plan_with_version(self):
        """计划关联产品版本"""
        client = self._login()
        product = Product.objects.create(name='产品P', code='PP', created_by=self.user)
        project = Project.objects.create(product=product, name='项目P', created_by=self.user)
        version = Version.objects.create(project=project, name='V1', created_by=self.user)

        resp = client.post(reverse('testplan-list'),
                           {'name': 'V1测试计划', 'start_date': '2026-10-01',
                            'end_date': '2026-10-15', 'version': version.id}, format='json')
        assert resp.status_code in (200, 201)
        plan = TestPlan.objects.get(name='V1测试计划')
        assert plan.version_id == version.id
        # 序列化带产品/版本名
        data = resp.json()['data']
        assert data['version_name'] == 'V1'
        assert data['product_name'] == '产品P'

    def test_add_manual_and_automation_cases(self):
        """同一计划混排手动+自动用例"""
        client = self._login()
        plan = TestPlan.objects.create(
            name='混合计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        case1 = self._make_case('手动用例')
        case2 = self._make_case('自动用例')
        task = self._make_automation_task()

        # 手动项
        resp = client.post(reverse('testplan-add-cases', args=[plan.id]),
                           {'test_case_ids': [case1.id], 'case_type': 'manual'}, format='json')
        assert resp.json()['data']['count'] == 1
        # 自动化项（绑任务）
        resp = client.post(reverse('testplan-add-cases', args=[plan.id]),
                           {'test_case_ids': [case2.id], 'case_type': 'automation',
                            'automation_task_id': task.id}, format='json')
        assert resp.json()['data']['count'] == 1

        plan.refresh_from_db()
        item_manual = plan.plan_cases.get(test_case=case1)
        item_auto = plan.plan_cases.get(test_case=case2)
        assert item_manual.case_type == 'manual'
        assert item_auto.case_type == 'automation'
        assert item_auto.automation_task_id == task.id

    def test_automation_requires_task(self):
        """自动化项不绑任务 → 拒绝"""
        client = self._login()
        plan = TestPlan.objects.create(
            name='校验计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        case = self._make_case('无任务自动用例')
        resp = client.post(reverse('testplan-add-cases', args=[plan.id]),
                           {'test_case_ids': [case.id], 'case_type': 'automation'}, format='json')
        assert resp.status_code == 400
        assert '必须绑定自动化任务' in str(resp.content, encoding='utf-8')


class TestPlanExecutionFlow(PlanFlowTestBase):
    """执行分流与结果聚合（celery eager模式）"""

    def test_execute_plan_splits_streams(self):
        """计划执行：手动项不动，自动化项触发任务（eager同步跑完）"""
        client = self._login('plan-exec')
        plan = TestPlan.objects.create(
            name='执行计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        manual_case = self._make_case('手动A')
        auto_case = self._make_case('自动A')
        task = self._make_automation_task('远端任务')  # 远程IP不可达→任务会失败，但流程走通

        TestPlanCase.objects.create(test_plan=plan, test_case=manual_case, case_type='manual')
        TestPlanCase.objects.create(test_plan=plan, test_case=auto_case,
                                    case_type='automation', automation_task=task)

        resp = client.post(reverse('testplan-execute', args=[plan.id]), {}, format='json')
        assert resp.status_code == 200
        data = resp.json()['data']
        assert data['automation_triggered'] == 1
        assert data['manual_items'] == 1
        plan.refresh_from_db()
        assert plan.status == 'active'

    def test_manual_result_recording(self):
        """手动项人工记录结果 + executed_at"""
        client = self._login('plan-manual')
        plan = TestPlan.objects.create(
            name='手动计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        case = self._make_case('手记用例')
        TestPlanCase.objects.create(test_plan=plan, test_case=case, case_type='manual')

        resp = client.post(
            reverse('testplan-execute-case', args=[plan.id, case.id]),
            {'execution_status': 'passed', 'actual_result': '功能正常'}, format='json')
        assert resp.status_code == 200
        item = TestPlanCase.objects.get(test_plan=plan, test_case=case)
        assert item.execution_status == 'passed'
        assert item.executed_at is not None
        assert item.executed_by == self.user

    def test_sync_results_and_statistics(self):
        """结果同步 + 手动自动统一聚合统计"""
        client = self._login('plan-sync')
        plan = TestPlan.objects.create(
            name='聚合计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        c1 = self._make_case('手过')
        c2 = self._make_case('手败')
        c3 = self._make_case('自动未跑')
        task = self._make_automation_task('同步任务')

        i1 = TestPlanCase.objects.create(test_plan=plan, test_case=c1, case_type='manual')
        i2 = TestPlanCase.objects.create(test_plan=plan, test_case=c2, case_type='manual')
        i3 = TestPlanCase.objects.create(test_plan=plan, test_case=c3,
                                         case_type='automation', automation_task=task)
        # 手动两条记结果
        i1.execution_status = 'passed'; i1.save()
        i2.execution_status = 'failed'; i2.save()
        # 自动项置running（模拟已触发）
        i3.execution_status = 'running'; i3.save()

        # sync_results：自动项无执行历史时保持（不误改为完成）
        resp = client.post(reverse('testplan-sync-results', args=[plan.id]), {}, format='json')
        assert resp.status_code == 200

        # 统计聚合
        resp = client.get(reverse('testplan-statistics', args=[plan.id]))
        stats = resp.json()['data']
        assert stats['total'] == 3
        assert stats['manual_total'] == 2
        assert stats['automation_total'] == 1
        assert stats['passed'] == 1
        assert stats['failed'] == 1
        assert stats['running'] == 1
        assert stats['pass_rate'] == 50.0

    def test_generate_report(self):
        """计划报告：含计划信息+统计+明细"""
        client = self._login('plan-report')
        plan = TestPlan.objects.create(
            name='报告计划', start_date=date(2026, 10, 1),
            end_date=date(2026, 10, 15), created_by=self.user)
        case = self._make_case('报告用例')
        item = TestPlanCase.objects.create(test_plan=plan, test_case=case, case_type='manual')
        item.execution_status = 'passed'; item.save()

        resp = client.get(reverse('testplan-report', args=[plan.id]))
        report = resp.json()['data']
        assert report['plan']['name'] == '报告计划'
        assert report['statistics']['total'] == 1
        assert report['statistics']['passed'] == 1
        assert len(report['details']) == 1
        assert report['details'][0]['case_type'] == '手动'
        assert report['details'][0]['execution_status'] == '通过'
        assert 'generated_at' in report
