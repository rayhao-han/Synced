from app import db, limiter
from app.blueprints import main
from app.models import Group, GroupMember
from app.forms import GuestJoinForm
from app.functionality import add_group, add_guest, notify
from app.routes.helpers import _clean, full_account_required
from flask import render_template, redirect, url_for, request, abort
from flask_login import login_required, login_user, current_user, fresh_login_required


def _join_group(group, user_id):
    """Adds the user to the group if not already in; returns True when new"""
    if GroupMember.query.filter_by(group_id=group.id, user_id=user_id).first():
        return False
    db.session.add(GroupMember(group_id=group.id, user_id=user_id))
    return True


@main.route("/group/new", methods=["POST"])
@login_required
@full_account_required
def create_group():
    name = _clean(request.form.get("name", ""), 80)
    if not name:
        return redirect(url_for("main.home_page", tab="groups", group_error="Give your group a name."))
    add_group(current_user.id, name)
    return redirect(url_for("main.home_page", tab="groups"))


@main.route("/group/join", methods=["POST"])
@login_required
@limiter.limit("10 per 15 minutes")
def join_group():
    code  = request.form.get("code", "").strip().upper()
    group = Group.query.filter_by(code=code).first()
    if not group:
        return redirect(url_for("main.home_page", tab="groups",
                                group_error="Code not found. Double-check and try again."))
    if _join_group(group, current_user.id):
        if group.owner_id != current_user.id:
            notify([group.owner_id], f"{current_user.first_name} joined {group.name}",
                   url="/home?tab=groups")
        db.session.commit()
    return redirect(url_for("main.home_page", tab="groups"))


@main.route("/group/join/<code>")
@limiter.limit("10 per 15 minutes")
def join_group_via_link(code):
    group = Group.query.filter_by(code=code.upper()).first()

    if current_user.is_authenticated:
        if not group:
            return redirect(url_for("main.home_page", tab="groups",
                                    group_error="Code not found. Double-check and try again."))
        if _join_group(group, current_user.id):
            if group.owner_id != current_user.id:
                notify([group.owner_id], f"{current_user.first_name} joined {group.name}",
                       url="/home?tab=groups")
            db.session.commit()
        return redirect(url_for("main.home_page", tab="groups"))

    # anonymous visitor — same frictionless flow as event links
    return render_template("guest_join.html.jinja", kind="group", icon="👥",
                           invite_name=group.name if group else None,
                           join_action=url_for("main.join_group_as_guest", code=code.upper()),
                           signin_next=f"/group/join/{code.upper()}",
                           form=GuestJoinForm())


@main.route("/group/join/<code>/guest", methods=["POST"])
@limiter.limit("10 per 15 minutes")
def join_group_as_guest(code):
    if current_user.is_authenticated:
        return redirect(url_for("main.join_group_via_link", code=code))

    group = Group.query.filter_by(code=code.upper()).first()
    if not group:
        return render_template("guest_join.html.jinja", kind="group", icon="👥",
                               invite_name=None, join_action="", signin_next="/login",
                               form=GuestJoinForm())

    form = GuestJoinForm()
    if not form.validate_on_submit():
        return render_template("guest_join.html.jinja", kind="group", icon="👥",
                               invite_name=group.name,
                               join_action=url_for("main.join_group_as_guest", code=code.upper()),
                               signin_next=f"/group/join/{code.upper()}",
                               form=form, error="Please enter your name.")

    guest = add_guest(_clean(form.display_name.data, 64))
    login_user(guest, remember=True)
    _join_group(group, guest.id)
    notify([group.owner_id], f"{guest.first_name} joined {group.name}", url="/home?tab=groups")
    db.session.commit()
    return redirect(url_for("main.home_page", tab="groups"))


@main.route("/group/<int:group_id>/leave", methods=["POST"])
@login_required
def leave_group(group_id):
    group = Group.query.get_or_404(group_id)
    # owner can't leave — they'd delete the group instead
    if group.owner_id == current_user.id:
        abort(403)
    membership = GroupMember.query.filter_by(
        group_id=group_id, user_id=current_user.id
    ).first_or_404()
    db.session.delete(membership)
    db.session.commit()
    return redirect(url_for("main.home_page", tab="groups"))


@main.route("/group/<int:group_id>/delete", methods=["POST"])
@login_required
@fresh_login_required
def delete_group(group_id):
    group = Group.query.get_or_404(group_id)
    if group.owner_id != current_user.id:
        abort(403)
    db.session.delete(group)  # cascade removes memberships; events survive
    db.session.commit()
    return redirect(url_for("main.home_page", tab="groups"))
