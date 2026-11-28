"""Runs with plain `python -m unittest` - no Django needed."""
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'apps', 'bookings'))
import scheduling as s  # noqa: E402

TZ = timezone(timedelta(hours=1))  # Africa/Lagos is UTC+1, no DST


def at(h, m=0, day=16):
    return datetime(2025, 4, day, h, m, tzinfo=TZ)


class IntervalTests(unittest.TestCase):
    def test_merge_overlapping_and_touching(self):
        out = s.merge_intervals([(at(9), at(10)), (at(10), at(11)), (at(13), at(14)), (at(9, 30), at(9, 45))])
        self.assertEqual(out, [(at(9), at(11)), (at(13), at(14))])

    def test_intersect(self):
        a = [(at(8), at(18))]
        b = [(at(9), at(12)), (at(13), at(20))]
        self.assertEqual(s.intersect_intervals(a, b), [(at(9), at(12)), (at(13), at(18))])

    def test_intersect_no_overlap(self):
        self.assertEqual(s.intersect_intervals([(at(8), at(9))], [(at(10), at(11))]), [])

    def test_subtract(self):
        free = s.subtract_intervals([(at(9), at(17))], [(at(11), at(12)), (at(15), at(16))])
        self.assertEqual(free, [(at(9), at(11)), (at(12), at(15)), (at(16), at(17))])

    def test_subtract_blocker_covers_everything(self):
        self.assertEqual(s.subtract_intervals([(at(9), at(10))], [(at(8), at(11))]), [])

    def test_ceil_to_step(self):
        self.assertEqual(s.ceil_to_step(at(9, 1), 15), at(9, 15))
        self.assertEqual(s.ceil_to_step(at(9, 15), 15), at(9, 15))
        self.assertEqual(s.ceil_to_step(at(9, 59), 30), at(10, 0))


class SlotTests(unittest.TestCase):
    def test_basic_slots(self):
        slots = s.generate_slots([(at(9), at(12))], [], timedelta(minutes=60), timedelta(minutes=60))
        self.assertEqual([x[0] for x in slots], [at(9), at(10), at(11)])

    def test_service_must_fit_before_closing(self):
        slots = s.generate_slots([(at(9), at(11))], [], timedelta(minutes=90), timedelta(minutes=30))
        self.assertEqual([x[0] for x in slots], [at(9), at(9, 30)])
        self.assertTrue(all(x[1] <= at(11) for x in slots))

    def test_existing_appointment_blocks_overlapping_slots(self):
        busy = [(at(10), at(11, 30))]
        slots = s.generate_slots([(at(9), at(13))], busy, timedelta(minutes=60), timedelta(minutes=30))
        starts = [x[0] for x in slots]
        self.assertIn(at(9), starts)             # 09:00-10:00 ends exactly when the booking starts
        self.assertNotIn(at(9, 30), starts)      # would overlap 10:00
        self.assertNotIn(at(10), starts)
        self.assertNotIn(at(11), starts)         # overlaps 10:00-11:30
        self.assertIn(at(11, 30), starts)        # starts exactly when the booking ends

    def test_minimum_notice(self):
        slots = s.generate_slots([(at(9), at(12))], [], timedelta(minutes=60), timedelta(minutes=30), earliest=at(10, 10))
        self.assertEqual([x[0] for x in slots][0], at(10, 30))

    def test_maximum_advance(self):
        slots = s.generate_slots([(at(9), at(12))], [], timedelta(minutes=60), timedelta(minutes=60), latest_start=at(10))
        self.assertEqual([x[0] for x in slots], [at(9), at(10)])

    def test_break_leaves_no_slot_inside_it(self):
        windows = [(at(9), at(12)), (at(13), at(17))]    # lunch 12:00-13:00 is simply not a window
        starts = [x[0] for x in s.generate_slots(windows, [], timedelta(minutes=60), timedelta(minutes=60))]
        self.assertNotIn(at(12), starts)
        self.assertIn(at(13), starts)

    def test_overlaps_helper(self):
        self.assertTrue(s.overlaps(at(9), at(10), at(9, 30), at(10, 30)))
        self.assertFalse(s.overlaps(at(9), at(10), at(10), at(11)))


if __name__ == '__main__':
    unittest.main()
