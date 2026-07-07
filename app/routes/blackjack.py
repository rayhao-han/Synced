from app import db
from app.blueprints import main
from app.models import User
from flask import request, abort, jsonify
from flask_login import login_required, current_user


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
