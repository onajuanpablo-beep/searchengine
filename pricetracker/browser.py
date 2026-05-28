from __future__ import annotations

from contextlib import contextmanager

from .config import Settings

_LAUNCH_ARGS = [
    "--no-sandbox",
    "--disable-blink-features=AutomationControlled",
    "--disable-dev-shm-usage",
]


@contextmanager
def browser_session(settings: Settings):
    """Yield a Playwright browser context; raises ImportError if not installed."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=_LAUNCH_ARGS)
        context = browser.new_context(
            user_agent=settings.user_agent,
            viewport={"width": 1366, "height": 900},
            locale="en-US",
        )
        # Hide the most obvious automation tell.
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )
        try:
            yield context
        finally:
            context.close()
            browser.close()


def fetch_rendered(
    context, url: str, settings: Settings, wait_selector: str | None = None
) -> str:
    page = context.new_page()
    try:
        page.goto(
            url, timeout=settings.browser_timeout_ms, wait_until="domcontentloaded"
        )
        if wait_selector:
            try:
                page.wait_for_selector(wait_selector, timeout=settings.browser_wait_ms)
            except Exception:
                page.wait_for_timeout(settings.browser_wait_ms)
        else:
            page.wait_for_timeout(settings.browser_wait_ms)
        return page.content()
    finally:
        page.close()
