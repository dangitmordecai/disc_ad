"""Stage 1 'actions': describe what the agent would do. No bot control, no market calls.

Stage 2 replaces the body of plan_actions() with the decision engine.
"""
from __future__ import annotations

import logging

from .config import Settings
from .models import ParseResult, Platform
from .store import Store

log = logging.getLogger("fcagent.dryrun")


def plan_actions(result: ParseResult, settings: Settings, store: Store, tip_id: int) -> list[str]:
    lines: list[str] = []
    if not result.ok or result.tip is None:
        store.log_action(tip_id, "dry_run", "skip", {"reason": result.errors})
        return [f"SKIP tip #{tip_id}: {'; '.join(result.errors)}"]

    tip = result.tip
    mine = [i for i in tip.items if i.platform in (settings.platform, Platform.ANY)]
    copies = tip.max_copies_per_card or 1
    header = (f"tip #{tip_id} [{tip.kind.value}] '{tip.title or ''}' by {tip.author_name or '?'}: "
              f"{len(mine)}/{len(tip.items)} items for {settings.platform.value}, risk={tip.risk.value}, "
              f"window={tip.buy_window_hours or '?'}h, hold={tip.hold_days_min or '?'}-{tip.hold_days_max or '?'}d")
    lines.append(header)
    for it in mine:
        detail = {
            "player": it.player_name, "version": it.card_version, "variant": it.variant,
            "platform": it.platform.value, "max_buy": it.max_buy, "sell_target": it.sell_target,
            "copies": copies, "risky": it.risky,
        }
        store.log_action(tip_id, "dry_run", "would_watch_buy", detail)
        name = " ".join(x for x in (it.player_name, it.variant, f"({it.card_version})" if it.card_version else None) if x)
        lines.append(f"  WOULD watch-buy {name} up to {it.max_buy:,} x{copies}"
                     + (f", sell at {it.sell_target:,}" if it.sell_target else ", sell via FUT.GG price")
                     + (" [risky]" if it.risky else ""))
    for line in lines:
        log.info(line)
    return lines
