"""Everything derived from an event's finalized time: human-readable display,
Google Calendar link, and .ics export.

All times are wall-clock with NO timezone by design — .ics uses floating
times (no Z, no TZID) and Google Calendar links omit the Z suffix, so both
render in the viewer's local time, matching how the app treats times."""

from datetime import datetime, date, time, timedelta, timezone
from urllib.parse import urlencode
from flask import url_for

DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']


def _slot_time(slot, slot_minutes):
    mins = slot * slot_minutes
    return time(mins // 60, mins % 60)


def _fmt_time(t):
    suffix = 'am' if t.hour < 12 else 'pm'
    hour = t.hour % 12 or 12
    return f"{hour}:{t.minute:02d} {suffix}"


def final_times(event):
    """(start_dt, end_dt, all_day) for the finalized slot — naive wall-clock."""
    key = event.final_slot_key
    if event.event_type == 'days':
        d = date.fromisoformat(key)
        start = datetime.combine(d, time.min)
        return start, start + timedelta(days=1), True

    # times grids: "dayIndex-absoluteSlot" at the event's slot_minutes
    day_idx, slot = (int(p) for p in key.split('-'))
    if event.event_type == 'day_times' and event.date_from:
        # Phase 4 zoom children are bound to one concrete date
        d = event.date_from
    else:
        # 'week' events recur — anchor on the next occurrence of the weekday
        today = date.today()
        d = today + timedelta(days=(day_idx - today.weekday()) % 7)
    start = datetime.combine(d, _slot_time(slot, event.slot_minutes))
    duration = event.final_duration_minutes or event.slot_minutes
    return start, start + timedelta(minutes=duration), False


def effective_final_event(event):
    """A finalized zoom child is the most precise answer for its parent —
    banners, cards, and calendar links should show the child's date+time."""
    for child in (event.children or []):
        if child.finalized_at and child.final_slot_key:
            return child
    return event


def final_display(event):
    """Human text for the locked-in time, or None if not finalized."""
    event = effective_final_event(event)
    if not event.finalized_at or not event.final_slot_key:
        return None
    start, end, all_day = final_times(event)
    if all_day:
        return f"{start:%a, %b} {start.day}"
    label = f"{_fmt_time(start.time())} – {_fmt_time(end.time())}"
    if event.event_type == 'week':
        day_idx = int(event.final_slot_key.split('-')[0])
        return f"{DAY_NAMES[day_idx]} {label} (weekly)"
    return f"{start:%a, %b} {start.day}, {label}"


def gcal_url(event):
    start, end, all_day = final_times(event)
    if all_day:
        dates = f"{start:%Y%m%d}/{end:%Y%m%d}"
    else:
        dates = f"{start:%Y%m%dT%H%M%S}/{end:%Y%m%dT%H%M%S}"  # floating = viewer-local
    params = {"action": "TEMPLATE", "text": event.name, "dates": dates}
    if event.location:
        params["location"] = event.location
    if event.details:
        params["details"] = event.details
    if event.event_type == 'week':
        params["recur"] = "RRULE:FREQ=WEEKLY"
    return "https://calendar.google.com/calendar/render?" + urlencode(params)


def _ics_escape(text):
    return (str(text).replace('\\', '\\\\').replace(';', '\\;')
            .replace(',', '\\,').replace('\n', '\\n'))


def ics_content(event):
    start, end, all_day = final_times(event)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Synced//syncedapp.au//EN",
        "BEGIN:VEVENT",
        f"UID:{event.code}@syncedapp.au",
        f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
        f"SUMMARY:{_ics_escape(event.name)}",
    ]
    if all_day:
        lines.append(f"DTSTART;VALUE=DATE:{start:%Y%m%d}")
        lines.append(f"DTEND;VALUE=DATE:{end:%Y%m%d}")
    else:
        lines.append(f"DTSTART:{start:%Y%m%dT%H%M%S}")  # floating wall-clock
        lines.append(f"DTEND:{end:%Y%m%dT%H%M%S}")
        if event.event_type == 'week':
            lines.append("RRULE:FREQ=WEEKLY")
    if event.location:
        lines.append(f"LOCATION:{_ics_escape(event.location)}")
    if event.details:
        lines.append(f"DESCRIPTION:{_ics_escape(event.details)}")
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


def final_payload(event):
    """dict for the availability API + heatmap template — None if not finalized.
    The heatmap poll carries this so open pages live-update the banner."""
    event = effective_final_event(event)
    if not event.finalized_at or not event.final_slot_key:
        return None
    return {
        "display":  final_display(event),
        "gcal_url": gcal_url(event),
        "ics_url":  url_for("main.event_final_ics", event_id=event.id),
    }
