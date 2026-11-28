from rest_framework.permissions import BasePermission


class IsRole(BasePermission):
    roles = ()
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.role in self.roles)


class IsCustomer(BasePermission):
    """All active universal QueueLess accounts may act as customers."""
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class IsOrgManager(BasePermission):
    """Organization owners and manager members may manage organization resources."""
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated or not user.is_active:
            return False
        if user.is_superuser or user.is_staff or user.role == "admin":
            return True
        from apps.organizations.models import Organization
        return Organization.objects.filter(owner=user).exists() or user.organization_memberships.filter(role__in=("owner", "manager")).exists()


class IsWorkerRole(BasePermission):
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_active and user.worker_profiles.exists())


class IsPlatformAdmin(IsRole):
    roles = ("admin",)
    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.is_staff or user.is_superuser or user.role == "admin"))
