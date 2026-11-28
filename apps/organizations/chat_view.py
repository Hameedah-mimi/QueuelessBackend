import logging
from django.db.models import Q
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Conversation, ChatMessage, Organization
from .chat_serializers import ChatMessageSerializer, ConversationListSerializer
from apps.notifications.models import Notification
from apps.notifications.services import notify

logger = logging.getLogger(__name__)


class ConversationListView(APIView):
    """
    Returns all conversations belonging to the authenticated user:
    either as a customer or as the business owner/manager.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        # Look for conversations where user is the customer OR the owner of the organization
        conversations = Conversation.objects.filter(
            Q(customer=user) | Q(organization__owner=user) | Q(organization__members__user=user)
        ).distinct().order_by("-last_message_at")

        serializer = ConversationListSerializer(conversations, many=True, context={"request": request})
        return Response(serializer.data)


class StartConversationView(APIView):
    """
    Initializes or retrieves an existing conversation between a customer and an organization.
    Payload: {"organization_id": "<uuid or int>"}
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        org_id = request.data.get("organization_id")
        if not org_id:
            return Response({"detail": "organization_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            organization = Organization.objects.get(id=org_id)
        except Organization.DoesNotExist:
            return Response({"detail": "Organization not found."}, status=status.HTTP_404_NOT_FOUND)

        # Get or create direct channel
        conversation, created = Conversation.objects.get_or_create(
            organization=organization,
            customer=request.user,
        )

        serializer = ConversationListSerializer(conversation, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class ConversationMessagesView(APIView):
    """
    Retrieves all messages in a conversation, and marks incoming messages as read.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            conversation = Conversation.objects.get(pk=pk)
        except Conversation.DoesNotExist:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        # Security: verify user is participant
        is_owner = conversation.organization.owner_id == user.id
        is_member = conversation.organization.members.filter(user=user).exists()
        is_customer = conversation.customer_id == user.id

        if not (is_owner or is_member or is_customer or user.is_staff):
            return Response({"detail": "You do not have access to this conversation."}, status=status.HTTP_403_FORBIDDEN)

        # Mark all incoming messages as read
        conversation.messages.filter(is_read=False).exclude(sender=user).update(is_read=True)

        messages = conversation.messages.all().order_by("created_at")
        serializer = ChatMessageSerializer(messages, many=True, context={"request": request})
        return Response(serializer.data)


class SendMessageView(APIView):
    """
    Appends a new text message to a conversation.
    Payload: {"text": "Hello, is my appointment still on for 2pm?"}
    """
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            conversation = Conversation.objects.get(pk=pk)
        except Conversation.DoesNotExist:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        is_participant = (conversation.customer_id == user.id or
                          conversation.organization.owner_id == user.id or
                          conversation.organization.members.filter(user=user).exists())
        if not (is_participant or user.is_staff or user.is_superuser):
            return Response({"detail": "You do not have access to this conversation."}, status=status.HTTP_403_FORBIDDEN)

        text = request.data.get("text", "").strip()
        if not text:
            return Response({"detail": "Message text cannot be empty."}, status=status.HTTP_400_BAD_REQUEST)
        if len(text) > 5000:
            return Response({"detail": "Messages cannot exceed 5,000 characters."}, status=status.HTTP_400_BAD_REQUEST)

        message = ChatMessage.objects.create(
            conversation=conversation,
            sender=request.user,
            text=text,
        )


        text = (
            request.data.get("text")
            or request.data.get("content")
            or request.data.get("message")
            or ""
        ).strip()

        # Notify the other side; notify() also sends an email when SMTP is enabled.
        if conversation.customer_id == user.id:
            recipients = [conversation.organization.owner]
            recipients.extend(member.user for member in conversation.organization.members.select_related("user").all())
        else:
            recipients = [conversation.customer]
        seen = set()
        for recipient in recipients:
            if recipient and recipient.pk != user.pk and recipient.pk not in seen:
                seen.add(recipient.pk)
                notify(recipient, Notification.Kind.SYSTEM, "New QueueLess message",
                       f"{user.full_name} sent you a message about {conversation.organization.name}.",
                       {"conversation_id": conversation.pk})

        # Update last_message_at timestamp
        conversation.last_message_at = message.created_at
        conversation.save(update_fields=["last_message_at", "updated_at"])

        serializer = ChatMessageSerializer(message, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)

class ConversationMessagesView(APIView):
    """
    Retrieves all messages in a conversation, marks incoming messages as read,
    and also accepts POST so both /messages/ and /send/ work cleanly.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            conversation = Conversation.objects.get(pk=pk)
        except Conversation.DoesNotExist:
            return Response({"detail": "Conversation not found."}, status=status.HTTP_404_NOT_FOUND)

        user = request.user
        is_owner = conversation.organization.owner_id == user.id
        is_member = conversation.organization.members.filter(user=user).exists()
        is_customer = conversation.customer_id == user.id

        if not (is_owner or is_member or is_customer or user.is_staff):
            return Response({"detail": "You do not have access to this conversation."}, status=status.HTTP_403_FORBIDDEN)

        conversation.messages.filter(is_read=False).exclude(sender=user).update(is_read=True)
        messages = conversation.messages.all().order_by("created_at")
        serializer = ChatMessageSerializer(messages, many=True, context={"request": request})
        return Response(serializer.data)

    def post(self, request, pk):
        return SendMessageView().post(request, pk)