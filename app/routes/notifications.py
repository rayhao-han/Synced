from app import db
from app.blueprints import main
from app.models import Notification
from flask import jsonify
from flask_login import login_required, current_user
from datetime import datetime, timezone


@main.route("/notifications")
@login_required
def notifications_list():
    items = (Notification.query
             .filter_by(user_id=current_user.id)
             .order_by(Notification.created_at.desc())
             .limit(20).all())
    unread = Notification.query.filter_by(user_id=current_user.id, read_at=None).count()
    return jsonify(
        items=[{
            "id":         n.id,
            "message":    n.message,
            "url":        n.url,
            "created_at": (n.created_at.isoformat() + "Z") if n.created_at else None,
            "read":       n.read_at is not None,
        } for n in items],
        unread=unread,
    )


@main.route("/notifications/read", methods=["POST"])
@login_required
def notifications_read():
    (Notification.query
     .filter_by(user_id=current_user.id, read_at=None)
     .update({"read_at": datetime.now(timezone.utc)}))
    db.session.commit()
    return jsonify(ok=True)
