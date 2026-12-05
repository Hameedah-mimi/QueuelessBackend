import logging
from django.contrib.auth import get_user_model
from django.db.models import Q
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.appointments.models import Appointment
from apps.notifications.models import Notification
from apps.notifications.services import notify
from .chat_serializers import ChatMessageSerializer, ConversationListSerializer
from .models import ChatMessage, Conversation, Organization
from .serializers import save_uploaded_image

logger = logging.getLogger(__name__)
User = get_user_model()


def _managed_orgs(user):
    return Organization.objects.filter(
        Q(owner=user) | Q(members__user=user)
    ).distinct()


class ConversationListView(APIView):
    """
    Returns conversations scoped to personal (customer) or organization workspace.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        scope = (request.query_params.get("scope") or "").strip().lower()
        org_id = (request.query_params.get("organization_id") or "").strip()

        if scope in ("personal", "customer"):
            conversations = Conversation.objects.filter(customer=user)
        elif scope in ("organization", "org", "org_manager"):
            conversations = Conversation.objects.filter(
                Q(organization__owner=user) | Q(organization__members__user=user)
            )
            if org_id and org_id.isdigit():
                conversations = conversations.filter(organization_id=int(org_id))
        else:
            conversations = Conversation.objects.filter(
                Q(customer=user)
                | Q(organization__owner=user)
                | Q(organization__members__user=user)
            )

        conversations = (
            conversations.select_related("organization__category", "customer")
            .distinct()
            .order_by("-last_message_at")
        )
        serializer = ConversationListSerializer(
            conversations, many=True, context={"request": request}
        )
        return Response(serializer.data)


class BookedCustomersView(APIView):
    """
    Returns distinct customers who have booked an appointment with the user's organization(s),
    so an organization can start a conversation with any booked customer first.
    """
    permission_classes = [IsAuthenticated]

    def get(self, request):
        orgs = _managed_orgs(request.user)
        org_id = (request.query_params.get("organization_id") or "").strip()
        if org_id and org_id.isdigit():
            orgs = orgs.filter(pk=int(org_id))

        appts = (
            Appointment.objects.filter(organization__in=orgs)
            .select_related("customer", "organization", "service")
            .order_by("-start_at")
        )

        existing_map = {
            (c.organization_id, c.customer_id): c.id
            for c in Conversation.objects.filter(organization__in=orgs)
        }

        seen = set()
        results = []
        for apt in appts:
            key = (apt.organization_id, apt.customer_id)
            if key in seen:
                continue
            seen.add(key)
            results.append({
                "customer_id": apt.customer_id,
                "name": apt.customer.full_name or apt.customer.email,
                "avatar_url": getattr(apt.customer, "avatar_url", "") or "",
                "organization_id": apt.organization_id,
                "organization_name": apt.organization.name,
                "last_service": apt.service.name if apt.service_id else "Appointment",
                "conversation_id": existing_map.get(key),
            })

        return Response(results)


class StartConversationView(APIView):
    """
    - Customer viewing an organization profile (booked OR unbooked):
      {"organization_id": id} -> starts/opens chat with that organization.
    - Organization starting a chat with a customer:
      {"organization_id": id, "customer_id": id} -> ONLY allowed if customer has booked with that org.
    """
    permission_classes = [IsAuthenticated]

    def post(self, request):
        org_id = request.data.get("organization_id")
        customer_id = request.data.get("customer_id")

        if not org_id:
            return Response(
                {"detail": "organization_id is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            organization = Organization.objects.get(id=org_id)
        except Organization.DoesNotExist:
            return Response(
                {"detail": "Organization not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if customer_id:
            is_org_staff = (
                organization.owner_id == request.user.id
                or organization.members.filter(user=request.user).exists()
                or request.user.is_staff
            )
            if not is_org_staff:
                return Response(
                    {"detail": "Only organization staff can initiate chats with customers."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            has_booked = Appointment.objects.filter(
                organization=organization,
                customer_id=customer_id,
            ).exists()
            if not has_booked:
                return Response(
                    {"detail": "Organizations can only message customers who have booked an appointment."},
                    status=status.HTTP_403_FORBIDDEN,
                )

            try:
                customer = User.objects.get(pk=customer_id)
            except User.DoesNotExist:
                return Response({"detail": "Customer not found."}, status=status.HTTP_404_NOT_FOUND)
        else:
            customer = request.user

        conversation, created = Conversation.objects.get_or_create(
            organization=organization,
            customer=customer,
        )
        serializer = ConversationListSerializer(conversation, context={"request": request})
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class SendMessageView(APIView):
    """
    Sends a text message and/or file/image attachment inside a conversation.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        try:
            conversation = Conversation.objects.select_related(
                "organization__owner", "customer"
            ).get(pk=pk)
        except Conversation.DoesNotExist:
            return Response(
                {"detail": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = request.user
        is_participant = (
            conversation.customer_id == user.id
            or conversation.organization.owner_id == user.id
            or conversation.organization.members.filter(user=user).exists()
        )
        if not (is_participant or user.is_staff or user.is_superuser):
            return Response(
                {"detail": "You do not have access to this conversation."},
                status=status.HTTP_403_FORBIDDEN,
            )

        text = (
            request.data.get("text")
            or request.data.get("content")
            or request.data.get("message")
            or request.data.get("body")
            or ""
        ).strip()

        upload = request.FILES.get("attachment") or request.FILES.get("file") or request.FILES.get("image")
        attachment_url = ""
        attachment_name = ""

        if upload is not None:
            if upload.size > 10 * 1024 * 1024:
                return Response(
                    {"detail": "Attachment cannot exceed 10 MB."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            attachment_url = save_uploaded_image(upload, "chat", request)
            attachment_name = upload.name[:255]

        if not text and not attachment_url:
            return Response(
                {"detail": "Please write a message or attach a file."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if len(text) > 5000:
            return Response(
                {"detail": "Messages cannot exceed 5,000 characters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        message = ChatMessage.objects.create(
            conversation=conversation,
            sender=user,
            text=text,
            attachment_url=attachment_url,
            attachment_name=attachment_name,
        )

        preview = text if text else f"Sent an attachment: {attachment_name or 'File'}"
        if len(preview) > 120:
            preview = f"{preview[:117]}..."

        if conversation.customer_id == user.id:
            recipients = [conversation.organization.owner]
            recipients.extend(
                member.user
                for member in conversation.organization.members.select_related("user").all()
            )
            title = f"New message from {user.full_name or user.email}"
            scope_hint = "organization"
        else:
            recipients = [conversation.customer]
            title = f"New message from {conversation.organization.name}"
            scope_hint = "personal"

        seen = set()
        for recipient in recipients:
            if recipient and recipient.pk != user.pk and recipient.pk not in seen:
                seen.add(recipient.pk)
                notify(
                    recipient,
                    Notification.Kind.MESSAGE,
                    title,
                    preview,
                    {
                        "conversation_id": conversation.pk,
                        "organization_id": conversation.organization_id,
                        "type": "chat",
                        "scope": scope_hint,
                    },
                )

        conversation.last_message_at = message.created_at
        conversation.save(update_fields=["last_message_at", "updated_at"])

        serializer = ChatMessageSerializer(message, context={"request": request})
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ConversationMessagesView(APIView):
    """
    Retrieves messages in a conversation, marks incoming messages as read,
    and also accepts POST so both /messages/ and /send/ work cleanly.
    """
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get(self, request, pk):
        try:
            conversation = Conversation.objects.get(pk=pk)
        except Conversation.DoesNotExist:
            return Response(
                {"detail": "Conversation not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        user = request.user
        is_owner = conversation.organization.owner_id == user.id
        is_member = conversation.organization.members.filter(user=user).exists()
        is_customer = conversation.customer_id == user.id

        if not (is_owner or is_member or is_customer or user.is_staff):
            return Response(
                {"detail": "You do not have access to this conversation."},
                status=status.HTTP_403_FORBIDDEN,
            )

        conversation.messages.filter(is_read=False).exclude(sender=user).update(is_read=True)
        messages = conversation.messages.select_related("sender").all().order_by("created_at")
        serializer = ChatMessageSerializer(messages, many=True, context={"request": request})
        return Response(serializer.data)

    def post(self, request, pk):
        return SendMessageView().post(request, pk)