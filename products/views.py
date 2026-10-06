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
from .models import Product, Project, Version, VersionTestCase, TestSet
from .serializers import (ProductSerializer, ProjectSerializer, VersionSerializer,
                          VersionTestCaseSerializer, ProductTreeSerializer, TestSetSerializer)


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
    # 版本-用例关联管理（基线 scope='baseline'）
    # ------------------------------------------------------------------
    @action(detail=True, methods=['get'])
    def cases(self, request, pk=None):
        """版本基线用例列表"""
        scope = request.query_params.get('scope', 'baseline')
        relations = VersionTestCase.objects.filter(
            version_id=pk, scope=scope).select_related('test_case', 'added_by')
        serializer = VersionTestCaseSerializer(relations, many=True)
        return APIResponse.success(serializer.data)

    @action(detail=True, methods=['post'])
    def bind_cases(self, request, pk=None):
        """批量关联用例到基线（幂等：已关联的跳过）"""
        case_ids = request.data.get('case_ids', [])
        if not case_ids:
            return APIResponse.error('请提供 case_ids 列表')
        version = self.get_object()
        created, skipped = 0, 0
        for cid in case_ids:
            _, is_created = VersionTestCase.objects.get_or_create(
                version=version, test_case_id=cid, scope='baseline',
                defaults={'added_by': request.user})
            created += 1 if is_created else 0
            skipped += 0 if is_created else 1
        return APIResponse.success(
            {'created': created, 'skipped': skipped},
            f'新增关联{created}条' + (f'，跳过已存在{skipped}条' if skipped else ''))

    @action(detail=True, methods=['post'])
    def bind_version_cases_from_versions(self, request, pk=None):
        """从其他版本基线批量引入用例（跨版本复用基线）"""
        from_version_id = request.data.get('from_version_id')
        if not from_version_id:
            return APIResponse.error('请提供 from_version_id')
        version = self.get_object()
        source_cases = VersionTestCase.objects.filter(
            version_id=from_version_id, scope='baseline').values_list('test_case_id', flat=True)
        created = 0
        for cid in source_cases:
            _, is_created = VersionTestCase.objects.get_or_create(
                version=version, test_case_id=cid, scope='baseline',
                defaults={'added_by': request.user})
            created += 1 if is_created else 0
        return APIResponse.success({'created': created}, f'从版本基线引入{created}条用例')

    @action(detail=True, methods=['post'])
    def create_case_in_version(self, request, pk=None):
        """在版本下新建用例并直接进入基线（用例归属同步挂到该版本）"""
        from test_cases.models import TestCase as TestCaseModel
        version = self.get_object()
        case_number = request.data.get('case_number') or None
        payload = {
            'title': request.data.get('title'),
            'module': request.data.get('module') or version.project.product.code,
            'expected_result': request.data.get('expected_result', ''),
            'description': request.data.get('description') or None,
            'priority': request.data.get('priority', 'medium'),
            'preconditions': request.data.get('preconditions') or None,
            'steps': request.data.get('steps', []),
            'product': version.project.product,
            'project': version.project,
            'version': version,
            'created_by': request.user,
        }
        if not payload['title']:
            return APIResponse.error('请提供用例名称')
        try:
            case = TestCaseModel.create_with_number(
                case_number=case_number, **payload)
        except ValueError as e:
            return APIResponse.error(str(e))
        # 新建即入基线（保证基线全量性）
        VersionTestCase.objects.create(
            version=version, test_case=case, scope='baseline', added_by=request.user)
        return APIResponse.created(
            {'case_id': case.id, 'case_number': case.case_number},
            f'用例{case.case_number}已创建并加入基线')

    @action(detail=True, methods=['post'])
    def sync_sets_to_baseline(self, request, pk=None):
        """把版本下所有子用例集中"新建"的用例同步进基线

        集合中引用的用例（本身已在基线）跳过；集合内新建的用例补入基线。
        """
        version = self.get_object()
        set_case_ids = set(VersionTestCase.objects.filter(
            version=version, scope='set').values_list('test_case_id', flat=True))
        baseline_case_ids = set(VersionTestCase.objects.filter(
            version=version, scope='baseline').values_list('test_case_id', flat=True))
        missing = set_case_ids - baseline_case_ids
        for cid in missing:
            VersionTestCase.objects.create(
                version=version, test_case_id=cid, scope='baseline',
                added_by=request.user)
        return APIResponse.success(
            {'synced': len(missing)},
            f'同步{len(missing)}条用例到基线' if missing else '基线已包含全部集合用例')

    @action(detail=True, methods=['post'])
    def unbind_case(self, request, pk=None):
        """解除单条用例关联（基线或集合，按relation_id）"""
        relation_id = request.data.get('relation_id')
        if not relation_id:
            return APIResponse.error('请提供 relation_id')
        deleted, _ = VersionTestCase.objects.filter(id=relation_id, version_id=pk).delete()
        if not deleted:
            return APIResponse.error('关联记录不存在')
        return APIResponse.success(message='已解除关联')

    @action(detail=True, methods=['post'])
    def update_case_status(self, request, pk=None):
        """更新版本下用例的执行状态（基线与集合共用）"""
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
        """版本基线用例执行统计"""
        from django.db.models import Count, Q
        stats = VersionTestCase.objects.filter(version_id=pk, scope='baseline').aggregate(
            total=Count('id'),
            not_run=Count('id', filter=Q(execution_status='not_run')),
            passed=Count('id', filter=Q(execution_status='passed')),
            failed=Count('id', filter=Q(execution_status='failed')),
            blocked=Count('id', filter=Q(execution_status='blocked')),
        )
        return APIResponse.success(stats)

    @action(detail=True, methods=['get'])
    def test_sets(self, request, pk=None):
        """版本下的子用例集列表"""
        sets = TestSet.objects.filter(version_id=pk).prefetch_related('set_cases')
        serializer = TestSetSerializer(sets, many=True)
        return APIResponse.success(serializer.data)


class TestSetViewSet(viewsets.ModelViewSet):
    """子用例集管理：集合CRUD + 从基线引用用例 + 集合内新建用例（同步基线）"""
    queryset = TestSet.objects.select_related('version', 'created_by').all()
    serializer_class = TestSetSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_fields = ['version']
    search_fields = ['name', 'description']

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '用例集创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '用例集更新成功')

    def get_permissions(self):
        if self.action in ['destroy']:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    @action(detail=True, methods=['get'])
    def cases(self, request, pk=None):
        """集合内用例列表"""
        relations = VersionTestCase.objects.filter(
            test_set_id=pk, scope='set').select_related('test_case', 'added_by', 'version')
        serializer = VersionTestCaseSerializer(relations, many=True)
        return APIResponse.success(serializer.data)

    @action(detail=True, methods=['post'])
    def add_cases(self, request, pk=None):
        """从版本基线引入用例到集合（仅允许基线内用例，保持引用语义）

        基线外用例会单独报出，提示先入基线。
        """
        case_ids = request.data.get('case_ids', [])
        if not case_ids:
            return APIResponse.error('请提供 case_ids 列表')
        test_set = self.get_object()
        baseline_ids = set(VersionTestCase.objects.filter(
            version=test_set.version, scope='baseline').values_list('test_case_id', flat=True))
        invalid = [cid for cid in case_ids if cid not in baseline_ids]
        if invalid:
            return APIResponse.error(
                f'用例 {invalid} 不在版本基线中，请先加入基线再引入集合')
        created, skipped = 0, 0
        for cid in case_ids:
            _, is_created = VersionTestCase.objects.get_or_create(
                test_set=test_set, test_case_id=cid, scope='set',
                defaults={'version': test_set.version, 'added_by': request.user})
            created += 1 if is_created else 0
            skipped += 0 if is_created else 1
        return APIResponse.success(
            {'created': created, 'skipped': skipped},
            f'引入{created}条' + (f'，跳过已存在{skipped}条' if skipped else ''))

    @action(detail=True, methods=['post'])
    def create_case(self, request, pk=None):
        """在集合中新建用例：创建用例（归属集合所在版本）并同步加入基线"""
        from test_cases.models import TestCase as TestCaseModel
        test_set = self.get_object()
        version = test_set.version
        case_number = request.data.get('case_number') or None
        payload = {
            'title': request.data.get('title'),
            'module': request.data.get('module') or version.project.product.code,
            'expected_result': request.data.get('expected_result', ''),
            'description': request.data.get('description') or None,
            'priority': request.data.get('priority', 'medium'),
            'preconditions': request.data.get('preconditions') or None,
            'steps': request.data.get('steps', []),
            'product': version.project.product,
            'project': version.project,
            'version': version,
            'created_by': request.user,
        }
        if not payload['title']:
            return APIResponse.error('请提供用例名称')
        try:
            case = TestCaseModel.create_with_number(case_number=case_number, **payload)
        except ValueError as e:
            return APIResponse.error(str(e))
        # 入集合
        VersionTestCase.objects.create(
            test_set=test_set, version=version, test_case=case,
            scope='set', added_by=request.user)
        # 同步入基线（保证基线全量）
        VersionTestCase.objects.get_or_create(
            version=version, test_case=case, scope='baseline',
            defaults={'added_by': request.user})
        return APIResponse.created(
            {'case_id': case.id, 'case_number': case.case_number},
            f'用例{case.case_number}已创建，加入集合并同步到基线')

    @action(detail=True, methods=['post'])
    def remove_case(self, request, pk=None):
        """从集合移除用例（不影响基线）"""
        relation_id = request.data.get('relation_id')
        if not relation_id:
            return APIResponse.error('请提供 relation_id')
        deleted, _ = VersionTestCase.objects.filter(
            id=relation_id, test_set_id=pk, scope='set').delete()
        if not deleted:
            return APIResponse.error('关联记录不存在')
        return APIResponse.success(message='已从集合移除（基线不受影响）')
