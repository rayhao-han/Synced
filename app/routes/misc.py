from app import db, limiter
from app.blueprints import main
from app.models import Event
from flask import request, abort, jsonify, current_app, url_for, Response
from sqlalchemy import text
from datetime import datetime, timezone, timedelta


@main.route("/ping")
@limiter.exempt
def ping():
    db.session.execute(text("SELECT 1"))
    return jsonify(ok=True)


@main.route("/robots.txt")
@limiter.exempt
def robots_txt():
    base = current_app.config["APP_BASE_URL"].rstrip("/")
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /home\n"
        "Disallow: /event\n"
        "Disallow: /join\n"
        "Disallow: /profile\n"
        "Disallow: /blackjack\n"
        "Disallow: /admin\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )
    return Response(body, mimetype="text/plain")


@main.route("/sitemap.xml")
@limiter.exempt
def sitemap_xml():
    base  = current_app.config["APP_BASE_URL"].rstrip("/")
    paths = [url_for("main.login_page"), url_for("main.register_page")]
    urls  = "".join(f"<url><loc>{base}{p}</loc></url>" for p in paths)
    body  = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{urls}</urlset>"
    )
    return Response(body, mimetype="application/xml")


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
