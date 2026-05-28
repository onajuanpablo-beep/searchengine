from __future__ import annotations

import sqlite3
from pathlib import Path

from .scraper import PriceResult

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "prices.db"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS prices (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_date    TEXT    NOT NULL,
    product_key TEXT    NOT NULL,
    store       TEXT    NOT NULL,
    url         TEXT,
    price       REAL,
    currency    TEXT,
    error       TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_prices_product_date ON prices(product_key, run_date);
"""


def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def record(
    conn: sqlite3.Connection, run_date: str, product_key: str, result: PriceResult
) -> None:
    conn.execute(
        "INSERT INTO prices(run_date, product_key, store, url, price, currency, error) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            run_date,
            product_key,
            result.store,
            result.url,
            result.price,
            result.currency,
            result.error,
        ),
    )


def previous_lowest(
    conn: sqlite3.Connection, product_key: str, before_date: str
) -> tuple[str | None, float | None]:
    """Lowest price from the most recent prior run that had any price."""
    row = conn.execute(
        "SELECT run_date, MIN(price) AS p FROM prices "
        "WHERE product_key = ? AND run_date < ? AND price IS NOT NULL "
        "GROUP BY run_date ORDER BY run_date DESC LIMIT 1",
        (product_key, before_date),
    ).fetchone()
    if row and row["p"] is not None:
        return row["run_date"], row["p"]
    return None, None


def all_time_low_before(
    conn: sqlite3.Connection, product_key: str, before_date: str
) -> float | None:
    row = conn.execute(
        "SELECT MIN(price) AS p FROM prices "
        "WHERE product_key = ? AND run_date < ? AND price IS NOT NULL",
        (product_key, before_date),
    ).fetchone()
    return row["p"] if row else None
