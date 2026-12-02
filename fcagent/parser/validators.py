"""Validation: reject bad tips instead of guessing.

Item-level problems drop that item (warning). If nothing valid remains, the
whole tip is rejected (error).
"""
from __future__ import annotations

from ..models import ParseResult, Tip, TipKind
from .prices import ea_tax_net, in_sane_range

MAX_ITEMS_PER_TIP = 80


def validate(tip: Tip) -> ParseResult:
    errors: list[str] = []
    warnings: list[str] = []

    if tip.kind == TipKind.OTHER:
        return ParseResult(ok=False, tip=tip, errors=["not an actionable tip"])

    if len(tip.items) > MAX_ITEMS_PER_TIP:
        errors.append(f"{len(tip.items)} items exceeds limit {MAX_ITEMS_PER_TIP}; refusing to guess")
        return ParseResult(ok=False, tip=tip, errors=errors)

    kept = []
    seen = set()
    for it in tip.items:
        label = f"{it.player_name} [{it.platform.value}/{it.card_version or '-'}]"
        if not it.player_name or not any(c.isalpha() for c in it.player_name):
            warnings.append(f"dropped {label}: no player name")
            continue
        if not in_sane_range(it.max_buy):
            warnings.append(f"dropped {label}: max_buy {it.max_buy} outside sane range")
            continue
        if it.min_buy is not None and it.min_buy > it.max_buy:
            warnings.append(f"dropped {label}: min_buy {it.min_buy} > max_buy {it.max_buy}")
            continue
        if it.sell_target is not None:
            if not in_sane_range(it.sell_target):
                warnings.append(f"dropped {label}: sell_target {it.sell_target} outside sane range")
                continue
            if ea_tax_net(it.sell_target) <= it.max_buy:
                warnings.append(f"dropped {label}: sell {it.sell_target} after 5% tax "
                                f"({ea_tax_net(it.sell_target)}) is not above buy {it.max_buy}")
                continue
        key = (it.player_name.lower(), it.variant, it.card_version, it.platform)
        if key in seen:
            warnings.append(f"dropped duplicate {label}")
            continue
        seen.add(key)
        kept.append(it)

    tip.items = kept
    if not kept:
        errors.append("no valid items after validation")
    if tip.max_copies_per_card is not None and not (1 <= tip.max_copies_per_card <= 20):
        warnings.append(f"ignoring odd max_copies_per_card={tip.max_copies_per_card}")
        tip.max_copies_per_card = None

    return ParseResult(ok=not errors, tip=tip, errors=errors, warnings=warnings)
