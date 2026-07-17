"""Transactional email via Resend (free tier: 100/day — fine at this scale).

Callers must wrap sends in try/except and log with logger.exception — a
failed email must never fail the request or roll back a commit."""

from flask import current_app
from markupsafe import escape


def send_email(to, subject, html):
    import resend
    if not current_app.config["RESEND_API_KEY"]:
        raise RuntimeError("RESEND_API_KEY is not configured")
    resend.api_key = current_app.config["RESEND_API_KEY"]
    resend.Emails.send({
        "from": "Synced <noreply@syncedapp.au>",
        "to": to,
        "subject": subject,
        "html": html,
    })
    # confirms in the logs that a send was actually attempted (vs silently skipped)
    current_app.logger.info("Sent Resend email to %s: %s", to, subject)


def send_finalize_email(to_email, event, display, gcal_link, event_url):
    name     = escape(event.name)
    location = escape(event.location or "")
    details  = escape(event.details or "")
    extras   = ""
    if location:
        extras += f'<p style="color:#5a2e00;font-size:0.95rem;margin:0 0 6px;">📍 {location}</p>'
    if details:
        extras += f'<p style="color:#8a6030;font-size:0.88rem;margin:0 0 6px;">{details}</p>'

    html = f"""
    <div style="background:#fef2dc;font-family:'Courier New',monospace;padding:40px;max-width:520px;margin:0 auto;border-radius:12px;">
      <h1 style="color:#f68b26;font-size:1.8rem;margin:0 0 8px;">Synced</h1>
      <p style="color:#5a2e00;font-size:1rem;line-height:1.6;margin:0 0 6px;">
        <strong>{name}</strong> is locked in:
      </p>
      <p style="color:#5a2e00;font-size:1.3rem;font-weight:700;margin:0 0 18px;">📌 {escape(display)}</p>
      {extras}
      <div style="margin-top:24px;">
        <a href="{gcal_link}"
           style="display:inline-block;padding:14px 28px;background:#f68b26;color:#fff;
                  font-family:'Courier New',monospace;font-weight:700;font-size:1rem;
                  border-radius:8px;text-decoration:none;">
          Add to Google Calendar
        </a>
      </div>
      <p style="margin-top:20px;">
        <a href="{event_url}" style="color:#d8540e;font-size:0.9rem;">View the event on Synced →</a>
      </p>
    </div>
    """
    send_email(to_email, f"📌 {event.name} — time locked in", html)
