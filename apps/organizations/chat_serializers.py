from rest_framework import serializers
from .models import Conversation, ChatMessage


class ChatMessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source="sender.full_name", read_only=True)
    sender_email = serializers.EmailField(source="sender.email", read_only=True)
    sender_avatar = serializers.SerializerMethodField()
    is_me = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()
    content = serializers.CharField(source="text", read_only=True)

    class Meta:
        model = ChatMessage
        fields = (
            "id",
            "conversation",
            "sender",
            "sender_name",
            "sender_email",
            "sender_avatar",
            "text",
            "content",
            "is_read",
            "is_me",
            "is_mine",
            "created_at",
        )
        read_only_fields = ("id", "sender", "is_read", "created_at")

    def get_sender_avatar(self, obj):
        return obj.sender.avatar_url or None

    def get_is_me(self, obj):
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            return obj.sender_id == request.user.id
        return False

    def get_is_mine(self, obj):
        return self.get_is_me(obj)


class ConversationListSerializer(serializers.ModelSerializer):
    org_name = serializers.CharField(source="organization.name", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    org_logo = serializers.CharField(source="organization.logo_url", read_only=True)
    customer_name = serializers.CharField(source="customer.full_name", read_only=True)
    customer_avatar = serializers.SerializerMethodField()
    title = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    latest_message = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = (
            "id",
            "organization",
            "org_name",
            "organization_name",
            "org_logo",
            "customer",
            "customer_name",
            "customer_avatar",
            "title",
            "last_message",
            "last_message_at",
            "latest_message",
            "unread_count",
        )
        read_only_fields = fields

    def get_title(self, obj):
        request = self.context.get("request")
        if request and request.user.is_authenticated and obj.customer_id != request.user.id:
            return obj.customer.full_name or obj.customer.email
        return obj.organization.name

    def get_customer_avatar(self, obj):
        return obj.customer.avatar_url or None

    def get_last_message(self, obj):
        last_msg = obj.messages.order_by("-created_at").first()
        return last_msg.text if last_msg else ""

    def get_latest_message(self, obj):
        last_msg = obj.messages.order_by("-created_at").first()
        if last_msg:
            request = self.context.get("request")
            user_id = request.user.id if request and request.user.is_authenticated else None
            return {
                "text": last_msg.text,
                "created_at": last_msg.created_at,
                "is_me": last_msg.sender_id == user_id,
            }
        return None

    def get_unread_count(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return 0
        return obj.messages.filter(is_read=False).exclude(sender=request.user).count()