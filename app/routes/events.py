from app import db, limiter
from app.blueprints import main
from app.models import Event, EventMember
from app.forms import GuestJoinForm
from app.functionality import add_event, add_guest
from app.routes.helpers import _clean, _DAYS_RE, full_account_required
import secrets
from flask import render_template, redirect, url_for, request, abort, session
from flask_login import login_required, login_user, current_user, fresh_login_required
from sqlalchemy.orm import joinedload
from sqlalchemy import func
from datetime import date, time


@main.route("/home")
@login_required
def home_page():
    # grab every event this user is part of — joinedload avoids N+1 queries
    memberships = (
        EventMember.query
        .filter_by(user_id=current_user.id)
        .options(joinedload(EventMember.event))
        .all()
    )
    events = [m.event for m in memberships]

    event_ids = [e.id for e in events]
    member_counts = {}
    if event_ids:
        rows = (
            db.session.query(EventMember.event_id, func.count(EventMember.id).label("cnt"))
            .filter(EventMember.event_id.in_(event_ids))
            .group_by(EventMember.event_id)
            .all()
        )
        member_counts = {row.event_id: row.cnt for row in rows}

    join_error = request.args.get("join_error")
    create_event_url = url_for("main.create_event")
    return render_template("home.html.jinja", events=events, member_counts=member_counts, join_error=join_error, create_event_url=create_event_url)


@main.route("/event")
@login_required
@full_account_required
def create_event():
    return render_template("create_event.html.jinja")


# still needed for the organiser's create flow (URL params, no DB event yet)
@main.route("/event/heatmap_times")
@login_required
@full_account_required
def heatmap_times():
    creation_token = secrets.token_hex(16)
    slot_minutes = request.args.get("slotMinutes", "30")
    if slot_minutes not in ("15", "30", "60"):
        slot_minutes = "30"
    return render_template("heatmap.html.jinja", mode="times", is_owner=True,
                           creation_token=creation_token, event={
        "name":         _clean(request.args.get("name", "My Event"), 100),
        "days":         request.args.get("days", "0,1,2,3,4,5,6"),
        "time_from":    request.args.get("timeFrom", "09:00"),
        "time_to":      request.args.get("timeTo", "17:00"),
        "slot_minutes": int(slot_minutes),
        "location":     _clean(request.args.get("location", ""), 200),
        "details":      _clean(request.args.get("details", ""), 1000),
    })


@main.route("/event/heatmap_days")
@login_required
@full_account_required
def heatmap_days():
    creation_token = secrets.token_hex(16)
    return render_template("heatmap.html.jinja", mode="days", is_owner=True,
                           creation_token=creation_token, event={
        "name":     _clean(request.args.get("name", "My Event"), 100),
        "from":     request.args.get("from", ""),
        "to":       request.args.get("to", ""),
        "location": _clean(request.args.get("location", ""), 200),
        "details":  _clean(request.args.get("details", ""), 1000),
    })


# heatmap route for events already in the DB (join flow + revisiting your own event)
@main.route("/event/<int:event_id>/heatmap")
@login_required
def event_heatmap(event_id):
    event = Event.query.get_or_404(event_id)

    # kick out anyone who isn't actually in this event
    member = EventMember.query.filter_by(event_id=event_id, user_id=current_user.id).first()
    if not member:
        abort(403)

    is_owner = (event.organizer_id == current_user.id)

    # build a plain dict so the heatmap template gets the same shape regardless of source
    if event.event_type == 'days':
        event_data = {
            "name":     event.name,
            "from":     event.date_from.isoformat() if event.date_from else "",
            "to":       event.date_to.isoformat()   if event.date_to   else "",
            "location": event.location or "",
            "details":  event.details  or "",
        }
        return render_template("heatmap.html.jinja", mode="days",
                               event=event_data, is_owner=is_owner, event_id=event.id)
    else:
        event_data = {
            "name":         event.name,
            "days":         event.days_of_week or "0,1,2,3,4,5,6",
            "time_from":    event.time_from.strftime("%H:%M") if event.time_from else "09:00",
            "time_to":      event.time_to.strftime("%H:%M")   if event.time_to   else "17:00",
            "slot_minutes": event.slot_minutes,
            "location":     event.location or "",
            "details":      event.details  or "",
        }
        return render_template("heatmap.html.jinja", mode="times",
                               event=event_data, is_owner=is_owner, event_id=event.id)


# generates a unique event code and creates the event in the DB
@main.route("/event/code")
@login_required
@full_account_required
def event_code():
    # Idempotency: if the same creation_token is seen again, return the existing event
    # instead of inserting a duplicate. This covers rapid double-clicks and browser-back.
    creation_token = request.args.get("creation_token", "")
    if creation_token:
        existing_id = session.get("event_tokens", {}).get(creation_token)
        if existing_id:
            return redirect(url_for("main.event_view_code", event_id=existing_id))

    event_type = request.args.get("type", "days")
    if event_type not in ("days", "week"):
        abort(400)

    try:
        raw_from  = request.args.get("from", "")
        raw_to    = request.args.get("to", "")
        date_from = date.fromisoformat(raw_from) if raw_from else None
        date_to   = date.fromisoformat(raw_to)   if raw_to   else None

        days_of_week = request.args.get("days", "0,1,2,3,4,5,6")
        if not _DAYS_RE.match(days_of_week):
            abort(400)
        raw_time_from = request.args.get("timeFrom", "09:00")
        raw_time_to   = request.args.get("timeTo",   "17:00")
        time_from = time.fromisoformat(raw_time_from)
        time_to   = time.fromisoformat(raw_time_to)

        raw_slot_minutes = request.args.get("slotMinutes", "30")
        if raw_slot_minutes not in ("15", "30", "60"):
            abort(400)
        slot_minutes = int(raw_slot_minutes)
    except ValueError:
        abort(400)

    event_id = add_event(
        current_user.id,
        _clean(request.args.get("name", "My Event"), 100),
        _clean(request.args.get("location", ""), 200),
        _clean(request.args.get("details", ""), 1000),
        event_type,
        (date_from, date_to),
        days_of_week,
        (time_from, time_to),
        slot_minutes
    )

    if creation_token:
        tokens = session.get("event_tokens", {})
        tokens[creation_token] = event_id
        session["event_tokens"] = tokens

    return redirect(url_for("main.event_view_code", event_id=event_id))


@main.route("/event/<int:event_id>/code")
@login_required
def event_view_code(event_id):
    event = Event.query.get_or_404(event_id)
    # only members can see the code
    if not EventMember.query.filter_by(event_id=event_id, user_id=current_user.id).first():
        abort(403)
    join_url = url_for("main.join_via_link", code=event.code, _external=True)
    return render_template("code.html.jinja", event=event,
                           is_owner=(event.organizer_id == current_user.id),
                           join_url=join_url)


@main.route("/join/<code>")
@limiter.limit("10 per 15 minutes")
def join_via_link(code):
    event = Event.query.filter_by(code=code.upper()).first()

    if current_user.is_authenticated:
        if not event:
            return redirect(url_for("main.home_page", join_error="Code not found. Double-check and try again."))
        if not EventMember.query.filter_by(event_id=event.id, user_id=current_user.id).first():
            db.session.add(EventMember(event_id=event.id, user_id=current_user.id))
            db.session.commit()
        return redirect(url_for("main.event_heatmap", event_id=event.id))

    # anonymous visitor — no login wall, just ask for a name (event=None shows
    # an invalid-link message instead of the form)
    return render_template("guest_join.html.jinja", event=event, code=code.upper(),
                           form=GuestJoinForm())


@main.route("/join/<code>/guest", methods=["POST"])
@limiter.limit("10 per 15 minutes")
def join_as_guest(code):
    if current_user.is_authenticated:
        return redirect(url_for("main.join_via_link", code=code))

    event = Event.query.filter_by(code=code.upper()).first()
    if not event:
        return render_template("guest_join.html.jinja", event=None, code=code.upper(),
                               form=GuestJoinForm())

    form = GuestJoinForm()
    if not form.validate_on_submit():
        return render_template("guest_join.html.jinja", event=event, code=code.upper(),
                               form=form, error="Please enter your name.")

    guest = add_guest(_clean(form.display_name.data, 64))
    # remember cookie keeps the same guest identity on this device for 30 days
    login_user(guest, remember=True)
    db.session.add(EventMember(event_id=event.id, user_id=guest.id))
    db.session.commit()
    return redirect(url_for("main.event_heatmap", event_id=event.id))


@main.route("/event/<int:event_id>/delete", methods=["POST"])
@login_required
@fresh_login_required
def delete_event(event_id):
    event = Event.query.get_or_404(event_id)

    # only the organiser can wipe the whole event
    if event.organizer_id != current_user.id:
        abort(403)

    db.session.delete(event)  # cascade removes all EventMember rows too
    db.session.commit()
    return redirect(url_for("main.home_page"))


@main.route("/event/<int:event_id>/leave", methods=["POST"])
@login_required
def leave_event(event_id):
    event = Event.query.get_or_404(event_id)

    # organiser can't "leave" — they'd need to delete the whole thing
    if event.organizer_id == current_user.id:
        abort(403)

    membership = EventMember.query.filter_by(
        event_id=event_id, user_id=current_user.id
    ).first_or_404()

    db.session.delete(membership)
    db.session.commit()
    return redirect(url_for("main.home_page"))


# bridge between the create form (POST) and the heatmap preview pages (GET)
# the event isn't saved to the DB yet — that only happens when the organiser
# confirms and hits the "view code" button on the heatmap preview
@main.route("/event/new", methods=["POST"])
@login_required
@full_account_required
def create_event_post():
    event_type = request.form.get("type", "days")
    params = {
        "name":     _clean(request.form.get("name", "My Event"), 100),
        "location": _clean(request.form.get("location", ""), 200),
        "details":  _clean(request.form.get("details", ""), 1000),
    }
    if event_type == "days":
        params["from"] = request.form.get("from", "")
        params["to"]   = request.form.get("to",   "")
        return redirect(url_for("main.heatmap_days", **params))
    else:
        params["days"]        = request.form.get("days", "0,1,2,3,4,5,6")
        params["timeFrom"]    = request.form.get("timeFrom", "09:00")
        params["timeTo"]      = request.form.get("timeTo",   "17:00")
        params["slotMinutes"] = request.form.get("slotMinutes", "30")
        return redirect(url_for("main.heatmap_times", **params))


@main.route("/event/join", methods=["POST"])
@login_required
@limiter.limit("10 per 15 minutes")
def join_event():
    code = request.form.get("code", "").strip().upper()
    event = Event.query.filter_by(code=code).first()

    if not event:
        return redirect(url_for("main.home_page", join_error="Code not found. Double-check and try again."))

    # only insert a new membership if they're not already in
    already_member = EventMember.query.filter_by(
        event_id=event.id, user_id=current_user.id
    ).first()
    if not already_member:
        db.session.add(EventMember(event_id=event.id, user_id=current_user.id))
        db.session.commit()

    return redirect(url_for("main.event_heatmap", event_id=event.id))
