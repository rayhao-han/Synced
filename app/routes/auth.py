from app import db, limiter
from app.blueprints import main
from app.models import User
from app.forms import LoginForm, RegisterForm, ProfileForm, ForgotPasswordForm, ResetPasswordForm, UpgradeAccountForm
from app.functionality import add_user
from app.routes.helpers import _clean, _is_safe_redirect_url
import secrets
from flask import render_template, redirect, url_for, request, current_app
from flask_login import login_required, login_user, logout_user, current_user
from sqlalchemy import func
from datetime import datetime, timezone, timedelta


def _send_reset_email(to_email, reset_url):
    import resend
    if not current_app.config["RESEND_API_KEY"]:
        raise RuntimeError("RESEND_API_KEY is not configured")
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
    if current_user.is_authenticated:
        return redirect(url_for("main.home_page"))
    return redirect(url_for("main.login_page"))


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
            # remember=True keeps users signed in after the browser closes — without it
            # mobile browsers drop the session cookie and silently log everyone out
            login_user(user, remember=True)
            if next_url and _is_safe_redirect_url(next_url):
                return redirect(next_url)
            return redirect(url_for("main.home_page"))
        return render_template("login.html.jinja", form=form, error="Invalid username or password.", next_url=next_url)
    return render_template("login.html.jinja", form=form, next_url=next_url)


@main.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per 15 minutes")
def register_page():
    # guests already have an account row — upgrading keeps their event responses
    if current_user.is_authenticated and current_user.is_guest:
        return redirect(url_for("main.upgrade_page"))
    form = RegisterForm()
    next_url = request.form.get("next", "") or request.args.get("next", "")
    if form.validate_on_submit():
        if User.query.filter_by(username=form.username.data).first():
            return render_template("register.html.jinja", form=form, error="Username already taken.", next_url=next_url)
        if User.query.filter(func.lower(User.email) == form.email.data.strip().lower()).first():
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
        login_user(new_user, remember=True)
        if next_url and _is_safe_redirect_url(next_url):
            return redirect(next_url)
        return redirect(url_for("main.home_page"))
    return render_template("register.html.jinja", form=form, next_url=next_url)


@main.route("/forgot-password", methods=["GET", "POST"])
@limiter.limit("3 per hour")
def forgot_password():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        # case-insensitive lookup — older accounts stored emails as typed
        email = form.email.data.strip().lower()
        user = User.query.filter(func.lower(User.email) == email).first()
        if user:
            token = secrets.token_urlsafe(32)
            user.reset_token = token
            user.reset_token_expires = datetime.now(timezone.utc) + timedelta(hours=1)
            db.session.commit()
            reset_url = current_app.config["APP_BASE_URL"] + url_for("main.reset_password", token=token)
            try:
                _send_reset_email(user.email, reset_url)
            except Exception:
                # still show the generic success message (don't leak whether the
                # email is registered), but make the failure diagnosable
                current_app.logger.exception("Password reset email failed to send")
        return render_template("forgot_password.html.jinja", form=ForgotPasswordForm(),
                               success="If that email is registered, we've sent a reset link.")
    return render_template("forgot_password.html.jinja", form=form)


@main.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = User.query.filter_by(reset_token=token).first()
    expires = user.reset_token_expires if user else None
    if expires is not None and expires.tzinfo is None:
        # SQLite returns naive datetimes — stored values are UTC
        expires = expires.replace(tzinfo=timezone.utc)
    if not user or not expires or expires < datetime.now(timezone.utc):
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


@main.route("/upgrade", methods=["GET", "POST"])
@login_required
@limiter.limit("5 per 15 minutes")
def upgrade_page():
    if not current_user.is_guest:
        return redirect(url_for("main.home_page"))

    form = UpgradeAccountForm()
    if form.validate_on_submit():
        username = form.username.data.strip()
        email    = form.email.data.strip().lower()
        if User.query.filter(User.username == username, User.id != current_user.id).first():
            return render_template("upgrade.html.jinja", form=form, error="Username already taken.")
        if User.query.filter(func.lower(User.email) == email, User.id != current_user.id).first():
            return render_template("upgrade.html.jinja", form=form, error="Email already registered.")

        current_user.username = username
        current_user.email    = email
        current_user.set_password(form.password.data)
        current_user.is_guest = False
        db.session.commit()
        # re-issue the session + remember cookie for the now-full account
        login_user(current_user, remember=True)
        return redirect(url_for("main.home_page"))
    return render_template("upgrade.html.jinja", form=form)


@main.route("/profile", methods=["GET", "POST"])
@login_required
def profile_page():
    # guests set up credentials first — profile assumes email exists
    if current_user.is_guest:
        return redirect(url_for("main.upgrade_page"))
    form = ProfileForm(obj=current_user)
    if form.validate_on_submit():
        new_email = form.email.data.strip().lower()
        if new_email != (current_user.email or "").lower():
            if User.query.filter(func.lower(User.email) == new_email).first():
                return render_template("profile.html.jinja", form=form, error="That email is already in use.")
        current_user.first_name   = _clean(form.first_name.data,   64)
        current_user.last_name    = _clean(form.last_name.data,    64)
        current_user.email        = new_email
        current_user.phone_number = form.phone_number.data.strip() or None
        db.session.commit()
        return redirect(url_for("main.profile_page", saved=1))
    return render_template("profile.html.jinja", form=form, saved=request.args.get("saved"))
