from rest_framework import serializers

from apps.appointments.models import Appointment
from .models import ChatMessage, Conversation


class ChatMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    body = serializers.CharField(source="text", read_only=True)
    content = serializers.CharField(source="text", read_only=True)
    is_me = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()
    is_sender = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = (
            "id",
            "conversation",
            "sender",
            "sender_name",
            "text",
            "body",
            "content",
            "attachment_url",
            "attachment_name",
            "is_me",
            "is_mine",
            "is_sender",
            "is_read",
            "created_at",
        )
        read_only_fields = fields

    def _is_caller(self, obj):
        request = self.context.get("request")
        return bool(request and request.user.is_authenticated and obj.sender_id == request.user.id)

    def get_is_me(self, obj):
        return self._is_caller(obj)

    def get_is_mine(self, obj):
        return self._is_caller(obj)

    def get_is_sender(self, obj):
        return self._is_caller(obj)


class ConversationListSerializer(serializers.ModelSerializer):
    organization_id = serializers.IntegerField(read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    customer_id = serializers.IntegerField(read_only=True)
    customer_name = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    name = serializers.SerializerMethodField()
    subtitle = serializers.SerializerMethodField()
    avatar_url = serializers.SerializerMethodField()
    is_verified = serializers.SerializerMethodField()
    is_org_side = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    last_message_text = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = (
            "id",
            "organization_id",
            "organization_name",
            "customer_id",
            "customer_name",
            "title",
            "name",
            "subtitle",
            "avatar_url",
            "is_verified",
            "is_org_side",
            "last_message",
            "last_message_text",
            "last_message_at",
            "unread_count",
        )

    def _is_org_view(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        scope = (request.query_params.get("scope") or "").strip().lower()
        if scope in ("personal", "customer"):
            return False
        if scope in ("organization", "org", "org_manager"):
            return True
        return obj.customer_id != request.user.id

    def get_is_org_side(self, obj):
        return self._is_org_view(obj)

    def get_customer_name(self, obj):
        return obj.customer.full_name or obj.customer.email

    def get_title(self, obj):
        return self.get_customer_name(obj) if self._is_org_view(obj) else obj.organization.name

    def get_name(self, obj):
        return self.get_title(obj)

    def get_subtitle(self, obj):
        if self._is_org_view(obj):
            booked = Appointment.objects.filter(
                organization_id=obj.organization_id,
                customer_id=obj.customer_id,
            ).exists()
            return "Booked Client" if booked else "Profile Inquiry"
        return obj.organization.category.name if obj.organization.category else "QueueLess Partner"

    def get_avatar_url(self, obj):
        if self._is_org_view(obj):
            return getattr(obj.customer, "avatar_url", "") or ""
        return obj.organization.logo_url or obj.organization.cover_url or ""

    def get_is_verified(self, obj):
        if self._is_org_view(obj):
            return Appointment.objects.filter(
                organization_id=obj.organization_id,
                customer_id=obj.customer_id,
            ).exists()
        return obj.organization.is_verified

    def _last_msg(self, obj):
        return obj.messages.order_by("-created_at", "-id").first()

    def get_last_message_text(self, obj):
        msg = self._last_msg(obj)
        if not msg:
            return ""
        if msg.text:
            return msg.text
        if msg.attachment_name or msg.attachment_url:
            return f"Attachment: {msg.attachment_name or 'File'}"
        return ""

    def get_last_message(self, obj):
        return self.get_last_message_text(obj)

    def get_unread_count(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return 0
        return obj.messages.filter(is_read=False).exclude(sender=request.user).count()