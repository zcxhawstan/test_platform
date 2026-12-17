from datetime import date
from unittest.mock import patch

import pytest
from automation.models import Environment, AutomationTask, ExecutionHistory
from test_cases.models import TestCase as Case
from test_plans.models import TestPlan as Plan, TestPlanCase as Item
from test_plans.services import TestPlanService


@pytest.mark.django_db
def test_all_items_sharing_task_bind_same_execution_before_dispatch(test_user, django_capture_on_commit_callbacks):
    env = Environment.objects.create(name='bind', created_by=test_user)
    task = AutomationTask.objects.create(name='task', script_path='tests/', environment=env, created_by=test_user)
    plan = Plan.objects.create(name='plan', start_date=date.today(), end_date=date.today(), created_by=test_user)
    for i in range(2):
        case = Case.create_with_number(module='bind', title=str(i), expected_result='ok', created_by=test_user)
        Item.objects.create(test_plan=plan, test_case=case, case_type='automation', automation_task=task)
    with patch('automation.tasks.execute_automation_task.delay') as dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            TestPlanService.execute_plan(plan.id, test_user)
            dispatch.assert_not_called()
        dispatch.assert_called_once()
    ids = list(plan.plan_cases.values_list('last_execution_id', flat=True))
    assert ids[0] and ids[0] == ids[1]
    assert dispatch.call_args.kwargs['execution_id'] == ids[0]


@pytest.mark.django_db
def test_broker_failure_marks_bound_execution_error(test_user, django_capture_on_commit_callbacks):
    env = Environment.objects.create(name='bind', created_by=test_user)
    task = AutomationTask.objects.create(name='task', script_path='tests/', environment=env, created_by=test_user)
    plan = Plan.objects.create(name='plan', start_date=date.today(), end_date=date.today(), created_by=test_user)
    case = Case.create_with_number(module='bind', title='case', expected_result='ok', created_by=test_user)
    item = Item.objects.create(test_plan=plan, test_case=case, case_type='automation', automation_task=task)
    with patch('automation.tasks.execute_automation_task.delay', side_effect=ConnectionError('broker unavailable')):
        with django_capture_on_commit_callbacks(execute=True):
            TestPlanService.execute_plan(plan.id, test_user)
    item.refresh_from_db()
    assert item.last_execution.status == 'error'
    TestPlanService.sync_automation_results(plan.id)
    item.refresh_from_db()
    assert item.execution_status == 'failed'
