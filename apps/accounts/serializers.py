from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import serializers

from apps.organizations.serializers import save_uploaded_image

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    is_approved = serializers.SerializerMethodField()
    organizations = serializers.SerializerMethodField()
    memberships = serializers.SerializerMethodField()
    avatar = serializers.ImageField(required=False, write_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "full_name",
            "phone",
            "role",
            "is_staff",
            "is_superuser",
            "avatar_url",
            "avatar",
            "is_approved",
            "organizations",
            "memberships",
            "created_at",
        )
        read_only_fields = (
            "id",
            "email",
            "role",
            "is_staff",
            "is_superuser",
            "is_approved",
            "organizations",
            "memberships",
            "created_at",
        )

    def get_role(self, obj):
        if obj.is_superuser or obj.is_staff or getattr(obj, "role", "") == "admin":
            return "admin"
        return getattr(obj, "role", "customer") or "customer"

    def update(self, instance, validated_data):
        avatar_file = validated_data.pop("avatar", None)
        user = super().update(instance, validated_data)
        if avatar_file:
            user.avatar_url = save_uploaded_image(
                avatar_file, "avatars", self.context.get("request")
            )
            user.save(update_fields=["avatar_url", "updated_at"])
        return user

    def get_is_approved(self, obj):
        return bool(
            obj.is_active
            and (obj.is_superuser or obj.is_staff or getattr(obj, "is_approved", True))
        )

    def get_organizations(self, obj):
        from apps.organizations.models import Organization

        orgs = Organization.objects.filter(
            Q(owner=obj) | Q(members__user=obj)
        ).distinct()
        return [
            {
                "id": org.id,
                "name": org.name,
                "slug": org.slug,
                "city": org.city,
                "logo_url": org.logo_url,
                "cover_url": org.cover_url,
                "is_published": org.is_published,
            }
            for org in orgs
        ]

    def get_memberships(self, obj):
        return [
            {
                "organization_id": m.organization_id,
                "organization_name": m.organization.name,
                "role": m.role,
            }
            for m in obj.organization_memberships.select_related("organization").all()
        ]