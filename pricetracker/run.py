from __future__ import annotations

import argparse
import sys
import time
from datetime import date

import requests

from . import config, email_send, report, storage
from .report import ProductSummary
from .scraper import scrape_source, scrape_source_browser


class _LazyBrowser:
    """Launches one headless browser context on first failure, then reuses it."""

    def __init__(self, settings):
        self.settings = settings
        self._cm = None
        self.context = None
        self.unavailable = False

    def get(self):
        if self.context is None and not self.unavailable:
            try:
                from .browser import browser_session

                self._cm = browser_session(self.settings)
                self.context = self._cm.__enter__()
            except Exception as exc:
                print(f"  browser fallback unavailable: {exc}", file=sys.stderr)
                self.unavailable = True
        return self.context

    def close(self):
        if self._cm is not None:
            try:
                self._cm.__exit__(None, None, None)
            except Exception:
                pass


def _summarize(conn, product, results, run_date) -> ProductSummary:
    priced = [r for r in results if r.price is not None]
    best = min(priced, key=lambda r: r.price) if priced else None
    lowest = best.price if best else None
    prev_date, prev_lowest = storage.previous_lowest(conn, product.key, run_date)
    prior_atl = storage.all_time_low_before(conn, product.key, run_date)

    atl_candidates = [v for v in (lowest, prior_atl) if v is not None]
    atl = min(atl_candidates) if atl_candidates else None

    return ProductSummary(
        name=product.name,
        quantity=product.quantity,
        lowest=lowest,
        best=best,
        prev_date=prev_date,
        prev_lowest=prev_lowest,
        atl=prior_atl if prior_atl is not None else atl,
        target=product.target_price,
        rows=results,
    )


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pricetracker", description=__doc__)
    parser.add_argument("--config", help="path to config.yaml")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="scrape and print the report to stdout without sending email",
    )
    args = parser.parse_args(argv)

    cfg = config.load_config(args.config)
    email_cfg = config.load_email_config()
    run_date = date.today().isoformat()

    conn = storage.connect()
    session = requests.Session()
    browser = _LazyBrowser(cfg.settings)
    summaries: list[ProductSummary] = []

    try:
        for product in cfg.products:
            print(f"[{run_date}] {product.name}", file=sys.stderr)
            results = []
            for src in product.sources:
                result = scrape_source(src, cfg.settings, session)
                via = ""
                if result.price is None and cfg.settings.use_browser_fallback:
                    context = browser.get()
                    if context is not None:
                        rendered = scrape_source_browser(context, src, cfg.settings)
                        if rendered.price is not None:
                            result, via = rendered, " [browser]"
                storage.record(conn, run_date, product.key, result)
                status = (
                    f"${result.price:,.2f}{via}"
                    if result.price is not None
                    else f"({result.error})"
                )
                print(f"    {src.store}: {status}", file=sys.stderr)
                results.append(result)
                time.sleep(cfg.settings.request_delay)
            conn.commit()
            summaries.append(_summarize(conn, product, results, run_date))
    finally:
        browser.close()

    subject = report.build_subject(summaries, run_date)
    text_body = report.render_text(summaries, run_date, cfg.settings.currency)
    html_body = report.render_html(summaries, run_date, cfg.settings.currency)
    conn.close()

    if args.dry_run:
        print("\n--- SUBJECT ---")
        print(subject)
        print("\n--- TEXT BODY ---")
        print(text_body)
        return 0

    if not email_cfg.is_configured:
        print(
            "\nEmail not configured (see .env.example); printing report instead:\n",
            file=sys.stderr,
        )
        print(text_body)
        return 1

    email_send.send_email(email_cfg, subject, html_body, text_body)
    print(f"Sent report to {', '.join(email_cfg.to)}", file=sys.stderr)
    return 0
