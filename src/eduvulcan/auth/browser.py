"""Semi-automated browser helper to capture https://eduvulcan.pl/api/ap after manual login."""

from __future__ import annotations

import asyncio
import logging
import time

from eduvulcan.auth.ap import parse_ap_input
from eduvulcan.constants import AP_URL
from eduvulcan.exceptions import EduVulcanError

_LOGGER = logging.getLogger(__name__)
LOGIN_URL = "https://eduvulcan.pl"


async def capture_ap_via_browser(
    login_url: str = LOGIN_URL,
    ap_url: str = AP_URL,
    timeout_seconds: float = 300.0,
    poll_interval_seconds: float = 2.0,
) -> str:
    """Open a visible Chromium browser for manual login, then capture /api/ap.

    Requires optional dependency: ``pip install eduvulcan-api[browser]``
    and ``playwright install chromium``.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise EduVulcanError(
            "Playwright is required for browser capture. "
            'Install it with: pip install -e ".[browser]" && playwright install chromium'
        ) from exc

    deadline = time.monotonic() + timeout_seconds
    last_error: str | None = None

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()

        try:
            await page.goto(login_url, wait_until="domcontentloaded")

            while time.monotonic() < deadline:
                if page.is_closed():
                    raise EduVulcanError("Browser window was closed before login completed.")

                try:
                    resp = await context.request.get(ap_url)
                    if resp.ok:
                        text = await resp.text()
                        try:
                            ap = parse_ap_input(text)
                            if ap.success and ap.tokens:
                                return text
                        except Exception as exc:
                            last_error = f"Failed to parse /api/ap response: {exc}"
                            _LOGGER.debug("%s", last_error)
                    else:
                        last_error = f"HTTP {resp.status} from {ap_url}"
                        _LOGGER.debug("%s", last_error)
                except Exception as exc:
                    last_error = f"Request to {ap_url} failed: {exc}"
                    _LOGGER.debug("%s", last_error)

                await asyncio.sleep(poll_interval_seconds)

            msg = f"Timed out after {timeout_seconds:.0f}s waiting for eduVULCAN login."
            if last_error is not None:
                msg = f"{msg} Last error: {last_error}"
            raise TimeoutError(msg)
        finally:
            await browser.close()
