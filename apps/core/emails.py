# apps/core/emails.py
import logging
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def send_booking_confirmation_email(appointment, customer_email):
    """Sends confirmation email when an appointment is booked."""
    subject = f"Booking Confirmed: {appointment.service_name} at {appointment.org_name if hasattr(appointment, 'org_name') else 'QueueLess'}"

    date_str = str(appointment.date)
    time_str = str(appointment.time)
    service_str = str(appointment.service_name)
    worker_str = getattr(appointment, 'worker_name', 'Assigned Specialist')
    price_str = f"₦{appointment.price:,.0f}" if hasattr(appointment, 'price') else "Due at counter"

    message = f"""Hello,

Your booking has been successfully confirmed on QueueLess!

Details:
• Service: {service_str}
• Specialist: {worker_str}
• Scheduled Slot: {date_str} at {time_str}
• Total Fee: {price_str} (Pay at venue upon arrival via Cash/POS/Transfer)

Important:
Please arrive 10 minutes prior to your time slot. Free cancellation and rescheduling are allowed up to 2 hours before your session.

Thank you for choosing QueueLess!
"""
    try:
      send_mail(
          subject=subject,
          message=message,
          from_email=settings.DEFAULT_FROM_EMAIL,
          recipient_list=[customer_email],
          fail_silently=True,  # Keeps server fast and safe if email drops
      )
      logger.info(f"Confirmation email sent to {customer_email}")
    except Exception as e:
      logger.error(f"Failed to send email to {customer_email}: {e}")


def send_cancellation_email(appointment, customer_email):
    """Sends cancellation notice."""
    subject = f"Appointment Cancelled: {appointment.service_name}"
    message = f"""Hello,

Your reservation for {appointment.service_name} on {appointment.date} has been cancelled.

No cancellation fees apply. You can re-book another session anytime on QueueLess:
{settings.FRONTEND_URL}/customer/explore

Best regards,
The QueueLess Team
"""
    try:
      send_mail(
          subject=subject,
          message=message,
          from_email=settings.DEFAULT_FROM_EMAIL,
          recipient_list=[customer_email],
          fail_silently=True,
      )
    except Exception as e:
      logger.error(f"Failed to send cancellation email: {e}")


def send_queue_alert_email(ticket_number, customer_email, venue_name):
    """Sends email alert when user is 1 person away or called."""
    subject = f"You're Next in Line! (Ticket #{ticket_number})"
    message = f"""Hello,

Your ticket #{ticket_number} at {venue_name} is now next in line!

Please make your way to the waiting counter so your specialist can seat you immediately.

Live tracker:
{settings.FRONTEND_URL}/customer/queue

See you shortly!
QueueLess Line Automation
"""
    try:
      send_mail(
          subject=subject,
          message=message,
          from_email=settings.DEFAULT_FROM_EMAIL,
          recipient_list=[customer_email],
          fail_silently=True,
      )
    except Exception as e:
      logger.error(f"Failed to send queue alert email: {e}")