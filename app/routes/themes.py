from app import db
from app.blueprints import main
from app.themes import THEMES, unlocked_for
from app.routes.helpers import full_account_required
from flask import request, abort, jsonify
from flask_login import login_required, current_user
import json


@main.route("/themes")
@login_required
def themes_list():
    unlocked = unlocked_for(current_user)
    equipped = current_user.theme or "classic"
    return jsonify(
        chips=current_user.chip_balance,
        equipped=equipped,
        items=[{
            "name":     name,
            "label":    t["label"],
            "price":    t["price"],
            "swatch":   t["swatch"],
            "unlocked": name in unlocked,
            "equipped": name == equipped,
        } for name, t in THEMES.items()],
    )


@main.route("/themes/unlock", methods=["POST"])
@login_required
@full_account_required
def themes_unlock():
    data  = request.get_json(silent=True) or {}
    name  = str(data.get("theme") or "")
    theme = THEMES.get(name)
    if not theme or theme["price"] == 0:
        abort(400)
    if name in unlocked_for(current_user):
        abort(400)
    if current_user.chip_balance < theme["price"]:
        return jsonify(ok=False, error="Not enough chips."), 400

    current_user.chip_balance -= theme["price"]
    owned = json.loads(current_user.unlocked_themes or "[]")
    owned.append(name)
    current_user.unlocked_themes = json.dumps(owned)
    db.session.commit()
    return jsonify(ok=True, chips=current_user.chip_balance)


@main.route("/themes/equip", methods=["POST"])
@login_required
def themes_equip():
    data = request.get_json(silent=True) or {}
    name = str(data.get("theme") or "")
    if name not in unlocked_for(current_user):
        abort(400)
    current_user.theme = name
    db.session.commit()
    return jsonify(ok=True)
