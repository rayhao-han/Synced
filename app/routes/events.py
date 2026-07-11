from app import db, limiter
from app.blueprints import main
from app.models import Event, EventMember, User, Group, GroupMember
from app.forms import GuestJoinForm
from app.functionality import add_event, add_guest, notify, finalize_event, generate_event_code
from app.calendar_export import final_payload, final_display, gcal_url, ics_content
from app.emailing import send_finalize_email
from app.routes.helpers import _clean, _DAYS_RE, full_account_required
import secrets
from flask import render_template, redirect, url_for, request, abort, session, jsonify, Response, current_app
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

    # locked-in display text for finalized events (home card sub-line)
    finals = {e.id: final_display(e) for e in events if e.finalized_at}

    # friend groups for the Groups tab
    groups = [gm.group for gm in GroupMember.query
              .filter_by(user_id=current_user.id)
              .options(joinedload(GroupMember.group)).all()]
    group_counts = {}
    if groups:
        rows = (
            db.session.query(GroupMember.group_id, func.count(GroupMember.id).label("cnt"))
            .filter(GroupMember.group_id.in_([g.id for g in groups]))
            .group_by(GroupMember.group_id)
            .all()
        )
        group_counts = {row.group_id: row.cnt for row in rows}

    join_error = request.args.get("join_error")
    create_event_url = url_for("main.create_event")
    return render_template("home.html.jinja", events=events, member_counts=member_counts,
                           finals=finals, join_error=join_error, create_event_url=create_event_url,
                           groups=groups, group_counts=group_counts,
                           group_error=request.args.get("group_error"),
                           active_tab=request.args.get("tab"))


@main.route("/event")
@login_required
@full_account_required
def create_event():
    # groups the user belongs to — offered as an optional auto-invite
    groups = [gm.group for gm in GroupMember.query
              .filter_by(user_id=current_user.id)
              .options(joinedload(GroupMember.group)).all()]
    return render_template("create_event.html.jinja", groups=groups)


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
        "day_label":    None,
        "group_id":     request.args.get("groupId", "") if request.args.get("groupId", "").isdigit() else "",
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
        "group_id": request.args.get("groupId", "") if request.args.get("groupId", "").isdigit() else "",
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
                               event=event_data, is_owner=is_owner, event_id=event.id,
                               final=final_payload(event),
                               zoom_child=event.children[0] if event.children else None)
    else:
        # 'week' and 'day_times' both render the times grid; day_times pins the
        # single column's header to the concrete date
        day_label = None
        if event.event_type == 'day_times' and event.date_from:
            day_label = f"{event.date_from:%a %b} {event.date_from.day}"
        event_data = {
            "name":         event.name,
            "days":         event.days_of_week or "0,1,2,3,4,5,6",
            "time_from":    event.time_from.strftime("%H:%M") if event.time_from else "09:00",
            "time_to":      event.time_to.strftime("%H:%M")   if event.time_to   else "17:00",
            "slot_minutes": event.slot_minutes,
            "day_label":    day_label,
            "location":     event.location or "",
            "details":      event.details  or "",
        }
        return render_template("heatmap.html.jinja", mode="times",
                               event=event_data, is_owner=is_owner, event_id=event.id,
                               final=final_payload(event), parent_event=event.parent)


def _add_membership(event, user_id):
    """Adds the user to the event AND its linked parent/children so zoom
    rosters stay in sync. Returns True if newly added to the given event."""
    family = [event] + list(event.children)
    if event.parent:
        family.append(event.parent)
    newly = False
    for e in family:
        if not EventMember.query.filter_by(event_id=e.id, user_id=user_id).first():
            db.session.add(EventMember(event_id=e.id, user_id=user_id))
            if e.id == event.id:
                newly = True
    return newly


@main.route("/event/<int:event_id>/finalize", methods=["POST"])
@login_required
def finalize(event_id):
    event = Event.query.get_or_404(event_id)
    if event.organizer_id != current_user.id:
        abort(403)

    data = request.get_json(silent=True) or {}
    slot_key = str(data.get("slot_key") or "").strip()[:20]

    if not slot_key:
        # unfinalize — organizer changed their mind
        event.final_slot_key = None
        event.final_duration_minutes = None
        event.finalized_at = None
        db.session.commit()
        return jsonify(ok=True, final=None)

    duration = data.get("duration_minutes")
    if event.event_type == "days":
        try:
            picked = date.fromisoformat(slot_key)
        except ValueError:
            abort(400)
        if event.date_from and event.date_to and not (event.date_from <= picked <= event.date_to):
            abort(400)
        duration = None
    else:
        # times grids: "dayIndex-absoluteSlot" at this event's granularity
        parts = slot_key.split("-")
        if len(parts) != 2 or not all(p.isdigit() for p in parts):
            abort(400)
        day_idx, slot = int(parts[0]), int(parts[1])
        allowed_days = [int(d) for d in (event.days_of_week or "").split(",") if d != ""]
        start_slot = (event.time_from.hour * 60 + event.time_from.minute) // event.slot_minutes
        end_slot   = (event.time_to.hour   * 60 + event.time_to.minute)   // event.slot_minutes
        if day_idx not in allowed_days or not (start_slot <= slot < end_slot):
            abort(400)
        # exact from→to range picking: any positive multiple of the grid
        # granularity, as long as the range stays inside the daily window
        if not isinstance(duration, int) or duration <= 0 or duration % event.slot_minutes:
            abort(400)
        if slot + duration // event.slot_minutes > end_slot:
            abort(400)

    finalize_event(event, slot_key, duration)
    db.session.commit()

    # emails after the commit — a send failure must never roll back the finalize
    recipients = (User.query.join(EventMember, EventMember.user_id == User.id)
                  .filter(EventMember.event_id == event.id,
                          User.email.isnot(None),
                          User.id != current_user.id).all())
    display   = final_display(event)
    g_url     = gcal_url(event)
    event_url = current_app.config["APP_BASE_URL"] + url_for("main.event_heatmap", event_id=event.id)
    for r in recipients:
        try:
            send_finalize_email(r.email, event, display, g_url, event_url)
        except Exception:
            current_app.logger.exception("Finalize email failed to send")

    return jsonify(ok=True, final=final_payload(event))


@main.route("/event/<int:event_id>/zoom", methods=["POST"])
@login_required
def zoom_event(event_id):
    """Creates a day_times child: a time grid for the finalized day of a
    days-mode event. Members are carried over and notified."""
    parent = Event.query.get_or_404(event_id)
    if parent.organizer_id != current_user.id:
        abort(403)
    if parent.event_type != "days" or not parent.finalized_at or not parent.final_slot_key:
        abort(400)
    if parent.children:
        # one time-finder per event — just go there
        return redirect(url_for("main.event_heatmap", event_id=parent.children[0].id))

    try:
        picked_date = date.fromisoformat(parent.final_slot_key)
        time_from = time.fromisoformat(request.form.get("timeFrom", "09:00"))
        time_to   = time.fromisoformat(request.form.get("timeTo",   "21:00"))
        raw_slot_minutes = request.form.get("slotMinutes", "30")
        if raw_slot_minutes not in ("15", "30", "60") or time_from >= time_to:
            abort(400)
    except ValueError:
        abort(400)

    child = Event(
        organizer_id    = parent.organizer_id,
        code            = generate_event_code(),
        name            = parent.name,
        location        = parent.location,
        details         = parent.details,
        event_type      = "day_times",
        date_from       = picked_date,
        date_to         = picked_date,
        # the concrete date's weekday (Mon=0) — keeps "d-slot" keys and the
        # finalize validation working unchanged
        days_of_week    = str(picked_date.weekday()),
        time_from       = time_from,
        time_to         = time_to,
        slot_minutes    = int(raw_slot_minutes),
        parent_event_id = parent.id,
    )
    db.session.add(child)
    db.session.flush()  # need child.id for memberships + notification url

    member_ids = [m.user_id for m in parent.members]
    for uid in member_ids:
        db.session.add(EventMember(event_id=child.id, user_id=uid))

    day_disp = f"{picked_date:%a, %b} {picked_date.day}"
    notify([uid for uid in member_ids if uid != current_user.id],
           f"⏰ {parent.name}: finding a time for {day_disp} — mark your times",
           url=f"/event/{child.id}/heatmap", event_id=child.id)
    db.session.commit()
    return redirect(url_for("main.event_heatmap", event_id=child.id))


@main.route("/event/<int:event_id>/final.ics")
@login_required
def event_final_ics(event_id):
    event = Event.query.get_or_404(event_id)
    if not EventMember.query.filter_by(event_id=event_id, user_id=current_user.id).first():
        abort(403)
    if not event.finalized_at or not event.final_slot_key:
        abort(404)
    return Response(ics_content(event), mimetype="text/calendar",
                    headers={"Content-Disposition": f"attachment; filename={event.code}.ics"})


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

    # optional group auto-invite: add every group member + notify them
    raw_group_id = request.args.get("groupId", "")
    if raw_group_id.isdigit():
        group = db.session.get(Group, int(raw_group_id))
        # only groups the organizer actually belongs to
        if group and GroupMember.query.filter_by(group_id=group.id, user_id=current_user.id).first():
            event = db.session.get(Event, event_id)
            invited = []
            for gm in group.members:
                if gm.user_id != current_user.id and \
                        not EventMember.query.filter_by(event_id=event_id, user_id=gm.user_id).first():
                    db.session.add(EventMember(event_id=event_id, user_id=gm.user_id))
                    invited.append(gm.user_id)
            notify(invited, f"📅 {current_user.first_name} invited you to {event.name}",
                   url=f"/event/{event_id}/heatmap", event_id=event_id)
            db.session.commit()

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
        if _add_membership(event, current_user.id):
            if event.organizer_id != current_user.id:
                notify([event.organizer_id], f"{current_user.first_name} joined {event.name}",
                       url=f"/event/{event.id}/heatmap", event_id=event.id)
            db.session.commit()
        return redirect(url_for("main.event_heatmap", event_id=event.id))

    # anonymous visitor — no login wall, just ask for a name (invite_name=None
    # shows an invalid-link message instead of the form)
    return render_template("guest_join.html.jinja", kind="event", icon="📅",
                           invite_name=event.name if event else None,
                           join_action=url_for("main.join_as_guest", code=code.upper()),
                           signin_next=f"/join/{code.upper()}",
                           form=GuestJoinForm())


@main.route("/join/<code>/guest", methods=["POST"])
@limiter.limit("10 per 15 minutes")
def join_as_guest(code):
    if current_user.is_authenticated:
        return redirect(url_for("main.join_via_link", code=code))

    event = Event.query.filter_by(code=code.upper()).first()
    if not event:
        return render_template("guest_join.html.jinja", kind="event", icon="📅",
                               invite_name=None, join_action="", signin_next="/login",
                               form=GuestJoinForm())

    form = GuestJoinForm()
    if not form.validate_on_submit():
        return render_template("guest_join.html.jinja", kind="event", icon="📅",
                               invite_name=event.name,
                               join_action=url_for("main.join_as_guest", code=code.upper()),
                               signin_next=f"/join/{code.upper()}",
                               form=form, error="Please enter your name.")

    guest = add_guest(_clean(form.display_name.data, 64))
    # remember cookie keeps the same guest identity on this device for 30 days
    login_user(guest, remember=True)
    _add_membership(event, guest.id)
    notify([event.organizer_id], f"{guest.first_name} joined {event.name}",
           url=f"/event/{event.id}/heatmap", event_id=event.id)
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
    if request.form.get("groupId", "").isdigit():
        params["groupId"] = request.form.get("groupId")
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

    if _add_membership(event, current_user.id):
        if event.organizer_id != current_user.id:
            notify([event.organizer_id], f"{current_user.first_name} joined {event.name}",
                   url=f"/event/{event.id}/heatmap", event_id=event.id)
        db.session.commit()

    return redirect(url_for("main.event_heatmap", event_id=event.id))
