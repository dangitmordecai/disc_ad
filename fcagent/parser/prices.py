"""Coin price parsing: '13.5k', '<13.5K', '210k', '1.2m', '214,000', '214 000'."""
from __future__ import annotations

import re
from typing import Optional

# Hard sanity bounds for any FUT card price.
MIN_PRICE = 150
MAX_PRICE = 15_000_000

_PRICE_RE = re.compile(r"(\d{1,3}(?:[ ,]\d{3})+|\d+(?:\.\d+)?)\s*([kKmM])?(?![a-zA-Z])")


def parse_price(text: str) -> Optional[int]:
    """Parse the first price-looking token in ``text``. Returns coins or None."""
    m = _PRICE_RE.search(text)
    if not m:
        return None
    num, suffix = m.group(1), (m.group(2) or "").lower()
    if " " in num or ("," in num and "." not in num):
        value = float(num.replace(",", "").replace(" ", ""))
    else:
        value = float(num)
    if suffix == "k":
        value *= 1_000
    elif suffix == "m":
        value *= 1_000_000
    return int(round(value))


def in_sane_range(coins: int) -> bool:
    return MIN_PRICE <= coins <= MAX_PRICE


def ea_tax_net(sell_price: int) -> int:
    """Coins received after EA's 5% transfer tax."""
    return int(sell_price * 0.95)


def round_to_ea_step(coins: int) -> int:
    """Round down to a valid EA transfer-market price step."""
    if coins < 1_000:
        step = 50
    elif coins < 10_000:
        step = 100
    elif coins < 50_000:
        step = 250
    elif coins < 100_000:
        step = 500
    else:
        step = 1_000
    return coins - (coins % step)
