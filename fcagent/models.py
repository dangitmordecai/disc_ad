"""Structured tip data. Everything downstream (decision engine, controller) consumes these."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class Platform(str, Enum):
    CONSOLE = "console"
    PC = "pc"
    ANY = "any"  # tip does not split by platform


class TipKind(str, Enum):
    INVESTMENT = "investment"      # buy list, hold for days
    SNIPE_FILTER = "snipe_filter"  # filter suggestion for the sniping bot (1pm EST drops)
    UPDATE = "update"              # "sell X now", "list updated", etc.
    OTHER = "other"                # chatter, not actionable


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNKNOWN = "unknown"


class TipItem(BaseModel):
    """One card in a tip."""
    player_name: str = Field(description="Player name exactly as written, minus version tags like HOLO")
    card_version: Optional[str] = Field(None, description="Promo/section, e.g. TOTW, RTTK, FUTURE STARS/DFG")
    variant: Optional[str] = Field(None, description="Sub-variant such as HOLO, if stated")
    rating: Optional[int] = Field(None, description="Card OVR rating if stated")
    platform: Platform = Platform.ANY
    max_buy: int = Field(description="Max price to pay, in coins")
    min_buy: Optional[int] = Field(None, description="Lower bound if a range was given")
    sell_target: Optional[int] = Field(None, description="Target sell price in coins, if stated")
    risky: bool = Field(False, description="Tip flags this specific card as risky")
    note: Optional[str] = None


class Tip(BaseModel):
    """A whole parsed message (or a merged burst of messages from one author)."""
    kind: TipKind
    title: Optional[str] = None
    risk: RiskLevel = RiskLevel.UNKNOWN
    hold_days_min: Optional[float] = None
    hold_days_max: Optional[float] = None
    buy_window_hours: Optional[float] = None
    max_copies_per_card: Optional[int] = None
    items: list[TipItem] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    # provenance (filled in by the listener, not the parser)
    source_message_ids: list[int] = Field(default_factory=list)
    channel_id: Optional[int] = None
    author_id: Optional[int] = None
    author_name: Optional[str] = None
    posted_at: Optional[datetime] = None
    parser: Optional[str] = None  # "rules" | "llm"


class ParseResult(BaseModel):
    ok: bool
    tip: Optional[Tip] = None
    errors: list[str] = Field(default_factory=list)    # fatal: tip rejected
    warnings: list[str] = Field(default_factory=list)  # item-level drops, oddities
