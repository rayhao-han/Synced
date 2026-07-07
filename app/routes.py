from app import db, limiter
from app.blueprints import main
from app.models import User, Event, EventMember, Availability
from app.forms import LoginForm, RegisterForm, ProfileForm, ForgotPasswordForm, ResetPasswordForm
from app.functionality import add_user, add_event
import secrets
from flask import render_template, redirect, url_for, request, abort, jsonify, session, current_app
from flask_login import login_required, login_user, logout_user, current_user, fresh_login_required
from sqlalchemy.orm import joinedload
from sqlalchemy import text, func
from datetime import date, time, datetime, timezone, timedelta
from urllib.parse import urlparse, urljoin as _urljoin
import re


def _clean(value, max_len):
    return str(value or "").strip()[:max_len]


def _is_safe_redirect_url(target: str) -> bool:
    ref  = urlparse(request.host_url)
    test = urlparse(_urljoin(request.host_url, target))
    return test.scheme in ("http", "https") and ref.netloc == test.netloc

_DAYS_RE = re.compile(r'^[0-6](,[0-6])*$')


def _send_reset_email(to_email, reset_url):
    import resend
    resend.api_key = current_app.config["RESEND_API_KEY"]
    resend.Emails.send({
        "from": "Synced <noreply@syncedapp.au>",
        "to": to_email,
        "subject": "Reset your Synced password",
        "html": f"""
        <div style="background:#fef2dc;font-family:'Courier New',monospace;padding:40px;max-width:520px;margin:0 auto;border-radius:12px;">
          <h1 style="color:#f68b26;font-size:1.8rem;margin:0 0 8px;">Synced</h1>
          <p style="color:#5a2e00;font-size:1rem;line-height:1.6;margin:0 0 24px;">
            Someone requested a password reset for your Synced account.
            If that was you, click the button below. The link expires in 1 hour.
          </p>
          <a href="{reset_url}"
             style="display:inline-block;padding:14px 28px;background:#f68b26;color:#fff;
                    font-family:'Courier New',monospace;font-weight:700;font-size:1rem;
                    border-radius:8px;text-decoration:none;">
            Reset Password
          </a>
          <p style="color:#8a6030;font-size:0.82rem;margin-top:24px;">
            If you didn't request this, you can ignore this email. Your password won't change.
          </p>
        </div>
        """,
    })


@main.route("/")
def index():
    return redirect(url_for("main.login_page"))


@main.route("/ping")
@limiter.exempt
def ping():
    db.session.execute(text("SELECT 1"))
    return jsonify(ok=True)


@main.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per 15 minutes")
def login_page():
    form = LoginForm()
    # preserve the next param across both GET (Flask-Login redirect) and POST (form submission)
    next_url = request.form.get("next", "") or request.args.get("next", "")
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data).first()
        password_ok = user.check_password(form.password.data) if user else False
        if user and password_ok:
            login_user(user)
            if next_url and _is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("main.home_page"))
        return render_template("login.html.jinja", form=form, error="Invalid username or password.", next_url=next_url)
    return render_template("login.html.jinja", form=form, next_url=next_url)


@main.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per 15 minutes")
def register_page():
    form = RegisterForm()
    next_url = request.form.get("next", "") or request.args.get("next", "")
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            return render_template("register.html.jinja", form=form, error="Username already taken.", next_url=next_url)
        if User.query.filter_by(email=form.email.data).first():
            return render_template("register.html.jinja", form=form, error="Email already registered.", next_url=next_url)

        add_user(
            form.username.data,
            form.email.data,
            form.first_name.data,
            form.last_name.data,
            form.password.data
        )

        # auto-login so new users land directly on the heatmap when joining via link
        new_user = User.query.filter_by(username=form.username.data).first()
        login_user(new_user)
        if next_url and _is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.home_page"))
    return render_template("register.html.jinja", form=form, next_url=next_url)


@main.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("3 per hour")
def forgot_password():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.strip().lower()).first()
        if user:
            token = secrets.token_urlsafe(32)
            user.reset_token = token
            user.reset_token_expires = datetime.now(timezone.utc) + timedelta(hours=1)
            db.session.commit()
            reset_url = current_app.config["APP_BASE_URL"] + url_for("main.reset_password", token=token)
            try:
                _send_reset_email(user.email, reset_url)
            except Exception:
                pass
        return render_template("forgot_password.html.jinja", form=ForgotPasswordForm(),
                               success="If that email is registered, we've sent a reset link.")
    return render_template("forgot_password.html.jinja", form=form)


@main.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = User.query.filter_by(reset_token=token).first()
    if not user or not user.reset_token_expires or \
            user.reset_token_expires < datetime.now(timezone.utc):
        return render_template("forgot_password.html.jinja", form=ForgotPasswordForm(),
                               error="That reset link is invalid or has expired. Request a new one.")
    form = ResetPasswordForm()
    if form.validate_on_submit():
        user.set_password(form.password.data)
        user.reset_token = None
        user.reset_token_expires = None
        db.session.commit()
        return render_template("login.html.jinja", form=LoginForm(), next_url="",
                               success="Password reset! Sign in with your new password.")
    return render_template("reset_password.html.jinja", form=form, token=token)


@main.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.login_page"))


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


@main.route("/profile", methods=["GET", "POST"])
@login_required
def profile_page():
    form = ProfileForm(obj=current_user)
    if form.validate_on_submit():
        if form.email.data != current_user.email:
            if User.query.filter_by(email=form.email.data).first():
                return render_template("profile.html.jinja", form=form, error="That email is already in use.")
        current_user.first_name   = _clean(form.first_name.data,   64)
        current_user.last_name    = _clean(form.last_name.data,    64)
        current_user.email        = form.email.data.strip()
        current_user.phone_number = form.phone_number.data.strip() or None
        db.session.commit()
        return redirect(url_for("main.profile_page", saved=1))
    return render_template("profile.html.jinja", form=form, saved=request.args.get("saved"))


@main.route("/event")
@login_required
def create_event():
    return render_template("create_event.html.jinja")


# still needed for the organiser's create flow (URL params, no DB event yet)
@main.route("/event/heatmap_times")
@login_required
def heatmap_times():
    creation_token = secrets.token_hex(16)
    return render_template("heatmap_times.html.jinja", is_owner=True, creation_token=creation_token, event={
        "name":      _clean(request.args.get("name", "My Event"), 100),
        "days":      request.args.get("days", "0,1,2,3,4,5,6"),
        "time_from": request.args.get("timeFrom", "09:00"),
        "time_to":   request.args.get("timeTo", "17:00"),
        "location":  _clean(request.args.get("location", ""), 200),
        "details":   _clean(request.args.get("details", ""), 1000),
    })


@main.route("/event/heatmap_days")
@login_required
def heatmap_days():
    creation_token = secrets.token_hex(16)
    return render_template("heatmap_days.html.jinja", is_owner=True, creation_token=creation_token, event={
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

    # build a plain dict so both heatmap templates get the same shape regardless of source
    if event.event_type == 'days':
        event_data = {
            "name":     event.name,
            "from":     event.date_from.isoformat() if event.date_from else "",
            "to":       event.date_to.isoformat()   if event.date_to   else "",
            "location": event.location or "",
            "details":  event.details  or "",
        }
        return render_template("heatmap_days.html.jinja",
                               event=event_data, is_owner=is_owner, event_id=event.id)
    else:
        event_data = {
            "name":      event.name,
            "days":      event.days_of_week or "0,1,2,3,4,5,6",
            "time_from": event.time_from.strftime("%H:%M") if event.time_from else "09:00",
            "time_to":   event.time_to.strftime("%H:%M")   if event.time_to   else "17:00",
            "location":  event.location or "",
            "details":   event.details  or "",
        }
        return render_template("heatmap_times.html.jinja",
                               event=event_data, is_owner=is_owner, event_id=event.id)


# generates a unique event code and creates the event in the DB
@main.route("/event/code")
@login_required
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
        (time_from, time_to)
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
@login_required
@limiter.limit("10 per 15 minutes")
def join_via_link(code):
    event = Event.query.filter_by(code=code.upper()).first()
    if not event:
        return redirect(url_for("main.home_page", join_error="Code not found. Double-check and try again."))
    if not EventMember.query.filter_by(event_id=event.id, user_id=current_user.id).first():
        db.session.add(EventMember(event_id=event.id, user_id=current_user.id))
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
        params["days"]     = request.form.get("days", "0,1,2,3,4,5,6")
        params["timeFrom"] = request.form.get("timeFrom", "09:00")
        params["timeTo"]   = request.form.get("timeTo",   "17:00")
        return redirect(url_for("main.heatmap_times", **params))


@main.route("/event/<int:event_id>/availability", methods=["GET"])
@login_required
def get_availability(event_id):
    if not EventMember.query.filter_by(event_id=event_id, user_id=current_user.id).first():
        abort(403)

    rows        = Availability.query.filter_by(event_id=event_id).all()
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
    return jsonify(my_slots=my_slots, group_data=group_data, people_data=people_data, participant_count=participant_count)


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

    Availability.query.filter_by(event_id=event_id, user_id=current_user.id).delete()
    for key in slot_keys:
        db.session.add(Availability(event_id=event_id, user_id=current_user.id, slot_key=key))

    event_obj = db.session.get(Event, event_id)
    if event_obj:
        event_obj.last_activity_at = datetime.now(timezone.utc)

    db.session.commit()
    return jsonify(ok=True)


@main.route("/blackjack/chips", methods=["GET"])
@login_required
def blackjack_chips():
    return jsonify(chips=current_user.chip_balance)


@main.route("/blackjack/chips", methods=["POST"])
@login_required
def blackjack_save_chips():
    data  = request.get_json(silent=True) or {}
    chips = data.get("chips")
    if not isinstance(chips, int) or chips < 0 or chips > 1_000_000:
        abort(400)
    current_user.chip_balance = chips
    db.session.commit()
    return jsonify(ok=True)


@main.route("/blackjack/leaderboard", methods=["GET"])
@login_required
def blackjack_leaderboard():
    users = (User.query
             .filter_by(leaderboard_opt_in=True)
             .order_by(User.chip_balance.desc())
             .limit(20).all())
    return jsonify(
        entries=[{"name": u.username, "chips": u.chip_balance, "you": u.id == current_user.id}
                 for u in users],
        opted_in=current_user.leaderboard_opt_in
    )


@main.route("/blackjack/leaderboard/join", methods=["POST"])
@login_required
def blackjack_leaderboard_join():
    data = request.get_json(silent=True) or {}
    current_user.leaderboard_opt_in = bool(data.get("opt_in"))
    db.session.commit()
    return jsonify(ok=True)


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


@main.route("/admin/cleanup")
@limiter.exempt
def admin_cleanup():
    token = request.args.get("token", "")
    if not token or token != current_app.config.get("CLEANUP_TOKEN", ""):
        abort(403)
    cutoff = datetime.now(timezone.utc) - timedelta(days=60)
    stale = Event.query.filter(
        db.or_(
            Event.last_activity_at < cutoff,
            db.and_(Event.last_activity_at.is_(None), Event.created_at < cutoff)
        )
    ).all()
    count = len(stale)
    for event in stale:
        db.session.delete(event)
    db.session.commit()
    return jsonify(deleted=count)
