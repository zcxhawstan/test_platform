"""
产品项目管理序列化器
"""
from rest_framework import serializers
from .models import Product, Project, Version, VersionTestCase, TestSet


class ProductSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    project_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ['id', 'name', 'code', 'description', 'status',
                  'created_by', 'created_by_name', 'project_count',
                  'created_at', 'updated_at']
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)

    def get_project_count(self, obj):
        return obj.projects.count()


class ProjectSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    owner_name = serializers.CharField(source='owner.username', read_only=True, default=None)
    version_count = serializers.SerializerMethodField()
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = Project
        fields = ['id', 'product', 'product_name', 'name', 'description', 'status',
                  'owner', 'owner_name', 'created_by', 'created_by_name',
                  'version_count', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)

    def get_version_count(self, obj):
        return obj.versions.count()


class VersionTestCaseSerializer(serializers.ModelSerializer):
    """版本-用例关联（嵌套用例信息）"""
    case_number = serializers.CharField(source='test_case.case_number', read_only=True)
    case_title = serializers.CharField(source='test_case.title', read_only=True)
    case_module = serializers.CharField(source='test_case.module', read_only=True)
    case_priority = serializers.CharField(source='test_case.priority', read_only=True)
    added_by_name = serializers.CharField(source='added_by.username', read_only=True)

    class Meta:
        model = VersionTestCase
        fields = ['id', 'version', 'test_set', 'scope', 'test_case', 'case_number', 'case_title',
                  'case_module', 'case_priority', 'execution_status', 'note',
                  'added_by', 'added_by_name', 'created_at']
        read_only_fields = ['id', 'added_by', 'created_at']


class TestSetSerializer(serializers.ModelSerializer):
    """子用例集"""
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    version_name = serializers.CharField(source='version.name', read_only=True)
    case_count = serializers.SerializerMethodField()

    class Meta:
        model = TestSet
        fields = ['id', 'version', 'version_name', 'name', 'description',
                  'case_count', 'created_by', 'created_by_name', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)

    def get_case_count(self, obj):
        return obj.set_cases.count()


class VersionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    project_name = serializers.CharField(source='project.name', read_only=True)
    product_name = serializers.CharField(source='project.product.name', read_only=True)
    case_count = serializers.SerializerMethodField()

    class Meta:
        model = Version
        fields = ['id', 'project', 'project_name', 'product_name', 'name', 'description',
                  'status', 'release_date', 'case_count',
                  'created_by', 'created_by_name', 'created_at', 'updated_at']
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)

    def get_case_count(self, obj):
        return obj.version_cases.count()


class ProductTreeSerializer(serializers.ModelSerializer):
    """产品树（产品→项目→版本，一次拉全供前端树形展示）"""
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    projects = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ['id', 'name', 'code', 'description', 'status',
                  'created_by_name', 'created_at', 'projects']

    def get_projects(self, obj):
        projects = obj.projects.prefetch_related('versions')
        return [{
            'id': p.id,
            'name': p.name,
            'status': p.status,
            'owner_name': p.owner.username if p.owner else None,
            'versions': [{
                'id': v.id,
                'name': v.name,
                'status': v.status,
                'release_date': v.release_date,
                'case_count': v.version_cases.count(),
            } for v in p.versions.all()],
        } for p in projects]
