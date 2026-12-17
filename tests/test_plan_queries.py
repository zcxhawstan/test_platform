from datetime import date

import pytest
from test_cases.models import TestCase
from test_plans.models import TestPlan, TestPlanCase
from test_plans.serializers import TestPlanSerializer
from test_plans.views import TestPlanViewSet


@pytest.mark.django_db
def test_plan_statistics_are_aggregated_in_one_query(test_user, django_assert_num_queries):
    for i in range(5):
        plan = TestPlan.objects.create(name=f'计划{i}', start_date=date.today(), end_date=date.today(), created_by=test_user)
        case = TestCase.create_with_number(module='query', title=f'用例{i}', expected_result='ok', created_by=test_user)
        TestPlanCase.objects.create(test_plan=plan, test_case=case, case_type='manual', execution_status='passed')
    with django_assert_num_queries(1):
        data = TestPlanSerializer(TestPlanViewSet.queryset.all(), many=True).data
    assert len(data) == 5
    assert all(p['cases_count'] == p['manual_count'] == p['passed_count'] == 1 for p in data)
    assert all(p['automation_count'] == p['failed_count'] == p['running_count'] == p['not_run_count'] == 0 for p in data)
