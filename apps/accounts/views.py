import logging

from django.contrib.auth import get_user_model
from rest_framework import generics, permissions, status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import audit
from apps.core.firebase_authentication import FirebaseAuthentication, _firebase_app
from .serializers import UserSerializer

User = get_user_model()
logger = logging.getLogger(__name__)


class FirebaseSessionView(APIView):
    """POST with a Firebase ID token to synchronize and return the Django profile."""
    authentication_classes = [FirebaseAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        audit.record(request.user, "auth.firebase_authenticated", request.user, request=request)
        return Response({"user": UserSerializer(request.user, context={"request": request}).data})


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_object(self):
        return self.request.user

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


class UserListView(generics.ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAdminUser]

    def get_queryset(self):
        queryset = User.objects.all().order_by("-created_at")
        return queryset


class UserDetailView(generics.RetrieveUpdateAPIView):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAdminUser]


class DeleteAccountView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request):
        user = request.user
        email = user.email
        if user.firebase_uid:
            try:
                from firebase_admin import auth as firebase_auth
                firebase_auth.delete_user(user.firebase_uid, app=_firebase_app())
            except Exception as exc:
                # Avoid deleting only the Django record while leaving a live Firebase identity behind.
                logger.exception("Could not delete Firebase identity for %s", email)
                return Response(
                    {"detail": "Firebase could not delete this account. Please try again later."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
        user.delete()
        logger.info("QueueLess account and Firebase identity deleted: %s", email)
        return Response({"detail": "Your QueueLess account has been deleted."}, status=status.HTTP_200_OK)




from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import audit
from apps.core.firebase_authentication import FirebaseAuthentication, _firebase_app
from .serializers import UserSerializer

User = get_user_model()
logger = logging.getLogger(__name__)


class FirebaseSessionView(APIView):
    """POST with a Firebase ID token to synchronize and return the Django profile."""
    authentication_classes = [FirebaseAuthentication]
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        audit.record(request.user, "auth.firebase_authenticated", request.user, request=request)
        return Response({"user": UserSerializer(request.user, context={"request": request}).data})


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_object(self):
        return self.request.user

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["request"] = self.request
        return context


class UserSearchView(APIView):
    """Discoverable QueueLess users so organizations can add teammates."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response([])

        users = (
            User.objects.filter(is_active=True)
            .filter(Q(full_name__icontains=q) | Q(email__icontains=q))
            .exclude(pk=request.user.pk)
            .order_by("full_name", "email")[:15]
        )
        return Response([
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "avatar_url": u.avatar_url,
            }
            for u in users
        ])


class UserListView(generics.ListAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAdminUser]

    def get_queryset(self):
        return User.objects.all().order_by("-created_at")


class UserDetailView(generics.RetrieveUpdateAPIView):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAdminUser]


class DeleteAccountView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request):
        user = request.user
        email = user.email
        if user.firebase_uid:
            try:
                from firebase_admin import auth as firebase_auth
                firebase_auth.delete_user(user.firebase_uid, app=_firebase_app())
            except Exception:
                logger.exception("Could not delete Firebase identity for %s", email)
                return Response(
                    {"detail": "Firebase could not delete this account. Please try again later."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
        user.delete()
        logger.info("QueueLess account and Firebase identity deleted: %s", email)
        return Response({"detail": "Your QueueLess account has been deleted."}, status=status.HTTP_200_OK)