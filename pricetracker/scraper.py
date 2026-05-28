from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

from .config import Settings, Source

_NUM_RE = re.compile(r"\d+(?:\.\d+)?")

# Last-resort CSS selectors per retailer when JSON-LD / OG meta are absent.
SITE_SELECTORS: dict[str, list[str]] = {
    "amazon.": [
        "#corePriceDisplay_desktop_feature_div span.a-price span.a-offscreen",
        "#corePrice_feature_div span.a-price span.a-offscreen",
        "span.a-price span.a-offscreen",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
    ],
    "newegg.": [
        ".product-buy-box .price-current",
        ".price-current",
    ],
    "bhphotovideo.": ['[data-selenium="pricingPrice"]'],
    "bestbuy.": [
        '[data-testid="customer-price"]',
        ".priceView-customer-price span",
    ],
    "microcenter.": ["#pricing", "span[itemprop='price']"],
    "store.minisforum.": [".price__current .money", ".price-item--regular", ".money"],
    "minisforum.": [".price__current .money", ".price-item--regular", ".money"],
}


# When rendering with a headless browser, wait for one of these selectors so the
# JS-populated price is in the DOM before we read it.
WAIT_SELECTORS: dict[str, str] = {
    "minisforum.": ".price__current, .price-item--regular, [class*=price]",
    "newegg.": ".price-current, .product-price .price-current",
    "bestbuy.": '[data-testid="customer-price"], .priceView-customer-price',
    "microcenter.": "#pricing, [itemprop='price']",
}


@dataclass
class PriceResult:
    store: str
    url: str
    price: float | None
    currency: str | None = None
    error: str | None = None


def _to_float(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    m = _NUM_RE.search(str(value).replace(",", ""))
    return float(m.group()) if m else None


def _iter_jsonld(soup: BeautifulSoup):
    for tag in soup.find_all("script", type="application/ld+json"):
        text = tag.string or tag.get_text()
        if not text:
            continue
        try:
            yield json.loads(text)
        except (ValueError, TypeError):
            continue


def _find_offers(node) -> list[tuple[float, str | None]]:
    """Recursively collect (price, currency) from Offer/AggregateOffer nodes."""
    found: list[tuple[float, str | None]] = []
    if isinstance(node, dict):
        types = node.get("@type")
        types = types if isinstance(types, list) else [types]
        if any(t in ("Offer", "AggregateOffer") for t in types if t):
            raw = node.get("price") or node.get("lowPrice") or node.get("highPrice")
            price = _to_float(raw)
            if price is not None:
                found.append((price, node.get("priceCurrency")))
        for value in node.values():
            found.extend(_find_offers(value))
    elif isinstance(node, list):
        for value in node:
            found.extend(_find_offers(value))
    return found


def _meta_price(soup: BeautifulSoup) -> tuple[float | None, str | None]:
    for prop in ("product:price:amount", "og:price:amount"):
        tag = soup.find("meta", attrs={"property": prop}) or soup.find(
            "meta", attrs={"itemprop": "price"}
        )
        price = _to_float(tag.get("content")) if tag else None
        if price is not None:
            cur_tag = soup.find(
                "meta", attrs={"property": "product:price:currency"}
            ) or soup.find("meta", attrs={"property": "og:price:currency"})
            return price, (cur_tag.get("content") if cur_tag else None)
    return None, None


def _site_price(soup: BeautifulSoup, url: str) -> float | None:
    host = urlparse(url).netloc.lower()
    for key, selectors in SITE_SELECTORS.items():
        if key in host:
            for selector in selectors:
                el = soup.select_one(selector)
                if el:
                    price = _to_float(el.get("content") or el.get_text())
                    if price is not None:
                        return price
    return None


def extract_price(html: str, url: str) -> tuple[float | None, str | None]:
    soup = BeautifulSoup(html, "lxml")

    candidates = [
        (price, cur)
        for data in _iter_jsonld(soup)
        for price, cur in _find_offers(data)
        if price > 0
    ]
    if candidates:
        return min(candidates, key=lambda c: c[0])

    price, cur = _meta_price(soup)
    if price is not None:
        return price, cur

    return _site_price(soup, url), None


def fetch(url: str, session: requests.Session, settings: Settings) -> str:
    headers = {
        "User-Agent": settings.user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
    }
    resp = session.get(url, headers=headers, timeout=settings.request_timeout)
    resp.raise_for_status()
    return resp.text


def scrape_source(
    source: Source, settings: Settings, session: requests.Session
) -> PriceResult:
    url = (source.url or "").strip()
    if not url or url.startswith("REPLACE"):
        return PriceResult(source.store, url, None, error="no URL configured")
    try:
        html = fetch(url, session, settings)
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "?"
        return PriceResult(source.store, url, None, error=f"HTTP {code}")
    except requests.RequestException as exc:
        return PriceResult(source.store, url, None, error=str(exc)[:160])

    price, currency = extract_price(html, url)
    if price is None:
        return PriceResult(source.store, url, None, error="price not found on page")
    return PriceResult(source.store, url, price, currency or settings.currency)


def _wait_selector_for(url: str) -> str | None:
    host = urlparse(url).netloc.lower()
    for key, selector in WAIT_SELECTORS.items():
        if key in host:
            return selector
    return None


def scrape_source_browser(context, source: Source, settings: Settings) -> PriceResult:
    """Render the page in a headless browser, then run the same extraction."""
    from .browser import fetch_rendered

    url = (source.url or "").strip()
    try:
        html = fetch_rendered(context, url, settings, _wait_selector_for(url))
    except Exception as exc:  # navigation/timeout/blocked
        return PriceResult(source.store, url, None, error=f"browser: {str(exc)[:140]}")

    price, currency = extract_price(html, url)
    if price is None:
        return PriceResult(source.store, url, None, error="browser: price not found")
    return PriceResult(source.store, url, price, currency or settings.currency)
