from __future__ import annotations

import html
from dataclasses import dataclass

from .scraper import PriceResult


@dataclass
class ProductSummary:
    name: str
    quantity: int
    lowest: float | None
    best: PriceResult | None
    prev_date: str | None
    prev_lowest: float | None
    atl: float | None
    target: float | None
    rows: list[PriceResult]

    @property
    def is_new_low(self) -> bool:
        return self.lowest is not None and (
            self.atl is None or self.lowest < self.atl
        )

    @property
    def below_target(self) -> bool:
        return (
            self.target is not None
            and self.lowest is not None
            and self.lowest <= self.target
        )

    @property
    def delta(self) -> float | None:
        if self.lowest is None or self.prev_lowest is None:
            return None
        return self.lowest - self.prev_lowest


def _money(value: float | None, currency: str = "USD") -> str:
    if value is None:
        return "—"
    symbol = "$" if currency == "USD" else f"{currency} "
    return f"{symbol}{value:,.2f}"


def _delta_text(summary: ProductSummary, currency: str) -> str:
    delta = summary.delta
    if delta is None:
        return "no prior data"
    if abs(delta) < 0.005:
        return "no change"
    pct = (delta / summary.prev_lowest * 100) if summary.prev_lowest else 0.0
    arrow = "down" if delta < 0 else "up"
    return f"{arrow} {_money(abs(delta), currency)} ({pct:+.1f}%) vs {summary.prev_date}"


def build_subject(summaries: list[ProductSummary], run_date: str) -> str:
    new_lows = sum(1 for s in summaries if s.is_new_low)
    below = sum(1 for s in summaries if s.below_target)
    flags = []
    if new_lows:
        flags.append(f"{new_lows} new low{'s' if new_lows > 1 else ''}")
    if below:
        flags.append(f"{below} below target")
    suffix = f" — {', '.join(flags)}" if flags else ""
    return f"PC Parts Price Report — {run_date}{suffix}"


def render_text(
    summaries: list[ProductSummary], run_date: str, currency: str
) -> str:
    lines = [f"PC Parts Price Report — {run_date}", "=" * 48, ""]
    for s in summaries:
        lines.append(s.name)
        if s.lowest is None:
            lines.append("  No price found from any source.")
        else:
            best_store = s.best.store if s.best else "?"
            lines.append(f"  Lowest: {_money(s.lowest, currency)} @ {best_store}")
            if s.quantity > 1:
                total = s.lowest * s.quantity
                lines.append(
                    f"  Total for {s.quantity}: {_money(total, currency)}"
                )
            lines.append(f"  Change: {_delta_text(s, currency)}")
            lines.append(f"  All-time low: {_money(s.atl, currency)}")
            if s.target is not None:
                lines.append(f"  Target: {_money(s.target, currency)}")
            if s.is_new_low:
                lines.append("  *** NEW ALL-TIME LOW ***")
            if s.below_target:
                lines.append("  *** AT/BELOW TARGET ***")
        for r in s.rows:
            value = _money(r.price, currency) if r.price is not None else f"({r.error})"
            lines.append(f"    - {r.store}: {value}")
        lines.append("")
    return "\n".join(lines)


def _alerts_banner(summaries: list[ProductSummary]) -> str:
    alerts = []
    for s in summaries:
        if s.is_new_low:
            alerts.append(f"{html.escape(s.name)}: new all-time low")
        if s.below_target:
            alerts.append(f"{html.escape(s.name)}: at/below target")
    if not alerts:
        return ""
    items = "".join(f"<li>{a}</li>" for a in alerts)
    return (
        '<div style="background:#fff4e5;border:1px solid #ffb74d;border-radius:8px;'
        'padding:12px 16px;margin-bottom:20px;">'
        '<strong style="color:#e65100;">Alerts</strong>'
        f'<ul style="margin:6px 0 0 18px;padding:0;">{items}</ul></div>'
    )


def render_html(
    summaries: list[ProductSummary], run_date: str, currency: str
) -> str:
    cards = []
    for s in summaries:
        rows_html = []
        for r in s.rows:
            if r.price is not None:
                value = (
                    f'<a href="{html.escape(r.url)}" style="color:#1a73e8;'
                    f'text-decoration:none;">{_money(r.price, currency)}</a>'
                )
            else:
                value = f'<span style="color:#999;">{html.escape(r.error or "—")}</span>'
            rows_html.append(
                f'<tr><td style="padding:4px 8px;">{html.escape(r.store)}</td>'
                f'<td style="padding:4px 8px;text-align:right;">{value}</td></tr>'
            )

        if s.lowest is None:
            headline = '<span style="color:#999;">No price found</span>'
            meta = ""
        else:
            best_store = html.escape(s.best.store if s.best else "?")
            color = "#0b8043" if (s.is_new_low or s.below_target) else "#202124"
            headline = (
                f'<span style="font-size:24px;font-weight:700;color:{color};">'
                f"{_money(s.lowest, currency)}</span>"
                f'<span style="color:#5f6368;font-size:13px;"> @ {best_store}</span>'
            )
            if s.quantity > 1:
                headline += (
                    f'<div style="color:#5f6368;font-size:13px;">'
                    f"×{s.quantity} = {_money(s.lowest * s.quantity, currency)} total</div>"
                )
            badges = ""
            if s.is_new_low:
                badges += _badge("NEW LOW", "#0b8043")
            if s.below_target:
                badges += _badge("BELOW TARGET", "#1a73e8")
            target_txt = (
                f" · target {_money(s.target, currency)}" if s.target is not None else ""
            )
            meta = (
                f'<div style="color:#5f6368;font-size:13px;margin-top:6px;">'
                f"{html.escape(_delta_text(s, currency))} · "
                f"all-time low {_money(s.atl, currency)}{target_txt}</div>{badges}"
            )

        cards.append(
            '<div style="border:1px solid #e0e0e0;border-radius:10px;padding:16px;'
            'margin-bottom:16px;">'
            f'<div style="font-size:15px;font-weight:600;color:#202124;'
            f'margin-bottom:8px;">{html.escape(s.name)}</div>'
            f"{headline}{meta}"
            '<table style="width:100%;border-collapse:collapse;margin-top:12px;'
            'font-size:13px;border-top:1px solid #eee;">'
            f"{''.join(rows_html)}</table></div>"
        )

    return (
        '<div style="font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;'
        'max-width:640px;margin:0 auto;color:#202124;">'
        f'<h2 style="margin:0 0 4px;">PC Parts Price Report</h2>'
        f'<div style="color:#5f6368;font-size:13px;margin-bottom:20px;">{run_date}</div>'
        f"{_alerts_banner(summaries)}"
        f"{''.join(cards)}"
        '<div style="color:#9aa0a6;font-size:11px;margin-top:24px;">'
        "Generated by pricetracker. Prices scraped from configured sources; "
        "verify before purchasing.</div></div>"
    )


def _badge(text: str, color: str) -> str:
    return (
        f'<span style="display:inline-block;background:{color};color:#fff;'
        f"font-size:11px;font-weight:600;padding:2px 8px;border-radius:10px;"
        f'margin-top:8px;margin-right:6px;">{text}</span>'
    )
