"""
Test plan service layer.
"""

from django.db.models import Q
from .models import TestPlan, TestPlanCase


class TestPlanService:
    @staticmethod
    def get_test_plan_list(filters=None, search=None, ordering=None):
        queryset = TestPlan.objects.all()
        
        if filters:
            if 'status' in filters:
                queryset = queryset.filter(status=filters['status'])
        
        if search:
            queryset = queryset.filter(
                Q(name__icontains=search) |
                Q(description__icontains=search)
            )
        
        if ordering:
            queryset = queryset.order_by(ordering)
        
        return queryset
    
    @staticmethod
    def get_test_plan_by_id(plan_id):
        try:
            return TestPlan.objects.get(id=plan_id)
        except TestPlan.DoesNotExist:
            return None
    
    @staticmethod
    def create_test_plan(data, user):
        return TestPlan.objects.create(
            created_by=user,
            **data
        )
    
    @staticmethod
    def update_test_plan(plan_id, data):
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if plan:
            for key, value in data.items():
                setattr(plan, key, value)
            plan.save()
            return plan
        return None
    
    @staticmethod
    def delete_test_plan(plan_id):
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if plan:
            plan.delete()
            return True
        return False
    
    @staticmethod
    def add_cases_to_plan(plan_id, case_ids, case_type='manual', automation_task_id=None):
        """编排：批量添加用例到计划，区分手动/自动化项"""
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if not plan:
            return None

        from test_cases.models import TestCase
        from automation.models import AutomationTask

        automation_task = None
        if case_type == 'automation':
            if not automation_task_id:
                raise ValueError('自动化用例必须绑定自动化任务 automation_task_id')
            try:
                automation_task = AutomationTask.objects.get(id=automation_task_id)
            except AutomationTask.DoesNotExist:
                raise ValueError(f'自动化任务不存在: {automation_task_id}')

        created_count = 0
        for case_id in case_ids:
            try:
                case = TestCase.objects.get(id=case_id)
                _, is_created = TestPlanCase.objects.get_or_create(
                    test_plan=plan,
                    test_case=case,
                    defaults={'case_type': case_type, 'automation_task': automation_task}
                )
                created_count += 1 if is_created else 0
            except TestCase.DoesNotExist:
                continue

        return created_count

    @staticmethod
    def execute_plan(plan_id, user):
        """执行计划：执行层分流

        - 手动项：不动（测试人员页面逐条记录结果）
        - 自动化项：先创建本次ExecutionHistory（pending）并提交到DB，
          再把 execution_id 派发给celery任务——计划项与本次执行一一绑定，
          结果同步按绑定ID取本次结果，不再"取最新执行"串用别的结果
        """
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if not plan:
            return None

        from automation.models import ExecutionHistory
        from automation.tasks import execute_automation_task
        from django.utils import timezone

        from django.db import transaction
        auto_items = list(plan.plan_cases.filter(case_type='automation', automation_task__isnull=False).select_related('automation_task'))
        executions = {}

        def dispatch(task_id, execution_id):
            try:
                execute_automation_task.delay(task_id, user.id, execution_id=execution_id)
            except Exception:
                ExecutionHistory.objects.filter(id=execution_id, status='pending').update(
                    status='error', end_time=timezone.now())

        with transaction.atomic():
            for item in auto_items:
                if item.automation_task_id not in executions:
                    executions[item.automation_task_id] = ExecutionHistory.objects.create(
                        task_id=item.automation_task_id,
                        environment_id=item.automation_task.environment_id,
                        executor=user, status='pending', trigger_source='manual',
                    )
                item.execution_status = 'running'
                item.last_execution = executions[item.automation_task_id]
                item.save(update_fields=['execution_status', 'last_execution', 'updated_at'])
            plan.status = 'active'
            plan.save(update_fields=['status', 'updated_at'])
            for task_id, execution in executions.items():
                transaction.on_commit(lambda tid=task_id, eid=execution.id: dispatch(tid, eid))

        return {
            'automation_triggered': len(executions),
            'automation_items': len(auto_items),
            'manual_items': plan.plan_cases.filter(case_type='manual').count(),
        }

    @staticmethod
    def sync_automation_results(plan_id):
        """结果层统一：按绑定的本次执行历史回写 plan_case

        前端在自动项 running 期间轮询该接口刷新状态。
        严格取 item.last_execution（本次触发绑定的记录），避免串用其他触发的新旧结果；
        绑定记录还在pending（celery尚未接管）时保持running。
        """
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if not plan:
            return None

        from django.utils import timezone

        status_map = {
            'success': 'passed',
            'failed': 'failed',
            'error': 'failed',
            'timeout': 'failed',
            'stopped': 'blocked',
        }

        synced, completed = 0, 0
        for item in plan.plan_cases.filter(case_type='automation', execution_status='running'):
            latest = item.last_execution
            if not latest:
                continue
            # celery任务还没接管（仍pending）时不动，等下次轮询
            if latest.status == 'pending':
                continue
            item.actual_result = f'退出码:{latest.exit_code}；统计:{latest.test_summary}' if latest.test_summary else f'退出码:{latest.exit_code}'
            if latest.status in status_map:
                item.execution_status = status_map[latest.status]
            item.executed_at = latest.end_time or timezone.now()
            item.save()
            synced += 1
            if item.execution_status != 'running':
                completed += 1

        return {'synced': synced, 'completed': completed}

    @staticmethod
    def plan_statistics(plan_id):
        """结果聚合：单计划手动+自动化统一统计"""
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if not plan:
            return None
        from django.db.models import Count, Q
        qs = plan.plan_cases
        stats = qs.aggregate(
            total=Count('id'),
            manual_total=Count('id', filter=Q(case_type='manual')),
            automation_total=Count('id', filter=Q(case_type='automation')),
            not_run=Count('id', filter=Q(execution_status='not_run')),
            running=Count('id', filter=Q(execution_status='running')),
            passed=Count('id', filter=Q(execution_status='passed')),
            failed=Count('id', filter=Q(execution_status='failed')),
            blocked=Count('id', filter=Q(execution_status='blocked')),
            skipped=Count('id', filter=Q(execution_status='skipped')),
            manual_passed=Count('id', filter=Q(case_type='manual', execution_status='passed')),
            automation_passed=Count('id', filter=Q(case_type='automation', execution_status='passed')),
        )
        executed = stats['passed'] + stats['failed'] + stats['blocked'] + stats['skipped']
        stats['executed'] = executed
        stats['pass_rate'] = round(stats['passed'] / executed * 100, 1) if executed else 0
        return stats

    @staticmethod
    def generate_report(plan_id):
        """生成计划测试报告（JSON结构，含手动+自动化明细）"""
        plan = TestPlanService.get_test_plan_by_id(plan_id)
        if not plan:
            return None
        from django.utils import timezone

        stats = TestPlanService.plan_statistics(plan_id)
        items = plan.plan_cases.select_related('test_case', 'automation_task', 'last_execution')
        details = [{
            'case_number': i.test_case.case_number,
            'title': i.test_case.title,
            'module': i.test_case.module,
            'priority': i.test_case.priority,
            'case_type': i.get_case_type_display(),
            'automation_task': i.automation_task.name if i.automation_task else None,
            'execution_status': i.get_execution_status_display(),
            'actual_result': i.actual_result,
            'executed_at': i.executed_at.strftime('%Y-%m-%d %H:%M:%S') if i.executed_at else None,
        } for i in items]

        return {
            'plan': {
                'id': plan.id,
                'name': plan.name,
                'description': plan.description,
                'status': plan.get_status_display(),
                'version': f'{plan.version.project.product.name}/{plan.version.project.name}/{plan.version.name}' if plan.version else None,
                'start_date': str(plan.start_date),
                'end_date': str(plan.end_date),
                'created_by': plan.created_by.username,
            },
            'statistics': stats,
            'details': details,
            'generated_at': timezone.now().strftime('%Y-%m-%d %H:%M:%S'),
        }

    @staticmethod
    def remove_case_from_plan(plan_id, case_id):
        try:
            plan_case = TestPlanCase.objects.get(test_plan_id=plan_id, test_case_id=case_id)
            plan_case.delete()
            return True
        except TestPlanCase.DoesNotExist:
            return False
    
    @staticmethod
    def execute_case(plan_id, case_id, execution_status, actual_result, user):
        """手动项：记录人工执行结果"""
        try:
            from django.utils import timezone
            plan_case = TestPlanCase.objects.get(test_plan_id=plan_id, test_case_id=case_id)
            plan_case.execution_status = execution_status
            plan_case.actual_result = actual_result
            plan_case.executed_by = user
            plan_case.executed_at = timezone.now()
            plan_case.save()
            return plan_case
        except TestPlanCase.DoesNotExist:
            return None
    
    @staticmethod
    def get_statistics():
        from django.db.models import Count
        stats = TestPlan.objects.aggregate(
            total=Count('id'),
            draft=Count('id', filter=Q(status='draft')),
            active=Count('id', filter=Q(status='active')),
            completed=Count('id', filter=Q(status='completed'))
        )
        return stats
