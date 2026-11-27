from rest_framework import serializers

from apps.core.models import Branch


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "code", "name", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]


class CurrentMemberSerializer(serializers.Serializer):
    membership_id = serializers.UUIDField()
    display_name = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())
    permissions = serializers.ListField(child=serializers.CharField())
    modules = serializers.ListField(child=serializers.CharField())
    branch_id = serializers.UUIDField(allow_null=True)
    branches = BranchSerializer(many=True)
    subscription_status = serializers.CharField(allow_null=True)
    mfa_enrollment_required = serializers.BooleanField()
