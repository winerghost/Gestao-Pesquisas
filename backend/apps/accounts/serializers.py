from rest_framework import serializers

from .models import Membership, User


class MembershipSerializer(serializers.ModelSerializer):
    organization_id = serializers.UUIDField(source="organization.id", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = Membership
        fields = ["organization_id", "organization_name", "role"]
        read_only_fields = fields


class UserProfileSerializer(serializers.ModelSerializer):
    """Perfil do usuário autenticado: apenas os dados e organizações dele."""

    memberships = MembershipSerializer(many=True, read_only=True)

    class Meta:
        model = User
        fields = ["id", "email", "full_name", "memberships"]
        read_only_fields = fields
