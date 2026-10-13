"""
Test case serializers.
"""

from rest_framework import serializers
from .models import TestCase


class TestCaseSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    formatted_created_at = serializers.SerializerMethodField()
    formatted_updated_at = serializers.SerializerMethodField()
    # 手动传入时校验格式；唯一性在validate_case_number中校验（排除自身）
    case_number = serializers.CharField(required=False, allow_blank=True)

    class Meta:
        model = TestCase
        fields = [
            'id', 'case_number', 'title', 'description', 'module', 'priority', 'status',
            'preconditions', 'steps', 'expected_result',
            'product', 'project', 'version', 'automation_script', 'created_by',
            'created_by_name', 'created_at', 'formatted_created_at', 'updated_at', 'formatted_updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def validate_case_number(self, value):
        """格式与唯一性校验（更新时排除自身）"""
        if not value:
            return value
        TestCase.validate_case_number(value)
        qs = TestCase.objects.filter(case_number=value)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError(f'用例编号已存在: {value}')
        return value

    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        # 编号走模型层统一入口：格式/唯一校验、缺省自动分配、并发唯一索引兜底
        case_number = validated_data.pop('case_number', None) or None
        return TestCase.create_with_number(case_number=case_number, **validated_data)

    def get_formatted_created_at(self, obj):
        if obj.created_at:
            return obj.created_at.strftime('%Y-%m-%d %H:%M:%S')
        return None

    def get_formatted_updated_at(self, obj):
        if obj.updated_at:
            return obj.updated_at.strftime('%Y-%m-%d %H:%M:%S')
        return None


class TestCaseImportSerializer(serializers.Serializer):
    file = serializers.FileField(required=True)
