from app import db
from app.blueprints import main
from app.models import User, Event, EventMember, Availability
from app.calendar_export import final_payload
from flask import request, abort, jsonify
from flask_login import login_required, current_user
from datetime import datetime, timezone


@main.route("/event/<int:event_id>/availability", methods=["GET"])
@login_required
def get_availability(event_id):
    if not EventMember.query.filter_by(event_id=event_id, user_id=current_user.id).first():
        abort(403)

    event = Event.query.get_or_404(event_id)
    rows  = Availability.query.filter_by(event_id=event_id).all()
    my_slots    = [r.slot_key for r in rows if r.user_id == current_user.id]
    group_data  = {}
    people_data = {}

    # pre-fetch all users in one query instead of hitting the DB per row
    user_ids    = {r.user_id for r in rows}
    users_by_id = {u.id: u for u in User.query.filter(User.id.in_(user_ids)).all()}

    for r in rows:
        group_data[r.slot_key] = group_data.get(r.slot_key, 0) + 1
        user    = users_by_id.get(r.user_id)
        display = "You" if r.user_id == current_user.id else (user.first_name if user else "?")
        bucket  = people_data.setdefault(r.slot_key, [])
        # always put "You" at the front so it's easy to spot
        if r.user_id == current_user.id:
            bucket.insert(0, "You")
        else:
            bucket.append(display)

    participant_count = len({r.user_id for r in rows})
    # `final` rides along so open heatmap pages live-update the locked-in banner
    return jsonify(my_slots=my_slots, group_data=group_data, people_data=people_data,
                   participant_count=participant_count, final=final_payload(event))


@main.route("/event/<int:event_id>/availability", methods=["POST"])
@login_required
def save_availability(event_id):
    if not EventMember.query.filter_by(event_id=event_id, user_id=current_user.id).first():
        abort(403)

    data = request.get_json(silent=True) or {}
    slot_keys = data.get("slots", [])

    if not isinstance(slot_keys, list) or len(slot_keys) > 2000:
        abort(400)
    slot_keys = [str(k)[:50] for k in slot_keys if isinstance(k, str)]

    # first-ever response on this event earns chips (checked before the wipe;
    # clearing everything and re-saving could re-trigger — accepted, cosmetic)
    first_response = Availability.query.filter_by(
        event_id=event_id, user_id=current_user.id).first() is None

    Availability.query.filter_by(event_id=event_id, user_id=current_user.id).delete()
    for key in slot_keys:
        db.session.add(Availability(event_id=event_id, user_id=current_user.id, slot_key=key))

    chips_awarded = 0
    if first_response and slot_keys:
        current_user.chip_balance += 25
        chips_awarded = 25

    event_obj = db.session.get(Event, event_id)
    if event_obj:
        now = datetime.now(timezone.utc)
        event_obj.last_activity_at = now
        # keep the parent alive too — /admin/cleanup must not reap a days
        # event whose time-finder child is still active
        if event_obj.parent:
            event_obj.parent.last_activity_at = now

    db.session.commit()
    return jsonify(ok=True, chips_awarded=chips_awarded)
