from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DEFAULT_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


@dataclass
class Source:
    store: str
    url: str


@dataclass
class Product:
    key: str
    name: str
    quantity: int = 1
    target_price: float | None = None
    sources: list[Source] = field(default_factory=list)


@dataclass
class Settings:
    currency: str = "USD"
    request_timeout: int = 20
    request_delay: float = 2.5
    user_agent: str = DEFAULT_UA
    use_browser_fallback: bool = True
    browser_wait_ms: int = 3500
    browser_timeout_ms: int = 30000


@dataclass
class Config:
    settings: Settings
    products: list[Product]


@dataclass
class EmailConfig:
    user: str
    app_password: str
    to: list[str]
    cc: list[str]

    @property
    def is_configured(self) -> bool:
        return bool(self.user and self.app_password and self.to)


def load_config(path: Path | None = None) -> Config:
    path = path or ROOT / "config.yaml"
    raw = yaml.safe_load(path.read_text()) or {}
    s = raw.get("settings") or {}
    settings = Settings(
        currency=s.get("currency", "USD"),
        request_timeout=int(s.get("request_timeout", 20)),
        request_delay=float(s.get("request_delay", 2.5)),
        user_agent=s.get("user_agent") or DEFAULT_UA,
        use_browser_fallback=bool(s.get("use_browser_fallback", True)),
        browser_wait_ms=int(s.get("browser_wait_ms", 3500)),
        browser_timeout_ms=int(s.get("browser_timeout_ms", 30000)),
    )
    products: list[Product] = []
    for p in raw.get("products") or []:
        sources = [
            Source(store=src["store"], url=src.get("url", ""))
            for src in (p.get("sources") or [])
        ]
        products.append(
            Product(
                key=p["key"],
                name=p["name"],
                quantity=int(p.get("quantity", 1)),
                target_price=p.get("target_price"),
                sources=sources,
            )
        )
    return Config(settings=settings, products=products)


def _split(value: str) -> list[str]:
    return [a.strip() for a in value.split(",") if a.strip()]


def load_email_config() -> EmailConfig:
    return EmailConfig(
        user=os.environ.get("GMAIL_USER", "").strip(),
        app_password=os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip(),
        to=_split(os.environ.get("EMAIL_TO", "onajuanpablo@gmail.com")),
        cc=_split(os.environ.get("EMAIL_CC", "")),
    )
