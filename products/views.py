"""
产品项目管理视图
"""
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import SearchFilter, OrderingFilter

from utils.response import APIResponse
from utils.permissions import IsAdminUser
from .models import Product, Project, Version, VersionTestCase
from .serializers import (ProductSerializer, ProjectSerializer, VersionSerializer,
                          VersionTestCaseSerializer, ProductTreeSerializer)


class ProductViewSet(viewsets.ModelViewSet):
    """产品管理"""
    queryset = Product.objects.all()
    serializer_class = ProductSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [SearchFilter, OrderingFilter]
    search_fields = ['name', 'code', 'description']
    ordering_fields = ['created_at', 'name']
    ordering = ['-created_at']

    def get_permissions(self):
        if self.action in ['destroy']:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return APIResponse.success({
                'results': serializer.data,
                'count': self.paginator.page.paginator.count,
            })
        serializer = self.get_serializer(queryset, many=True)
        return APIResponse.success({'results': serializer.data, 'count': len(serializer.data)})

    def retrieve(self, request, *args, **kwargs):
        return APIResponse.success(self.get_serializer(self.get_object()).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '产品创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '产品更新成功')

    @action(detail=False, methods=['get'])
    def tree(self, request):
        """产品树：产品→项目→版本（前端树形展示一次拉取）"""
        queryset = self.filter_queryset(self.get_queryset()).prefetch_related(
            'projects__versions__version_cases')
        serializer = ProductTreeSerializer(queryset, many=True)
        return APIResponse.success(serializer.data)


class ProjectViewSet(viewsets.ModelViewSet):
    """子项目管理"""
    queryset = Project.objects.select_related('product', 'owner').all()
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['product', 'status']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'name']
    ordering = ['-created_at']

    def get_permissions(self):
        if self.action in ['destroy']:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return APIResponse.success({
                'results': serializer.data,
                'count': self.paginator.page.paginator.count,
            })
        serializer = self.get_serializer(queryset, many=True)
        return APIResponse.success({'results': serializer.data, 'count': len(serializer.data)})

    def retrieve(self, request, *args, **kwargs):
        return APIResponse.success(self.get_serializer(self.get_object()).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '项目创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '项目更新成功')


class VersionViewSet(viewsets.ModelViewSet):
    """子版本管理"""
    queryset = Version.objects.select_related('project__product').all()
    serializer_class = VersionSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_fields = ['project', 'status']
    search_fields = ['name', 'description']
    ordering_fields = ['created_at', 'name']
    ordering = ['-created_at']

    def get_permissions(self):
        if self.action in ['destroy']:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return APIResponse.success({
                'results': serializer.data,
                'count': self.paginator.page.paginator.count,
            })
        serializer = self.get_serializer(queryset, many=True)
        return APIResponse.success({'results': serializer.data, 'count': len(serializer.data)})

    def retrieve(self, request, *args, **kwargs):
        return APIResponse.success(self.get_serializer(self.get_object()).data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '版本创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '版本更新成功')

    # ------------------------------------------------------------------
    # 版本-用例关联管理
    # ------------------------------------------------------------------
    @action(detail=True, methods=['get'])
    def cases(self, request, pk=None):
        """版本已关联的用例列表"""
        relations = VersionTestCase.objects.filter(version_id=pk).select_related('test_case', 'added_by')
        serializer = VersionTestCaseSerializer(relations, many=True)
        return APIResponse.success(serializer.data)

    @action(detail=True, methods=['post'])
    def bind_cases(self, request, pk=None):
        """批量关联用例（幂等：已关联的跳过）"""
        case_ids = request.data.get('case_ids', [])
        if not case_ids:
            return APIResponse.error('请提供 case_ids 列表')
        version = self.get_object()
        created, skipped = 0, 0
        for cid in case_ids:
            _, is_created = VersionTestCase.objects.get_or_create(
                version=version, test_case_id=cid,
                defaults={'added_by': request.user})
            created += 1 if is_created else 0
            skipped += 0 if is_created else 1
        return APIResponse.success(
            {'created': created, 'skipped': skipped},
            f'新增关联{created}条' + (f'，跳过已存在{skipped}条' if skipped else ''))

    @action(detail=True, methods=['post'])
    def unbind_case(self, request, pk=None):
        """解除单条用例关联"""
        relation_id = request.data.get('relation_id')
        if not relation_id:
            return APIResponse.error('请提供 relation_id')
        deleted, _ = VersionTestCase.objects.filter(id=relation_id, version_id=pk).delete()
        if not deleted:
            return APIResponse.error('关联记录不存在')
        return APIResponse.success(message='已解除关联')

    @action(detail=True, methods=['post'])
    def update_case_status(self, request, pk=None):
        """更新版本下用例的执行状态"""
        relation_id = request.data.get('relation_id')
        execution_status = request.data.get('execution_status')
        if execution_status not in dict(VersionTestCase.EXECUTION_STATUS_CHOICES):
            return APIResponse.error(f'非法执行状态: {execution_status}')
        updated = VersionTestCase.objects.filter(
            id=relation_id, version_id=pk).update(execution_status=execution_status)
        if not updated:
            return APIResponse.error('关联记录不存在')
        return APIResponse.success(message='状态已更新')

    @action(detail=True, methods=['get'])
    def case_statistics(self, request, pk=None):
        """版本用例执行统计"""
        from django.db.models import Count, Q
        stats = VersionTestCase.objects.filter(version_id=pk).aggregate(
            total=Count('id'),
            not_run=Count('id', filter=Q(execution_status='not_run')),
            passed=Count('id', filter=Q(execution_status='passed')),
            failed=Count('id', filter=Q(execution_status='failed')),
            blocked=Count('id', filter=Q(execution_status='blocked')),
        )
        return APIResponse.success(stats)
