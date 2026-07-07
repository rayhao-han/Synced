from flask import request, redirect, url_for
from flask_login import current_user
from functools import wraps
from urllib.parse import urlparse, urljoin as _urljoin
import re


def full_account_required(view):
    """Guests can browse and respond, but some actions (creating events) need
    a full account — send them to the upgrade page. Apply after @login_required."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user.is_authenticated and current_user.is_guest:
            return redirect(url_for("main.upgrade_page"))
        return view(*args, **kwargs)
    return wrapped


def _clean(value, max_len):
    return str(value or "").strip()[:max_len]


def _is_safe_redirect_url(target: str) -> bool:
    ref  = urlparse(request.host_url)
    test = urlparse(_urljoin(request.host_url, target))
    return test.scheme in ("http", "https") and ref.netloc == test.netloc


_DAYS_RE = re.compile(r'^[0-6](,[0-6])*$')
