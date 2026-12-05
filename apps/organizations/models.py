from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils.text import slugify

from apps.core.models import TimeStampedModel

WEEKDAYS = [
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
]


class Category(TimeStampedModel):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    icon = models.CharField(
        max_length=40,
        blank=True,
        help_text="Lucide icon name, e.g. 'scissors', 'stethoscope', 'wrench', 'building-2'."
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Organization(TimeStampedModel):
    """
    LinkedIn-style Company/Organization profile.
    Any universal user can create and own an Organization.
    """
    class Verification(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        PENDING = "pending", "Pending review"
        VERIFIED = "verified", "Verified"
        REJECTED = "rejected", "Rejected"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_organizations"
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True, blank=True)
    description = models.TextField(blank=True)
    category = models.ForeignKey(
        Category,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="organizations"
    )

    logo_url = models.URLField(blank=True)
    cover_url = models.URLField(blank=True)

    # Physical venue address & GPS coordinates for distance calculation
    address = models.CharField(max_length=255, help_text="Street address")
    city = models.CharField(max_length=80, default="Lagos", db_index=True)
    state = models.CharField(max_length=80, default="Lagos")
    latitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        default=Decimal("6.428100"),
        help_text="Latitude for distance calculation"
    )
    longitude = models.DecimalField(
        max_digits=9,
        decimal_places=6,
        default=Decimal("3.421900"),
        help_text="Longitude for distance calculation"
    )

    phone = models.CharField(max_length=32, blank=True)
    email = models.EmailField(blank=True)
    timezone = models.CharField(max_length=64, default="Africa/Lagos")

    is_published = models.BooleanField(default=True, db_index=True)
    verification_status = models.CharField(
        max_length=12,
        choices=Verification.choices,
        default=Verification.VERIFIED
    )

    # Booking & Queue rules
    min_notice_minutes = models.PositiveIntegerField(default=60)
    max_advance_days = models.PositiveIntegerField(
        default=60,
        validators=[MinValueValidator(1), MaxValueValidator(365)]
    )
    cancellation_deadline_hours = models.PositiveIntegerField(default=2)
    slot_step_minutes = models.PositiveIntegerField(
        default=15,
        validators=[MinValueValidator(5), MaxValueValidator(120)]
    )
    auto_confirm = models.BooleanField(default=True)
    accepts_walk_ins = models.BooleanField(default=True, help_text="Enables digital queue.")

    worker_selection_fee = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Extra fee charged when a customer chooses a specific specialist.",
    )

    # Rating metrics
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal("5.00"))
    rating_count = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["is_published", "city"])]

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        if not self.slug:
            base = slugify(self.name) or "organization"
            slug, n = base, 2
            while Organization.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug

        super().save(*args, **kwargs)

        # Auto-create default Mon-Sat hours, owner's Worker profile, and OrganizationMember
        if is_new:
            from datetime import time as dt_time

            for weekday in range(6):  # Monday (0) - Saturday (5)
                OperatingHour.objects.get_or_create(
                    organization=self,
                    weekday=weekday,
                    defaults={
                        "open_time": dt_time(9, 0),
                        "close_time": dt_time(18, 0),
                        "is_closed": False,
                    },
                )

            if self.owner:
                owner_name = getattr(self.owner, "full_name", "") or self.owner.email.split("@")[0]
                Worker.objects.get_or_create(
                    organization=self,
                    user=self.owner,
                    defaults={
                        "name": owner_name,
                        "role_title": "Primary Specialist / Owner",
                        "is_active": True,
                    },
                )
                OrganizationMember.objects.get_or_create(
                    organization=self,
                    user=self.owner,
                    defaults={"role": OrganizationMember.Role.OWNER},
                )

    @property
    def is_verified(self):
        return self.verification_status == self.Verification.VERIFIED

    @property
    def location(self):
        parts = [self.address, self.city, self.state]
        return ", ".join([p for p in parts if p])

    def __str__(self):
        return self.name


class OrganizationMember(TimeStampedModel):
    """
    Allows any user to be an admin, manager, or staff in one or more organizations (like LinkedIn).
    """
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        MANAGER = "manager", "Manager"
        STAFF = "staff", "Staff"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organization_memberships")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STAFF)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["organization", "user"], name="unique_org_member")
        ]

    def __str__(self):
        return f"{self.user} - {self.organization} ({self.role})"


class OrganizationImage(TimeStampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="images")
    image_url = models.URLField()
    caption = models.CharField(max_length=160, blank=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "id"]


class OperatingHour(TimeStampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="operating_hours")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    open_time = models.TimeField()
    close_time = models.TimeField()
    is_closed = models.BooleanField(default=False)

    class Meta:
        ordering = ["weekday", "open_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(close_time__gt=F("open_time")),
                name="operatinghour_close_after_open"
            )
        ]

    def __str__(self):
        return f"{self.organization} {self.get_weekday_display()} {self.open_time}-{self.close_time}"


class Service(TimeStampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="services")
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    duration_minutes = models.PositiveIntegerField(default=45, validators=[MinValueValidator(5), MaxValueValidator(1440)])
    image_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "name"], name="unique_service_name_per_org")
        ]

    def __str__(self):
        return f"{self.name} ({self.organization})"


class Worker(TimeStampedModel):
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="workers")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="worker_profiles"
    )
    name = models.CharField(max_length=150)
    role_title = models.CharField(max_length=100, blank=True)
    bio = models.TextField(blank=True)
    photo_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True, help_text="Inactive workers cannot be booked.")
    services = models.ManyToManyField(Service, through="WorkerService", related_name="workers", blank=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new and not self.schedules.exists():
            from datetime import time as dt_time

            for weekday in range(6):  # Monday - Saturday
                WorkerSchedule.objects.create(
                    worker=self,
                    weekday=weekday,
                    start_time=dt_time(9, 0),
                    end_time=dt_time(18, 0),
                )

    def __str__(self):
        return f"{self.name} ({self.organization})"


class WorkerService(models.Model):
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE)
    service = models.ForeignKey(Service, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["worker", "service"], name="unique_worker_service")
        ]


class WorkerSchedule(TimeStampedModel):
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name="schedules")
    weekday = models.PositiveSmallIntegerField(choices=WEEKDAYS)
    start_time = models.TimeField()
    end_time = models.TimeField()
    break_start = models.TimeField(null=True, blank=True)
    break_end = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")),
                name="workerschedule_end_after_start"
            )
        ]


class AvailabilityBlock(TimeStampedModel):
    worker = models.ForeignKey(Worker, on_delete=models.CASCADE, related_name="blocks")
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.CharField(max_length=160, blank=True)

    class Meta:
        ordering = ["start_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")),
                name="availabilityblock_end_after_start"
            )
        ]


class Favourite(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favourites")
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="favourited_by")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "organization"], name="unique_favourite")
        ]


# =====================================================================
# IN-APP CHATBOX & MESSAGING ENGINE
# =====================================================================

class Conversation(TimeStampedModel):
    """
    Direct messaging channel between a customer and a service provider/organization.
    """
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="conversations")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="customer_conversations")
    last_message_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-last_message_at"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "customer"], name="unique_org_customer_conversation")
        ]

    def __str__(self):
        return f"{self.customer} <-> {self.organization}"


class ChatMessage(TimeStampedModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_messages")
    text = models.TextField(blank=True)
    attachment_url = models.URLField(blank=True)
    attachment_name = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Message by {self.sender} at {self.created_at}"