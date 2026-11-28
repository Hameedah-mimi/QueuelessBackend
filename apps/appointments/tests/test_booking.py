from datetime import timedelta

from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework.test import APITestCase

from apps.appointments.models import Appointment
from apps.core.testing import future_day, make_bookable_org, make_user, slot_at
from apps.organizations.models import AvailabilityBlock, Worker, WorkerSchedule, WorkerService


class BookingFlowTests(APITestCase):
    def setUp(self):
        self.d = make_bookable_org()
        self.customer = make_user("customer@example.com", "customer", phone="+2348011111111")
        self.day = future_day(weekday=0)  # a Monday, at least 3 days away

    # ---------------------------------------------------------------- helpers
    def availability(self, **params):
        query = {"date": self.day.isoformat(), **params}
        r = self.client.get(f"/api/v1/services/{self.d.service.pk}/availability/", query)
        self.assertEqual(r.status_code, 200, r.content)
        return [parse_datetime(s["start"]) for s in r.json()["slots"]]

    def book(self, user=None, hour=10, minute=0, **extra):
        self.client.force_authenticate(user or self.customer)
        payload = {"service": self.d.service.pk, "start_at": slot_at(self.day, hour, minute).isoformat(), **extra}
        return self.client.post("/api/v1/appointments/", payload, format="json")

    # ---------------------------------------------------------------- availability
    def test_availability_respects_shift_break_and_duration(self):
        starts = self.availability()
        self.assertIn(slot_at(self.day, 9), starts)
        self.assertIn(slot_at(self.day, 16, 30), starts)       # 16:30 + 90 min = 18:00 exactly
        self.assertNotIn(slot_at(self.day, 16, 45), starts)    # would end after the shift
        self.assertNotIn(slot_at(self.day, 12, 0), starts)     # overlaps the 12:30 break
        self.assertIn(slot_at(self.day, 13, 30), starts)       # starts right after the break

    def test_closed_day_has_no_slots(self):
        self.d.org.operating_hours.filter(weekday=0).delete()
        self.assertEqual(self.availability(), [])

    def test_leave_blocks_slots(self):
        AvailabilityBlock.objects.create(worker=self.d.worker, start_at=slot_at(self.day, 9), end_at=slot_at(self.day, 11), reason="Leave")
        starts = self.availability()
        self.assertNotIn(slot_at(self.day, 9), starts)
        self.assertNotIn(slot_at(self.day, 10), starts)
        self.assertIn(slot_at(self.day, 11), starts)

    def test_availability_for_unpublished_organization_is_404(self):
        self.d.org.is_published = False
        self.d.org.save()
        r = self.client.get(f"/api/v1/services/{self.d.service.pk}/availability/", {"date": self.day.isoformat()})
        self.assertEqual(r.status_code, 404)

    # ---------------------------------------------------------------- booking
    def test_booking_succeeds_and_is_confirmed_by_default(self):
        r = self.book()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data["status"], "confirmed")
        self.assertEqual(r.data["worker"]["name"], "Sarah Johnson")
        self.assertEqual(str(r.data["price"]), "20000.00")
        appt = Appointment.objects.get()
        self.assertEqual(appt.end_at - appt.start_at, timedelta(minutes=90))
        self.assertEqual(appt.history.count(), 1)

    def test_booked_slot_disappears_and_neighbours_are_blocked(self):
        self.book(hour=10)  # occupies 10:00-11:30
        starts = self.availability()
        for hour, minute in [(9, 0), (9, 30), (10, 0), (11, 0), (11, 30)]:
            # morning gaps (09:00-10:00 and 11:30-12:30) are shorter than the 90-minute service
            self.assertNotIn(slot_at(self.day, hour, minute), starts, (hour, minute))
        self.assertIn(slot_at(self.day, 13, 30), starts)  # afternoon is untouched

    def test_back_to_back_booking_is_allowed(self):
        self.book(hour=13, minute=30)  # occupies 13:30-15:00
        starts = self.availability()
        self.assertNotIn(slot_at(self.day, 14, 30), starts)
        self.assertIn(slot_at(self.day, 15, 0), starts)  # starts exactly when the first one ends

    def test_double_booking_is_rejected(self):
        self.assertEqual(self.book().status_code, 201)
        second = make_user("second@example.com", "customer")
        r = self.book(user=second)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["error"]["code"], "slot_unavailable")
        self.assertEqual(Appointment.objects.count(), 1)

    def test_overlapping_start_is_rejected(self):
        self.book(hour=10)
        r = self.book(user=make_user("second@example.com", "customer"), hour=11)
        self.assertEqual(r.status_code, 409)

    def test_cannot_book_outside_working_hours_or_off_grid(self):
        self.assertEqual(self.book(hour=7).status_code, 409)
        self.assertEqual(self.book(hour=19).status_code, 409)
        self.assertEqual(self.book(hour=10, minute=7).status_code, 409)

    def test_cannot_book_in_the_past_or_inside_minimum_notice(self):
        self.client.force_authenticate(self.customer)
        soon = (timezone.now() + timedelta(minutes=10)).replace(second=0, microsecond=0)
        r = self.client.post("/api/v1/appointments/", {"service": self.d.service.pk, "start_at": soon.isoformat()}, format="json")
        self.assertEqual(r.status_code, 409)

    def test_universal_account_can_book_regardless_of_legacy_role(self):
        self.customer.role = "org_manager"  # legacy field must not block customer actions
        self.customer.save(update_fields=["role"])
        response = self.book(user=self.customer)
        self.assertEqual(response.status_code, 201)

    def test_anonymous_cannot_book(self):
        self.client.force_authenticate(None)
        r = self.client.post("/api/v1/appointments/", {"service": self.d.service.pk, "start_at": slot_at(self.day, 10).isoformat()}, format="json")
        self.assertEqual(r.status_code, 401)

    def test_worker_must_be_eligible_for_service(self):
        other = Worker.objects.create(organization=self.d.org, name="Nail Tech")  # not assigned to Braiding
        r = self.book(worker=other.pk)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["error"]["code"], "worker_not_eligible")

    def test_any_worker_booking_picks_a_free_worker(self):
        second = Worker.objects.create(organization=self.d.org, name="Grace Williams")
        WorkerService.objects.create(worker=second, service=self.d.service)
        for wd in range(7):
            WorkerSchedule.objects.create(worker=second, weekday=wd, start_time=self.d.worker.schedules.first().start_time,
                                          end_time=self.d.worker.schedules.first().end_time)
        self.assertEqual(self.book().data["worker"]["name"], "Sarah Johnson")
        r = self.book(user=make_user("second@example.com", "customer"))
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["worker"]["name"], "Grace Williams")
        third = self.book(user=make_user("third@example.com", "customer"))
        self.assertEqual(third.status_code, 409)

    def test_organization_requiring_approval_starts_pending(self):
        self.d.org.auto_confirm = False
        self.d.org.save()
        self.assertEqual(self.book().data["status"], "pending")

    def test_booking_notifies_customer_and_staff(self):
        self.book()
        self.assertEqual(self.customer.notifications.count(), 1)
        self.assertEqual(self.d.owner.notifications.count(), 1)
        self.assertEqual(self.d.worker_user.notifications.count(), 1)

    # ---------------------------------------------------------------- visibility & privacy
    def test_customers_only_see_their_own_appointments(self):
        appt_id = self.book().data["id"]
        stranger = make_user("stranger@example.com", "customer")
        self.client.force_authenticate(stranger)
        self.assertEqual(self.client.get("/api/v1/appointments/").data["count"], 0)
        self.assertEqual(self.client.get(f"/api/v1/appointments/{appt_id}/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/cancel/").status_code, 404)

    def test_manager_sees_organization_appointments_with_customer_contact(self):
        self.book()
        self.client.force_authenticate(self.d.owner)
        r = self.client.get("/api/v1/appointments/")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(r.data["results"][0]["customer"]["phone"], "+2348011111111")

    def test_worker_sees_own_appointments_without_customer_contact_details(self):
        self.book()
        self.client.force_authenticate(self.d.worker_user)
        r = self.client.get("/api/v1/appointments/")
        self.assertEqual(r.data["count"], 1)
        customer = r.data["results"][0]["customer"]
        self.assertNotIn("phone", customer)
        self.assertNotIn("email", customer)

    def test_manager_of_another_organization_sees_nothing(self):
        self.book()
        self.client.force_authenticate(make_user("rival@example.com", "org_manager"))
        self.assertEqual(self.client.get("/api/v1/appointments/").data["count"], 0)

    # ---------------------------------------------------------------- cancel / status
    def test_customer_can_cancel_and_slot_is_freed(self):
        appt_id = self.book().data["id"]
        self.client.force_authenticate(self.customer)
        r = self.client.post(f"/api/v1/appointments/{appt_id}/cancel/", {"reason": "Plans changed"}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["status"], "cancelled")
        self.assertIn(slot_at(self.day, 10), self.availability())
        self.assertEqual(self.client.get(f"/api/v1/appointments/{appt_id}/history/").data[-1]["to_status"], "cancelled")

    def test_customer_cannot_cancel_inside_the_deadline(self):
        appt_id = self.book().data["id"]
        Appointment.objects.filter(pk=appt_id).update(start_at=timezone.now() + timedelta(minutes=30), end_at=timezone.now() + timedelta(minutes=120))
        self.client.force_authenticate(self.customer)
        r = self.client.post(f"/api/v1/appointments/{appt_id}/cancel/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["error"]["code"], "cancellation_window_closed")

    def test_cancelled_appointment_cannot_be_cancelled_again(self):
        appt_id = self.book().data["id"]
        self.client.post(f"/api/v1/appointments/{appt_id}/cancel/")
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/cancel/").status_code, 409)

    def test_customer_cannot_confirm_or_complete(self):
        appt_id = self.book().data["id"]
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/confirm/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/complete/").status_code, 403)

    def test_worker_cannot_cancel_but_can_check_in_start_and_complete(self):
        appt_id = self.book().data["id"]
        self.client.force_authenticate(self.d.worker_user)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/cancel/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/check-in/").data["status"], "checked_in")
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/start/").data["status"], "in_service")
        done = self.client.post(f"/api/v1/appointments/{appt_id}/complete/")
        self.assertEqual(done.data["status"], "completed")
        self.assertIsNotNone(done.data["completed_at"])

    def test_cannot_skip_states(self):
        appt_id = self.book().data["id"]
        self.client.force_authenticate(self.d.owner)
        r = self.client.post(f"/api/v1/appointments/{appt_id}/complete/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["error"]["code"], "invalid_transition")

    def test_manager_confirms_and_rejects_pending_requests(self):
        self.d.org.auto_confirm = False
        self.d.org.save()
        first = self.book().data["id"]
        self.client.force_authenticate(self.d.owner)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{first}/confirm/").data["status"], "confirmed")
        second = self.book(user=make_user("second@example.com", "customer"), hour=14).data["id"]
        self.client.force_authenticate(self.d.owner)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{second}/reject/").data["status"], "rejected")
        self.assertIn(slot_at(self.day, 14), self.availability())

    def test_no_show_only_after_start_time(self):
        appt_id = self.book().data["id"]
        self.client.force_authenticate(self.d.owner)
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/no-show/").status_code, 409)
        Appointment.objects.filter(pk=appt_id).update(start_at=timezone.now() - timedelta(hours=2), end_at=timezone.now() - timedelta(minutes=30))
        self.assertEqual(self.client.post(f"/api/v1/appointments/{appt_id}/no-show/").data["status"], "no_show")

    def test_allowed_actions_are_reported_per_role(self):
        appt_id = self.book().data["id"]
        customer_view = self.client.get(f"/api/v1/appointments/{appt_id}/").data["allowed_actions"]
        self.assertIn("cancel", customer_view)
        self.assertNotIn("confirm", customer_view)

    # ---------------------------------------------------------------- reschedule
    def test_customer_can_reschedule_and_old_slot_is_released(self):
        appt_id = self.book(hour=10).data["id"]
        self.client.force_authenticate(self.customer)
        r = self.client.post(f"/api/v1/appointments/{appt_id}/reschedule/", {"start_at": slot_at(self.day, 14).isoformat()}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.data["status"], "rescheduled")
        starts = self.availability()
        self.assertIn(slot_at(self.day, 10), starts)
        self.assertNotIn(slot_at(self.day, 14), starts)

    def test_reschedule_can_overlap_its_own_old_time(self):
        appt_id = self.book(hour=10).data["id"]
        self.client.force_authenticate(self.customer)
        r = self.client.post(f"/api/v1/appointments/{appt_id}/reschedule/", {"start_at": slot_at(self.day, 10, 30).isoformat()}, format="json")
        self.assertEqual(r.status_code, 200, r.content)

    def test_reschedule_into_taken_slot_is_rejected(self):
        mine = self.book(hour=10).data["id"]
        self.book(user=make_user("second@example.com", "customer"), hour=14)
        self.client.force_authenticate(self.customer)
        r = self.client.post(f"/api/v1/appointments/{mine}/reschedule/", {"start_at": slot_at(self.day, 14).isoformat()}, format="json")
        self.assertEqual(r.status_code, 409)

    # ---------------------------------------------------------------- dashboard
    def test_manager_dashboard_counts_todays_work(self):
        today = timezone.localdate()
        self.client.force_authenticate(self.customer)
        Appointment.objects.create(customer=self.customer, organization=self.d.org, service=self.d.service, worker=self.d.worker,
                                   start_at=slot_at(today, 15), end_at=slot_at(today, 16, 30), status="confirmed", price=20000, duration_minutes=90)
        self.client.force_authenticate(self.d.owner)
        r = self.client.get("/api/v1/manage/dashboard/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["today"]["total"], 1)
        self.assertEqual(r.data["today"]["by_status"], {"confirmed": 1})
        self.assertEqual(len(r.data["todays_appointments"]), 1)

    def test_dashboard_is_manager_only(self):
        self.client.force_authenticate(self.customer)
        self.assertEqual(self.client.get("/api/v1/manage/dashboard/").status_code, 403)


class NotificationApiTests(APITestCase):
    def test_user_reads_only_own_notifications(self):
        from apps.notifications.services import notify

        a, b = make_user("a@example.com"), make_user("b@example.com")
        n = notify(a, "system", "Hello", "Body")
        notify(b, "system", "Private", "Body")
        self.client.force_authenticate(a)
        r = self.client.get("/api/v1/notifications/")
        self.assertEqual(r.data["count"], 1)
        self.assertEqual(self.client.get("/api/v1/notifications/unread-count/").data["unread"], 1)
        self.client.post(f"/api/v1/notifications/{n.pk}/read/")
        self.assertEqual(self.client.get("/api/v1/notifications/unread-count/").data["unread"], 0)
        self.client.force_authenticate(b)
        self.assertEqual(self.client.post(f"/api/v1/notifications/{n.pk}/read/").status_code, 404)
