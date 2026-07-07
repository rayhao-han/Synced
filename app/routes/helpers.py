from flask import request
from urllib.parse import urlparse, urljoin as _urljoin
import re


def _clean(value, max_len):
    return str(value or "").strip()[:max_len]


def _is_safe_redirect_url(target: str) -> bool:
    ref  = urlparse(request.host_url)
    test = urlparse(_urljoin(request.host_url, target))
    return test.scheme in ("http", "https") and ref.netloc == test.netloc


_DAYS_RE = re.compile(r'^[0-6](,[0-6])*$')
