"""Create demo data that matches the Figma screens:  python manage.py seed_demo"""
import os
from datetime import time

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.organizations.models import (
    Category,
    OperatingHour,
    Organization,
    Service,
    Worker,
    WorkerSchedule,
    WorkerService,
)

User = get_user_model()
PASSWORD = os.environ.get("DEMO_PASSWORD", "QueueLess-Demo-2026!")


class Command(BaseCommand):
    help = "Create demo categories, users, a published organization with services, workers and schedules."

    @transaction.atomic
    def handle(self, *args, **options):
        cats = {}
        for name, icon in [("Beauty & Personal Care", "scissors"), ("Health", "heart"), ("Fitness", "activity"),
                           ("Repair", "tool"), ("Spa & Wellness", "star")]:
            cats[name], _ = Category.objects.get_or_create(name=name, defaults={"icon": icon})

        def user(email, name, role, phone=""):
            u, created = User.objects.get_or_create(email=email, defaults={"full_name": name, "role": role, "phone": phone})
            if created:
                u.set_password(PASSWORD)
                u.save()
            return u

        customer = user("adeyemi@example.com", "Adeyemi Hameedah", "customer", "+2348012345678")
        owner = user("manager@glowbeauty.example", "Glow Beauty Manager", "org_manager")
        sarah_user = user("sarah@glowbeauty.example", "Sarah Johnson", "worker")

        org, created = Organization.objects.get_or_create(
            name="Glow Beauty Salon",
            defaults=dict(
                owner=owner, category=cats["Beauty & Personal Care"], description="Professional beauty services to help you look and feel your best.",
                address="12 Admiralty Way, Lekki Phase 1", city="Lagos", state="Lagos", phone="+2348012345678",
                is_published=True, verification_status=Organization.Verification.VERIFIED, rating_avg="4.80", rating_count=124,
            ),
        )
        if created:
            for weekday in range(7):
                OperatingHour.objects.create(organization=org, weekday=weekday, open_time=time(8), close_time=time(20))
            services = {}
            for name, price, minutes in [("Hair Styling", 15000, 60), ("Braiding", 20000, 90), ("Hair Treatment", 25000, 60),
                                         ("Facial Treatment", 18000, 60), ("Manicure", 10000, 45)]:
                services[name] = Service.objects.create(organization=org, name=name, price=price, duration_minutes=minutes)
            team = [("Sarah Johnson", "Senior Stylist", sarah_user, ["Hair Styling", "Braiding", "Hair Treatment"]),
                    ("Grace Williams", "Stylist", None, ["Hair Styling", "Braiding"]),
                    ("Mary Smith", "Senior Stylist", None, ["Hair Treatment", "Facial Treatment"]),
                    ("Blessing Udo", "Nail Technician", None, ["Manicure"])]
            for name, title, linked, service_names in team:
                worker = Worker.objects.create(organization=org, name=name, role_title=title, user=linked)
                for sname in service_names:
                    WorkerService.objects.create(worker=worker, service=services[sname])
                for weekday in range(6):  # Monday-Saturday
                    WorkerSchedule.objects.create(worker=worker, weekday=weekday, start_time=time(9), end_time=time(18),
                                                  break_start=time(12, 30), break_end=time(13, 30))

        self.stdout.write(self.style.SUCCESS("Demo data ready."))
        self.stdout.write(f"  customer : {customer.email}")
        self.stdout.write(f"  manager  : {owner.email}")
        self.stdout.write(f"  worker   : {sarah_user.email}")
        self.stdout.write(f"  password : {PASSWORD}  (set DEMO_PASSWORD to change)")
