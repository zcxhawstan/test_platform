"""
模块字典序列化器 + 视图（基础配置：模块管理）
"""
from rest_framework import serializers
from .dict_models import Module
from utils.response import APIResponse
from utils.permissions import IsAdminUser
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated


class ModuleSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    case_count = serializers.SerializerMethodField()
    defect_count = serializers.SerializerMethodField()

    class Meta:
        model = Module
        fields = ['id', 'name', 'code', 'description', 'enabled', 'sort_order',
                  'created_by', 'created_by_name', 'case_count', 'defect_count',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)

    def get_case_count(self, obj):
        return obj.case_count

    def get_defect_count(self, obj):
        return obj.defect_count

    def validate_code(self, value):
        """编码校验：ValueError转为serializer的400响应"""
        from rest_framework import serializers as drf_serializers
        try:
            Module.validate_code(value)
        except ValueError as e:
            raise drf_serializers.ValidationError(str(e))
        return value


class ModuleViewSet(viewsets.ModelViewSet):
    """模块字典管理（基础配置）"""
    queryset = Module.objects.all()
    serializer_class = ModuleSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ['enabled']
    search_fields = ['name', 'code', 'description']
    ordering = ['sort_order', 'id']

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAdminUser()]
        return [IsAuthenticated()]

    def list(self, request, *args, **kwargs):
        queryset = self.filter_queryset(self.get_queryset())
        # 供下拉选择：仅启用模块
        only_enabled = request.query_params.get('enabled_only') == 'true'
        if only_enabled:
            queryset = queryset.filter(enabled=True)
        serializer = self.get_serializer(queryset, many=True)
        return APIResponse.success(serializer.data)

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return APIResponse.created(serializer.data, '模块创建成功')

    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return APIResponse.success(serializer.data, '模块更新成功')

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.in_use:
            return APIResponse.error(
                f'模块「{instance.name}」已被使用（用例{instance.case_count}条/'
                f'缺陷{instance.defect_count}条），不能删除；可改为停用')
        self.perform_destroy(instance)
        return APIResponse.success(message='模块已删除')
