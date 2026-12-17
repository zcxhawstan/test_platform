"""
Test plan views.
"""

from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter
from django.db.models import Count, Q
from utils.response import APIResponse
from utils.permissions import IsOwnerOrReadOnly, IsAdminUser
from .models import TestPlan, TestPlanCase
from .serializers import (
    TestPlanSerializer, TestPlanDetailSerializer,
    AddCaseToPlanSerializer, ExecuteCaseSerializer
)
from .services import TestPlanService


class TestPlanViewSet(viewsets.ModelViewSet):
    queryset = TestPlan.objects.select_related('created_by', 'version__project__product').annotate(
        total_cases=Count('plan_cases'),
        total_manual=Count('plan_cases', filter=Q(plan_cases__case_type='manual')),
        total_automation=Count('plan_cases', filter=Q(plan_cases__case_type='automation')),
        total_passed=Count('plan_cases', filter=Q(plan_cases__execution_status='passed')),
        total_failed=Count('plan_cases', filter=Q(plan_cases__execution_status='failed')),
        total_not_run=Count('plan_cases', filter=Q(plan_cases__execution_status='not_run')),
        total_running=Count('plan_cases', filter=Q(plan_cases__execution_status='running')),
    )
    serializer_class = TestPlanSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['status', 'plan_mode', 'version']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'start_date', 'name']
    ordering = ['-created_at']

    def get_permissions(self):
        if self.action in ['destroy']:
            return [IsAdminUser()]
        elif self.action in ['update', 'partial_update']:
            return [IsOwnerOrReadOnly()]
        return [IsAuthenticated()]

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return TestPlanDetailSerializer
        return TestPlanSerializer

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return APIResponse.success({
                'results': serializer.data,
                'count': self.paginator.page.paginator.count,
                'next': self.paginator.get_next_link(),
                'previous': self.paginator.get_previous_link()
            })
        serializer = self.get_serializer(queryset, many=True)
        return APIResponse.success({
            'results': serializer.data,
            'count': len(serializer.data)
        })

    def retrieve(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance)
        return APIResponse.success(serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '测试计划创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '测试计划更新成功')

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        self.perform_destroy(instance)
        return APIResponse.success(message='测试计划删除成功')

    @action(detail=True, methods=['post'])
    def add_cases(self, request, pk=None):
        plan = self.get_object()
        serializer = AddCaseToPlanSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            count = TestPlanService.add_cases_to_plan(
                plan.id,
                serializer.validated_data['test_case_ids'],
                case_type=serializer.validated_data.get('case_type', 'manual'),
                automation_task_id=serializer.validated_data.get('automation_task_id'),
            )
        except ValueError as e:
            return APIResponse.error(str(e))
        if count is None:
            return APIResponse.error('测试计划不存在', 404)

        return APIResponse.success({'count': count}, f'成功添加{count}条用例')

    @action(detail=True, methods=['delete'])
    def remove_case(self, request, pk=None, case_id=None):
        success = TestPlanService.remove_case_from_plan(pk, case_id)
        if not success:
            return APIResponse.error('用例不存在', 404)
        return APIResponse.success(message='用例移除成功')

    @action(detail=True, methods=['post'], url_path='cases/(?P<case_id>[^/.]+)/execute')
    def execute_case(self, request, pk=None, case_id=None):
        serializer = ExecuteCaseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        plan_case = TestPlanService.execute_case(
            pk, case_id,
            serializer.validated_data['execution_status'],
            serializer.validated_data.get('actual_result', ''),
            request.user
        )

        if not plan_case:
            return APIResponse.error('用例不存在', 404)

        return APIResponse.success({'plan_case_id': plan_case.id}, '用例执行成功')

    # ------------------------------------------------------------------
    # 计划级：执行分流 / 结果同步 / 统计聚合 / 报告
    # ------------------------------------------------------------------
    @action(detail=True, methods=['post'])
    def execute(self, request, pk=None):
        """执行计划：手动项待人工记录，自动化项触发绑定的自动化任务"""
        result = TestPlanService.execute_plan(pk, request.user)
        if result is None:
            return APIResponse.error('测试计划不存在', 404)
        return APIResponse.success(result, '计划已启动：自动化任务已触发，手动用例请在列表中逐条记录结果')

    @action(detail=True, methods=['post'])
    def sync_results(self, request, pk=None):
        """同步自动化执行结果到计划（前端轮询）"""
        result = TestPlanService.sync_automation_results(pk)
        if result is None:
            return APIResponse.error('测试计划不存在', 404)
        return APIResponse.success(result)

    @action(detail=True, methods=['get'])
    def statistics(self, request, pk=None):
        """单计划结果聚合统计（手动+自动化统一）"""
        stats = TestPlanService.plan_statistics(pk)
        if stats is None:
            return APIResponse.error('测试计划不存在', 404)
        return APIResponse.success(stats)

    @action(detail=True, methods=['get'])
    def report(self, request, pk=None):
        """生成计划测试报告"""
        report = TestPlanService.generate_report(pk)
        if report is None:
            return APIResponse.error('测试计划不存在', 404)
        return APIResponse.success(report)

    @action(detail=False, methods=['get'], url_path='overview')
    def overview(self, request):
        stats = TestPlanService.get_statistics()
        return APIResponse.success(stats, '统计数据获取成功')
