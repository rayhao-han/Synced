from app import db
from app.models import User, Event, EventMember, Notification
from datetime import datetime, timezone
import secrets
import string


def notify(user_ids, message, url=None, event_id=None):
    """Queues in-app notifications for the given users (caller commits)"""
    for uid in set(user_ids):
        db.session.add(Notification(user_id=uid, message=message[:255],
                                    url=url, event_id=event_id))


def finalize_event(event, slot_key, duration_minutes=None):
    """Locks in the final time and queues notifications for the other members
    (caller commits). Centralized so future features (chip rewards) hook here."""
    from app.calendar_export import final_display
    event.final_slot_key = slot_key
    event.final_duration_minutes = duration_minutes
    event.finalized_at = datetime.now(timezone.utc)
    member_ids = [m.user_id for m in event.members if m.user_id != event.organizer_id]
    notify(member_ids, f"📌 {event.name} is locked in: {final_display(event)}",
           url=f"/event/{event.id}/heatmap", event_id=event.id)

def add_user(username, email, first_name, last_name, password):
    """Adds a user with the following info into the database"""
    user = User(
        username = username,
        email = email.strip().lower(),
        first_name = first_name,
        last_name = last_name,
        password_hash = ""
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    return user.id

def add_guest(display_name):
    """Creates a lightweight guest account — display name only, no credentials"""
    while True:
        username = f"guest-{secrets.token_hex(3)}"
        if not User.query.filter_by(username=username).first():
            break
    guest = User(
        username   = username,
        email      = None,
        first_name = display_name,
        last_name  = "",
        is_guest   = True,
    )
    db.session.add(guest)
    db.session.commit()

    return guest


def generate_event_code():
    """Generates a 6-character code unique to the database"""
    code = ''
    # keep retrying until we land on a code that doesn't already exist
    while True:
        code = ''.join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
        if not Event.query.filter_by(code=code).first():
            break
    return code

def add_event(
        organizer_id,
        name,
        location,
        details,
        event_type,
        date_range,
        days_of_week,
        time_range,
        slot_minutes=30
):
    """Adds an event with the following info into the database"""
    event = Event(
        organizer_id = organizer_id,
        code = generate_event_code(),
        name = name,
        location = location,
        details = details,
        event_type = event_type,
        slot_minutes = slot_minutes
    )

    if event_type == "days":
        event.date_from, event.date_to = date_range
    else:
        event.days_of_week = days_of_week
        event.time_from, event.time_to = time_range

    db.session.add(event)
    db.session.flush() # need event.id before we can create the membership row

    # organiser counts as a member of their own event
    db.session.add(EventMember(event_id=event.id, user_id=organizer_id))
    db.session.commit()

    return event.id