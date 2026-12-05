from django.core.management.base import BaseCommand

from apps.appointments.services import send_upcoming_reminders


class Command(BaseCommand):
    help = "Send reminder notifications for appointments starting within the next hour."

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=60)

    def handle(self, *args, **options):
        count = send_upcoming_reminders(minutes_ahead=options["minutes"])
        self.stdout.write(self.style.SUCCESS(f"Sent {count} appointment reminder(s)."))