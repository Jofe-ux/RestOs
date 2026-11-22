from rest_framework import serializers

from apps.core.models import Branch


class BranchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Branch
        fields = ["id", "code", "name", "is_active", "created_at"]
        read_only_fields = ["id", "created_at"]
