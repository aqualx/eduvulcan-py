"""URL validation helpers for authenticated API requests."""

from __future__ import annotations

from urllib.parse import urlsplit


def require_https_url(url: str) -> str:
    """Return an absolute HTTPS URL or reject it before any credentials are sent."""
    try:
        parsed = urlsplit(url)
        valid = (
            parsed.scheme.lower() == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
    except ValueError:
        valid = False

    if not valid:
        raise ValueError("URL must be an absolute HTTPS URL without embedded credentials.")
    return url
