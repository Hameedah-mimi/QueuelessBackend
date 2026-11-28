"""Pure scheduling logic (no Django imports) so it can be unit-tested on its own.

All datetimes passed in must be timezone-aware. An "interval" is a (start, end) tuple.
"""
from datetime import timedelta


def merge_intervals(intervals):
    """Sort intervals and merge any that overlap or touch."""
    ordered = sorted((s, e) for s, e in intervals if e > s)
    merged = []
    for start, end in ordered:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def intersect_intervals(a, b):
    """Return the time that is inside BOTH lists of intervals."""
    a, b = merge_intervals(a), merge_intervals(b)
    i = j = 0
    result = []
    while i < len(a) and j < len(b):
        start = max(a[i][0], b[j][0])
        end = min(a[i][1], b[j][1])
        if end > start:
            result.append((start, end))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return result


def subtract_intervals(a, b):
    """Return the time in `a` that is NOT covered by `b`."""
    result = []
    blockers = merge_intervals(b)
    for start, end in merge_intervals(a):
        cursor = start
        for b_start, b_end in blockers:
            if b_end <= cursor:
                continue
            if b_start >= end:
                break
            if b_start > cursor:
                result.append((cursor, b_start))
            cursor = max(cursor, b_end)
            if cursor >= end:
                break
        if cursor < end:
            result.append((cursor, end))
    return result


def ceil_to_step(moment, step_minutes):
    """Round a datetime UP to the next multiple of `step_minutes` on the clock (09:00, 09:15, ...)."""
    base = moment.replace(second=0, microsecond=0)
    minutes = base.hour * 60 + base.minute
    remainder = minutes % step_minutes
    if remainder == 0 and base == moment:
        return moment
    add = step_minutes - remainder if remainder else step_minutes
    return base + timedelta(minutes=add)


def generate_slots(windows, busy, duration, step, earliest=None, latest_start=None):
    """Return a list of (start, end) slots that fit inside the free time.

    windows      - times the service may happen (opening hours AND worker schedule already intersected)
    busy         - times that are taken (existing appointments, blocked periods)
    duration     - timedelta length of the service
    step         - timedelta spacing between slot start times
    earliest     - slots must start at or after this moment (minimum notice)
    latest_start - slots must start at or before this moment (maximum advance window)
    """
    step_minutes = max(1, int(step.total_seconds() // 60))
    free = subtract_intervals(windows, busy)
    slots = []
    for free_start, free_end in free:
        start = ceil_to_step(free_start, step_minutes)
        while start + duration <= free_end:
            if (earliest is None or start >= earliest) and (latest_start is None or start <= latest_start):
                slots.append((start, start + duration))
            start += step
    return slots


def overlaps(a_start, a_end, b_start, b_end):
    """True if two time ranges overlap (touching end-to-start does NOT count)."""
    return a_start < b_end and b_start < a_end
