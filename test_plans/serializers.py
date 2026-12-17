"""
Test plan serializers.
"""

from rest_framework import serializers
from .models import TestPlan, TestPlanCase


class TestPlanCaseSerializer(serializers.ModelSerializer):
    test_case_number = serializers.CharField(source='test_case.case_number', read_only=True)
    test_case_title = serializers.CharField(source='test_case.title', read_only=True)
    test_case_module = serializers.CharField(source='test_case.module', read_only=True)
    test_case_priority = serializers.CharField(source='test_case.priority', read_only=True)
    executed_by_name = serializers.CharField(source='executed_by.username', read_only=True)
    automation_task_name = serializers.CharField(source='automation_task.name', read_only=True, default=None)
    formatted_executed_at = serializers.SerializerMethodField()

    class Meta:
        model = TestPlanCase
        fields = [
            'id', 'test_plan', 'test_case', 'test_case_number', 'test_case_title', 'test_case_module',
            'test_case_priority', 'case_type', 'automation_task', 'automation_task_name',
            'execution_status', 'actual_result', 'last_execution',
            'executed_by', 'executed_by_name', 'executed_at', 'formatted_executed_at',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'executed_at', 'created_at', 'updated_at', 'last_execution']

    def get_formatted_executed_at(self, obj):
        if obj.executed_at:
            return obj.executed_at.strftime('%Y-%m-%d %H:%M:%S')
        return None


class TestPlanSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    version_name = serializers.SerializerMethodField()
    product_name = serializers.SerializerMethodField()
    plan_mode_display = serializers.CharField(source='get_plan_mode_display', read_only=True)
    cases_count = serializers.SerializerMethodField()
    manual_count = serializers.SerializerMethodField()
    automation_count = serializers.SerializerMethodField()
    passed_count = serializers.SerializerMethodField()
    failed_count = serializers.SerializerMethodField()
    not_run_count = serializers.SerializerMethodField()
    running_count = serializers.SerializerMethodField()

    class Meta:
        model = TestPlan
        fields = [
            'id', 'name', 'description', 'status', 'plan_mode', 'plan_mode_display',
            'start_date', 'end_date',
            'version', 'version_name', 'product_name',
            'created_by', 'created_by_name', 'created_at', 'updated_at',
            'cases_count', 'manual_count', 'automation_count',
            'passed_count', 'failed_count', 'not_run_count', 'running_count'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def get_version_name(self, obj):
        return obj.version.name if obj.version else None

    def get_product_name(self, obj):
        if obj.version:
            return obj.version.project.product.name
        return None

    def get_cases_count(self, obj):
        return obj.total_cases if hasattr(obj, 'total_cases') else obj.plan_cases.count()

    def get_manual_count(self, obj):
        return obj.total_manual if hasattr(obj, 'total_manual') else obj.plan_cases.filter(case_type='manual').count()

    def get_automation_count(self, obj):
        return obj.total_automation if hasattr(obj, 'total_automation') else obj.plan_cases.filter(case_type='automation').count()

    def get_passed_count(self, obj):
        return obj.total_passed if hasattr(obj, 'total_passed') else obj.plan_cases.filter(execution_status='passed').count()

    def get_failed_count(self, obj):
        return obj.total_failed if hasattr(obj, 'total_failed') else obj.plan_cases.filter(execution_status='failed').count()

    def get_not_run_count(self, obj):
        return obj.total_not_run if hasattr(obj, 'total_not_run') else obj.plan_cases.filter(execution_status='not_run').count()

    def get_running_count(self, obj):
        return obj.total_running if hasattr(obj, 'total_running') else obj.plan_cases.filter(execution_status='running').count()

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class TestPlanDetailSerializer(TestPlanSerializer):
    plan_cases = TestPlanCaseSerializer(many=True, read_only=True)

    class Meta(TestPlanSerializer.Meta):
        fields = TestPlanSerializer.Meta.fields + ['plan_cases']


class AddCaseToPlanSerializer(serializers.Serializer):
    """计划编排：批量添加用例，可指定类型与自动化任务"""
    test_case_ids = serializers.ListField(child=serializers.IntegerField(), required=True)
    case_type = serializers.ChoiceField(choices=TestPlanCase.CASE_TYPE_CHOICES, default='manual')
    # 自动化任务（case_type=automation时绑定；对全部传入用例生效）
    automation_task_id = serializers.IntegerField(required=False, allow_null=True)


class ExecuteCaseSerializer(serializers.Serializer):
    execution_status = serializers.ChoiceField(choices=TestPlanCase.EXECUTION_STATUS_CHOICES)
    actual_result = serializers.CharField(required=False, allow_blank=True)
