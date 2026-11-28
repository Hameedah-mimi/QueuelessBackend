"""Availability engine: pure Python, no Django imports.

Given opening hours, a worker's weekly schedule, breaks and already-busy periods, it produces the start
times a customer may book. Keeping it free of the database makes it easy to test exhaustively.

All datetimes are timezone-aware. Local "wall clock" times (opening hours, schedules) are turned into
aware datetimes using the organization's timezone.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Iterable, Sequence


@dataclass(frozen=True, order=True)
class Interval:
    start: datetime
    end: datetime

    def __post_init__(self):
        if self.end <= self.start:
            raise ValueError("Interval end must be after its start.")

    @property
    def length(self) -> timedelta:
        return self.end - self.start


def merge(intervals: Iterable[Interval]) -> list[Interval]:
    """Sort intervals and merge any that overlap or touch."""
    ordered = sorted(intervals)
    merged: list[Interval] = []
    for iv in ordered:
        if merged and iv.start <= merged[-1].end:
            if iv.end > merged[-1].end:
                merged[-1] = Interval(merged[-1].start, iv.end)
        else:
            merged.append(iv)
    return merged


def intersect(a: Iterable[Interval], b: Iterable[Interval]) -> list[Interval]:
    """Intervals that are inside both `a` and `b`."""
    a, b = merge(a), merge(b)
    out: list[Interval] = []
    i = j = 0
    while i < len(a) and j < len(b):
        start = max(a[i].start, b[j].start)
        end = min(a[i].end, b[j].end)
        if start < end:
            out.append(Interval(start, end))
        if a[i].end < b[j].end:
            i += 1
        else:
            j += 1
    return out


def subtract(base: Iterable[Interval], remove: Iterable[Interval]) -> list[Interval]:
    """Parts of `base` that are not covered by anything in `remove`."""
    remove = merge(remove)
    out: list[Interval] = []
    for iv in merge(base):
        cursor = iv.start
        for r in remove:
            if r.end <= cursor:
                continue
            if r.start >= iv.end:
                break
            if r.start > cursor:
                out.append(Interval(cursor, r.start))
            cursor = max(cursor, r.end)
            if cursor >= iv.end:
                break
        if cursor < iv.end:
            out.append(Interval(cursor, iv.end))
    return out


def local_window(day: date, start: time, end: time, tz: tzinfo) -> Interval:
    """Turn a local wall-clock window on `day` into an aware Interval."""
    return Interval(datetime.combine(day, start, tzinfo=tz), datetime.combine(day, end, tzinfo=tz))


def day_bounds(day: date, tz: tzinfo) -> tuple[datetime, datetime]:
    return (
        datetime.combine(day, time.min, tzinfo=tz),
        datetime.combine(day + timedelta(days=1), time.min, tzinfo=tz),
    )


def working_intervals(
    day: date,
    tz: tzinfo,
    opening_windows: Sequence[tuple[time, time]],
    worker_windows: Sequence[tuple[time, time]],
    break_windows: Sequence[tuple[time, time]] = (),
) -> list[Interval]:
    """When a worker can actually be booked: inside opening hours AND the worker's own shift, minus breaks."""
    opening = [local_window(day, s, e, tz) for s, e in opening_windows]
    shifts = [local_window(day, s, e, tz) for s, e in worker_windows]
    breaks = [local_window(day, s, e, tz) for s, e in break_windows]
    return subtract(intersect(opening, shifts), breaks)


def slot_starts(free: Iterable[Interval], duration: timedelta, step: timedelta, day_start: datetime) -> list[datetime]:
    """Start times, aligned to `step` from midnight, where a booking of `duration` fits inside free time."""
    if duration <= timedelta(0) or step <= timedelta(0):
        raise ValueError("duration and step must be positive.")
    starts: list[datetime] = []
    for iv in merge(free):
        offset = iv.start - day_start
        k = -((-offset) // step)  # ceil(offset / step)
        s = day_start + k * step
        while s + duration <= iv.end:
            starts.append(s)
            s += step
    return starts


def apply_booking_rules(starts: Iterable[datetime], now: datetime, min_notice: timedelta, max_advance: timedelta) -> list[datetime]:
    """Drop slots that are too soon (minimum notice) or too far ahead (maximum advance window)."""
    earliest, latest = now + min_notice, now + max_advance
    return [s for s in starts if earliest <= s <= latest]


def generate_slots(
    *,
    day: date,
    tz: tzinfo,
    opening_windows: Sequence[tuple[time, time]],
    worker_windows: Sequence[tuple[time, time]],
    break_windows: Sequence[tuple[time, time]] = (),
    busy: Iterable[Interval] = (),
    duration: timedelta,
    step: timedelta,
    now: datetime,
    min_notice: timedelta = timedelta(0),
    max_advance: timedelta = timedelta(days=365),
) -> list[datetime]:
    """All bookable start times for one worker on one local day."""
    day_start, _ = day_bounds(day, tz)
    base = working_intervals(day, tz, opening_windows, worker_windows, break_windows)
    free = subtract(base, busy)
    return apply_booking_rules(slot_starts(free, duration, step, day_start), now, min_notice, max_advance)
