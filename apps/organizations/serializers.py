import importlib
import os
import uuid
from django.conf import settings
from django.core.files.storage import default_storage
from django.db.models import Q
from rest_framework import serializers

from .models import (
    AvailabilityBlock,
    Category,
    OperatingHour,
    Organization,
    OrganizationImage,
    Service,
    Worker,
    WorkerSchedule,
)


def save_uploaded_image(image_file, folder, request=None):
    """Upload to Cloudinary when configured, otherwise save to MEDIA_ROOT."""
    cloudinary_url = os.environ.get("CLOUDINARY_URL", "").strip()
    if cloudinary_url:
        from urllib.parse import urlparse
        import cloudinary
        import cloudinary.uploader

        parsed = urlparse(cloudinary_url)
        cloudinary.config(
            cloud_name=parsed.hostname,
            api_key=parsed.username,
            api_secret=parsed.password,
            secure=True,
        )
        result = cloudinary.uploader.upload(
            image_file,
            folder=f"queueless/{folder}",
            resource_type="auto",
        )
        return result["secure_url"]

    ext = os.path.splitext(image_file.name)[1].lower() or ".jpg"
    filename = f"{folder}/{uuid.uuid4().hex}{ext}"
    saved_path = default_storage.save(filename, image_file)
    rel_url = f"{settings.MEDIA_URL.rstrip('/')}/{saved_path.lstrip('/')}"
    if request is not None:
        return request.build_absolute_uri(rel_url)
    return rel_url


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "slug", "icon")


class OperatingHourSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())

    class Meta:
        model = OperatingHour
        fields = ("id", "organization", "weekday", "open_time", "close_time", "is_closed")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get("request"), "user", None)
        if user and user.is_authenticated:
            self.fields["organization"].queryset = Organization.objects.filter(
                Q(owner=user) | Q(members__user=user, members__role__in=("owner", "manager"))
            ).distinct()

    def validate(self, attrs):
        if attrs.get("close_time") and attrs.get("open_time") and attrs["close_time"] <= attrs["open_time"]:
            raise serializers.ValidationError("Closing time must be after opening time.")
        return attrs


class OperatingHourPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = OperatingHour
        fields = ("weekday", "open_time", "close_time", "is_closed")


class OrganizationImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrganizationImage
        fields = ("id", "image_url", "caption", "position")


class ServiceSerializer(serializers.ModelSerializer):
    duration = serializers.IntegerField(source="duration_minutes", required=False)
    image = serializers.ImageField(required=False, write_only=True)

    class Meta:
        model = Service
        fields = (
            "id",
            "organization",
            "name",
            "description",
            "price",
            "duration_minutes",
            "duration",
            "image_url",
            "image",
            "is_active",
            "created_at",
        )
        read_only_fields = ("id", "organization", "is_active", "created_at")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get("request"), "user", None)
        if user and user.is_authenticated:
            self.fields["organization"].queryset = Organization.objects.filter(
                Q(owner=user) | Q(members__user=user, members__role__in=("owner", "manager"))
            ).distinct()

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        name = attrs.get("name") or getattr(self.instance, "name", None)
        qs = Service.objects.filter(organization=org, name__iexact=name)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if org and name and qs.exists():
            raise serializers.ValidationError({"name": "This organization already has a service with that name."})
        return attrs

    def create(self, validated_data):
        image_file = validated_data.pop("image", None)
        service = super().create(validated_data)
        if image_file:
            service.image_url = save_uploaded_image(image_file, "services", self.context.get("request"))
            service.save(update_fields=["image_url", "updated_at"])
        return service

    def update(self, instance, validated_data):
        image_file = validated_data.pop("image", None)
        service = super().update(instance, validated_data)
        if image_file:
            service.image_url = save_uploaded_image(image_file, "services", self.context.get("request"))
            service.save(update_fields=["image_url", "updated_at"])
        return service


class ServicePublicSerializer(serializers.ModelSerializer):
    organization_id = serializers.IntegerField(read_only=True)
    duration = serializers.IntegerField(source="duration_minutes", read_only=True)
    image = serializers.CharField(source="image_url", read_only=True)

    class Meta:
        model = Service
        fields = (
            "id",
            "organization_id",
            "name",
            "description",
            "price",
            "duration_minutes",
            "duration",
            "image_url",
            "image",
        )


class WorkerPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = Worker
        fields = ("id", "name", "role_title", "bio", "photo_url")


class WorkerSerializer(serializers.ModelSerializer):
    """Manager view of a worker. `service_ids` assigns which services this worker provides."""

    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    service_ids = serializers.PrimaryKeyRelatedField(
        many=True, queryset=Service.objects.none(), source="services", required=False
    )
    user_email = serializers.EmailField(
        write_only=True,
        required=False,
        allow_blank=True,
        help_text="Link this worker profile to an existing QueueLess account.",
    )
    photo = serializers.ImageField(required=False, write_only=True)

    class Meta:
        model = Worker
        fields = (
            "id",
            "organization",
            "name",
            "role_title",
            "bio",
            "photo_url",
            "photo",
            "is_active",
            "service_ids",
            "user_email",
            "user",
        )
        read_only_fields = ("user",)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get("request"), "user", None)
        if user and user.is_authenticated:
            managed_orgs = Organization.objects.filter(
                Q(owner=user) | Q(members__user=user, members__role__in=("owner", "manager"))
            ).distinct()
            self.fields["organization"].queryset = managed_orgs
            self.fields["service_ids"].child_relation.queryset = Service.objects.filter(
                organization__in=managed_orgs
            )

    def create(self, validated_data):
        photo_file = validated_data.pop("photo", None)
        worker = super().create(validated_data)
        if photo_file:
            worker.photo_url = save_uploaded_image(photo_file, "workers", self.context.get("request"))
            worker.save(update_fields=["photo_url", "updated_at"])
        if worker.user_id:
            from .models import OrganizationMember

            OrganizationMember.objects.get_or_create(
                organization=worker.organization,
                user=worker.user,
                defaults={"role": OrganizationMember.Role.STAFF},
            )
        return worker

    def update(self, instance, validated_data):
        photo_file = validated_data.pop("photo", None)
        worker = super().update(instance, validated_data)
        if photo_file:
            worker.photo_url = save_uploaded_image(photo_file, "workers", self.context.get("request"))
            worker.save(update_fields=["photo_url", "updated_at"])
        return worker

    def validate(self, attrs):
        org = attrs.get("organization") or getattr(self.instance, "organization", None)
        for service in attrs.get("services", []):
            if service.organization_id != org.id:
                raise serializers.ValidationError(
                    {"service_ids": "A worker can only be assigned services from their own organization."}
                )
        email = attrs.pop("user_email", None)
        if email:
            from django.contrib.auth import get_user_model

            User = get_user_model()
            try:
                linked = User.objects.get(email__iexact=email)
            except User.DoesNotExist:
                raise serializers.ValidationError(
                    {"user_email": "No QueueLess account exists with that email. Ask the person to create an account first."}
                )
            clash = Worker.objects.filter(user=linked)
            if self.instance:
                clash = clash.exclude(pk=self.instance.pk)
            if clash.exists():
                raise serializers.ValidationError({"user_email": "That account is already linked to a worker profile."})
            attrs["user"] = linked
        return attrs


class WorkerScheduleSerializer(serializers.ModelSerializer):
    worker = serializers.PrimaryKeyRelatedField(queryset=Worker.objects.none())

    class Meta:
        model = WorkerSchedule
        fields = ("id", "worker", "weekday", "start_time", "end_time", "break_start", "break_end")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get("request"), "user", None)
        if user and user.is_authenticated:
            self.fields["worker"].queryset = Worker.objects.filter(
                Q(organization__owner=user)
                | Q(organization__members__user=user, organization__members__role__in=("owner", "manager"))
            ).distinct()

    def validate(self, attrs):
        start = attrs.get("start_time", getattr(self.instance, "start_time", None))
        end = attrs.get("end_time", getattr(self.instance, "end_time", None))
        b_start = attrs.get("break_start", getattr(self.instance, "break_start", None))
        b_end = attrs.get("break_end", getattr(self.instance, "break_end", None))
        if start and end and end <= start:
            raise serializers.ValidationError("End time must be after start time.")
        if (b_start is None) != (b_end is None):
            raise serializers.ValidationError("Provide both break_start and break_end, or neither.")
        if b_start and b_end and not (start <= b_start < b_end <= end):
            raise serializers.ValidationError("The break must sit inside the working window.")
        return attrs


class AvailabilityBlockSerializer(serializers.ModelSerializer):
    worker = serializers.PrimaryKeyRelatedField(queryset=Worker.objects.none())

    class Meta:
        model = AvailabilityBlock
        fields = ("id", "worker", "start_at", "end_at", "reason")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get("request"), "user", None)
        if user and user.is_authenticated:
            self.fields["worker"].queryset = Worker.objects.filter(
                Q(organization__owner=user)
                | Q(organization__members__user=user, organization__members__role__in=("owner", "manager"))
            ).distinct()

    def validate(self, attrs):
        if attrs["end_at"] <= attrs["start_at"]:
            raise serializers.ValidationError("End must be after start.")
        return attrs


class OrganizationListSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name", read_only=True, default=None)
    category_slug = serializers.CharField(source="category.slug", read_only=True, default=None)
    is_verified = serializers.BooleanField(read_only=True)
    starting_price = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True, default=None)
    is_favourite = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()
    location = serializers.CharField(read_only=True)
    rating = serializers.DecimalField(source="rating_avg", max_digits=3, decimal_places=2, read_only=True)
    reviews = serializers.IntegerField(source="rating_count", read_only=True)

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "category",
            "category_slug",
            "logo_url",
            "cover_url",
            "image",
            "city",
            "address",
            "location",
            "latitude",
            "longitude",
            "rating_avg",
            "rating_count",
            "rating",
            "reviews",
            "is_verified",
            "starting_price",
            "accepts_walk_ins",
            "is_favourite",  
            "worker_selection_fee",
        )

    def get_is_favourite(self, obj):
        fav_ids = self.context.get("favourite_ids")
        return obj.id in fav_ids if fav_ids is not None else False

    def get_image(self, obj):
        return obj.cover_url or obj.logo_url or ""


class OrganizationDetailSerializer(OrganizationListSerializer):
    images = OrganizationImageSerializer(many=True, read_only=True)
    gallery = serializers.SerializerMethodField()
    operating_hours = serializers.SerializerMethodField()
    services = serializers.SerializerMethodField()
    workers = serializers.SerializerMethodField()

    class Meta(OrganizationListSerializer.Meta):
        fields = OrganizationListSerializer.Meta.fields + (
            "description",
            "phone",
            "email",
            "state",
            "timezone",
            "min_notice_minutes",
            "max_advance_days",
            "cancellation_deadline_hours",
            "auto_confirm",
            "images",
            "gallery",
            "operating_hours",
            "services",
            "workers",
        )

    def get_gallery(self, obj):
        return [img.image_url for img in obj.images.all() if img.image_url]

    def get_operating_hours(self, obj):
        return OperatingHourPublicSerializer(obj.operating_hours.filter(is_closed=False), many=True).data

    def get_services(self, obj):
        return ServicePublicSerializer(obj.services.filter(is_active=True), many=True).data

    def get_workers(self, obj):
        return WorkerPublicSerializer(obj.workers.filter(is_active=True), many=True).data


class OrganizationManageSerializer(serializers.ModelSerializer):
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=Category.objects.filter(is_active=True),
        source="category",
        required=False,
        allow_null=True,
    )
    logo = serializers.ImageField(required=False, write_only=True)
    cover = serializers.ImageField(required=False, write_only=True)

    class Meta:
        model = Organization
        fields = (
            "id",
            "name",
            "slug",
            "description",
            "category_id",
            "logo_url",
            "cover_url",
            "logo",
            "cover",
            "address",
            "city",
            "state",
            "latitude",
            "longitude",
            "phone",
            "email",
            "timezone",
            "min_notice_minutes",
            "max_advance_days",
            "cancellation_deadline_hours",
            "slot_step_minutes",
            "auto_confirm",
            "accepts_walk_ins",
            "worker_selection_fee",
            "is_published",
            "verification_status",
            "rating_avg",
            "rating_count",
        )
        read_only_fields = ("slug", "is_published", "verification_status", "rating_avg", "rating_count")

    def validate_timezone(self, value):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Unknown timezone. Use an IANA name such as 'Africa/Lagos'.")
        return value

    def create(self, validated_data):
        logo_file = validated_data.pop("logo", None)
        cover_file = validated_data.pop("cover", None)
        org = super().create(validated_data)
        changed = []
        if logo_file:
            org.logo_url = save_uploaded_image(logo_file, "organizations/logos", self.context.get("request"))
            changed.append("logo_url")
        if cover_file:
            org.cover_url = save_uploaded_image(cover_file, "organizations/covers", self.context.get("request"))
            changed.append("cover_url")
        if changed:
            org.save(update_fields=changed + ["updated_at"])
        return org

    def update(self, instance, validated_data):
        logo_file = validated_data.pop("logo", None)
        cover_file = validated_data.pop("cover", None)
        org = super().update(instance, validated_data)
        changed = []
        if logo_file:
            org.logo_url = save_uploaded_image(logo_file, "organizations/logos", self.context.get("request"))
            changed.append("logo_url")
        if cover_file:
            org.cover_url = save_uploaded_image(cover_file, "organizations/covers", self.context.get("request"))
            changed.append("cover_url")
        if changed:
            org.save(update_fields=changed + ["updated_at"])
        return org


class OrganizationImageManageSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    image = serializers.ImageField(required=False, write_only=True)
    image_url = serializers.URLField(required=False, allow_blank=True)

    class Meta:
        model = OrganizationImage
        fields = ("id", "organization", "image_url", "image", "caption", "position")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        user = getattr(self.context.get("request"), "user", None)
        if user and user.is_authenticated:
            self.fields["organization"].queryset = Organization.objects.filter(
                Q(owner=user) | Q(members__user=user, members__role__in=("owner", "manager"))
            ).distinct()

    def create(self, validated_data):
        image_file = validated_data.pop("image", None)
        if image_file and not validated_data.get("image_url"):
            validated_data["image_url"] = save_uploaded_image(
                image_file, "organizations/gallery", self.context.get("request")
            )
        return super().create(validated_data)