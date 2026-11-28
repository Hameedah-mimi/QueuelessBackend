"""Pure-Python tests for the availability engine and the appointment state machine.

These do not need Django: run with `python -m unittest apps.appointments.tests.test_engine`
(they also run under `python manage.py test`).
"""
import unittest
from datetime import date, datetime, time, timedelta, timezone

from apps.appointments import engine as e
from apps.appointments import state as st

LAGOS = timezone(timedelta(hours=1))
DAY = date(2026, 3, 2)  # a Monday


def at(h, m=0):
    return datetime(2026, 3, 2, h, m, tzinfo=LAGOS)


def iv(h1, m1, h2, m2):
    return e.Interval(at(h1, m1), at(h2, m2))


class IntervalMathTests(unittest.TestCase):
    def test_invalid_interval_rejected(self):
        with self.assertRaises(ValueError):
            e.Interval(at(10), at(10))

    def test_merge_overlapping_and_touching(self):
        merged = e.merge([iv(9, 0, 10, 0), iv(10, 0, 11, 0), iv(10, 30, 12, 0), iv(14, 0, 15, 0)])
        self.assertEqual(merged, [iv(9, 0, 12, 0), iv(14, 0, 15, 0)])

    def test_intersect(self):
        out = e.intersect([iv(8, 0, 12, 0), iv(13, 0, 18, 0)], [iv(9, 0, 14, 0)])
        self.assertEqual(out, [iv(9, 0, 12, 0), iv(13, 0, 14, 0)])

    def test_intersect_no_overlap(self):
        self.assertEqual(e.intersect([iv(8, 0, 9, 0)], [iv(9, 0, 10, 0)]), [])

    def test_subtract_middle_and_edges(self):
        out = e.subtract([iv(9, 0, 17, 0)], [iv(8, 0, 10, 0), iv(12, 0, 13, 0), iv(16, 30, 18, 0)])
        self.assertEqual(out, [iv(10, 0, 12, 0), iv(13, 0, 16, 30)])

    def test_subtract_everything(self):
        self.assertEqual(e.subtract([iv(9, 0, 10, 0)], [iv(8, 0, 11, 0)]), [])

    def test_subtract_nothing(self):
        self.assertEqual(e.subtract([iv(9, 0, 10, 0)], []), [iv(9, 0, 10, 0)])


class WorkingIntervalTests(unittest.TestCase):
    def test_shift_is_clipped_to_opening_hours(self):
        out = e.working_intervals(DAY, LAGOS, [(time(9), time(17))], [(time(8), time(18))])
        self.assertEqual(out, [iv(9, 0, 17, 0)])

    def test_break_is_removed(self):
        out = e.working_intervals(DAY, LAGOS, [(time(8), time(20))], [(time(9), time(17))], [(time(12), time(13))])
        self.assertEqual(out, [iv(9, 0, 12, 0), iv(13, 0, 17, 0)])

    def test_no_opening_hours_means_no_availability(self):
        self.assertEqual(e.working_intervals(DAY, LAGOS, [], [(time(9), time(17))]), [])


class SlotTests(unittest.TestCase):
    now = datetime(2026, 3, 1, 8, 0, tzinfo=LAGOS)  # day before

    def slots(self, **kw):
        base = dict(day=DAY, tz=LAGOS, opening_windows=[(time(9), time(12))], worker_windows=[(time(9), time(12))],
                    duration=timedelta(minutes=60), step=timedelta(minutes=30), now=self.now)
        base.update(kw)
        return e.generate_slots(**base)

    def test_basic_slots_include_last_fitting_start(self):
        self.assertEqual(self.slots(), [at(9), at(9, 30), at(10), at(10, 30), at(11)])

    def test_service_longer_than_window_gives_nothing(self):
        self.assertEqual(self.slots(duration=timedelta(hours=4)), [])

    def test_existing_appointment_blocks_overlapping_slots(self):
        out = self.slots(busy=[iv(10, 0, 11, 0)])
        self.assertEqual(out, [at(9), at(11)])

    def test_back_to_back_booking_allowed(self):
        out = self.slots(busy=[iv(9, 0, 10, 0)])
        self.assertIn(at(10), out)
        self.assertNotIn(at(9, 30), out)

    def test_slots_align_to_step_from_midnight(self):
        out = self.slots(busy=[iv(9, 0, 9, 10)], step=timedelta(minutes=15), duration=timedelta(minutes=30))
        self.assertEqual(out[0], at(9, 15))

    def test_minimum_notice_removes_near_slots(self):
        now = at(9, 40)
        out = self.slots(now=now, min_notice=timedelta(minutes=60))
        self.assertEqual(out, [at(11)])  # earliest allowed 10:40 -> only 11:00 fits

    def test_maximum_advance_window(self):
        far = datetime(2026, 1, 1, 8, 0, tzinfo=LAGOS)
        self.assertEqual(self.slots(now=far, max_advance=timedelta(days=30)), [])

    def test_break_splits_day(self):
        out = self.slots(opening_windows=[(time(9), time(15))], worker_windows=[(time(9), time(15))],
                         break_windows=[(time(12), time(13))], duration=timedelta(minutes=120), step=timedelta(minutes=60))
        self.assertEqual(out, [at(9), at(10), at(13)])

    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            e.slot_starts([iv(9, 0, 10, 0)], timedelta(0), timedelta(minutes=15), at(0))


class StateMachineTests(unittest.TestCase):
    def test_terminal_states_have_no_exits(self):
        for s in st.TERMINAL_STATUSES:
            self.assertEqual(st.TRANSITIONS[s], set())

    def test_happy_path(self):
        path = [st.PENDING, st.CONFIRMED, st.CHECKED_IN, st.IN_SERVICE, st.COMPLETED]
        for a, b in zip(path, path[1:]):
            self.assertTrue(st.can_transition(a, b), (a, b))

    def test_cannot_complete_before_service_starts(self):
        self.assertFalse(st.can_transition(st.CONFIRMED, st.COMPLETED))

    def test_cancelled_cannot_be_reopened(self):
        self.assertFalse(st.can_transition(st.CANCELLED, st.CONFIRMED))

    def test_every_transition_target_is_a_known_status(self):
        known = {s for s, _ in st.STATUS_CHOICES}
        for src, targets in st.TRANSITIONS.items():
            self.assertIn(src, known)
            self.assertTrue(targets <= known)

    def test_customer_can_cancel_but_not_confirm(self):
        acts = st.allowed_actions(st.PENDING, "customer")
        self.assertIn("cancel", acts)
        self.assertNotIn("confirm", acts)

    def test_worker_can_check_in_but_not_cancel(self):
        acts = st.allowed_actions(st.CONFIRMED, "worker")
        self.assertIn("check_in", acts)
        self.assertNotIn("cancel", acts)

    def test_nobody_can_act_on_completed(self):
        for role in ("customer", "worker", "org_manager"):
            self.assertEqual(st.allowed_actions(st.COMPLETED, role), [])


if __name__ == "__main__":
    unittest.main()
