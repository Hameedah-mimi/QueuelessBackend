from rest_framework import serializers

from .models import ContactMessage, Report, Review


class ReviewSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.full_name", read_only=True)
    customer_name = serializers.CharField(source="user.full_name", read_only=True)
    text = serializers.CharField(source="comment", required=False, write_only=True)

    class Meta:
        model = Review
        fields = (
            "id",
            "organization",
            "user",
            "user_name",
            "customer_name",
            "rating",
            "comment",
            "text",
            "helpful_count",
            "created_at",
        )
        read_only_fields = ("id", "user", "user_name", "customer_name", "helpful_count", "created_at")
        extra_kwargs = {"comment": {"required": False}}

    def validate(self, attrs):
        comment = (attrs.get("comment") or "").strip()
        if not comment:
            raise serializers.ValidationError({"comment": "Please write a review comment."})
        attrs["comment"] = comment
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["text"] = instance.comment
        return data


class ReportSerializer(serializers.ModelSerializer):
    reporter_email = serializers.EmailField(source="reporter.email", read_only=True)
    description = serializers.CharField(source="details", read_only=True)

    class Meta:
        model = Report
        fields = (
            "id",
            "reporter",
            "reporter_email",
            "target_type",
            "target_id",
            "target_name",
            "reason",
            "details",
            "description",
            "status",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "reporter", "reporter_email", "description", "created_at", "updated_at")


class ContactMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ContactMessage
        fields = ("id", "name", "email", "subject", "message", "created_at")
        read_only_fields = ("id", "created_at")