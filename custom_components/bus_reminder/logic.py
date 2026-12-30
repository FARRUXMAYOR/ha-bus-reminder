"""Reminder rules: which vehicle, when, how many minutes. No network and no clock, so it is easy to test."""

SILENT, NO_LINE = 180, 600  # warn after this many seconds without data / without the line in the data
RETRY = (60, 120, 300)  # pauses after the source refused us, seconds
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
TOO_LATE = 20  # do not announce when fewer seconds are left


def in_window(local, days, start, end):
    """local: aware local datetime; start, end: "HH:MM:SS"."""
    return WEEK[local.weekday()] in days and start <= local.strftime("%H:%M:%S") < end


def mark(fresh, announced, now):
    """[(time, vehicle or "")] -> [[time, vehicle, already announced]]. announced: [[time, vehicle, when]].

    A vehicle without a number is recognised by its arrival time; one record matches one vehicle only.
    """
    announced[:] = [a for a in announced if now - a[2] < 2400]
    out = [[v, m, False] for v, m in sorted(fresh)]
    for a in sorted(announced, key=lambda a: not a[1]):
        same = [x for x in out if a[1] and x[1] == a[1]]
        if not same and a[0] > now - 60:
            same = [x for x in out if not x[2] and not (a[1] and x[1]) and abs(x[0] - a[0]) <= 150]
        if same:
            x = min(same, key=lambda x: abs(x[0] - a[0]))
            x[2], a[0], a[1] = True, x[0], a[1] or x[1]
    return out


def pick(items, now, before):
    """(item, minutes) to announce right now, or None."""
    for x in items:
        if TOO_LATE <= x[0] - now <= before * 60 + 3 and not x[2]:
            return x, min(before, max(1, round((x[0] - now) / 60)))
    return None


def problem(now, updated, seen):
    """"silent", "no_line" or ""."""
    if now - updated > SILENT:
        return "silent"
    return "no_line" if now - seen > NO_LINE else ""
