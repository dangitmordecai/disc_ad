"""LLM fallback parser (Claude, structured outputs).

Used only when the rules parser finds no list structure. The model fills a
fixed schema; the result still goes through validators.validate(), so a
confident-sounding but wrong extraction gets rejected rather than acted on.
"""
from __future__ import annotations

import logging
from typing import Optional

from pydantic import BaseModel, Field

from ..models import Platform, RiskLevel, Tip, TipItem, TipKind

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """You extract EA FC Ultimate Team trading tips from Discord messages into a fixed schema.

Rules:
- Only extract what the message states. Never invent prices, players or sell targets.
- Prices are in coins: "13.5k" = 13500, "1.2m" = 1200000.
- "<13.5k" or "under 13.5k" means max_buy = 13500.
- If a message has separate console and PC sections, emit one item per card per platform.
- If the message is chatter, a question, a result brag, or otherwise not a buy/sell/filter instruction, set kind = "other" and leave items empty.
- kind = "snipe_filter" for sniping-bot filter suggestions; "investment" for buy-and-hold lists; "update" for follow-ups such as "sell X now" or "list updated".
- If you are unsure about a card's price, leave that card out rather than guess."""


class _LLMItem(BaseModel):
    player_name: str
    card_version: Optional[str] = None
    variant: Optional[str] = None
    rating: Optional[int] = None
    platform: Platform = Platform.ANY
    max_buy: int
    min_buy: Optional[int] = None
    sell_target: Optional[int] = None
    risky: bool = False
    note: Optional[str] = None


class _LLMTip(BaseModel):
    kind: TipKind
    title: Optional[str] = None
    risk: RiskLevel = RiskLevel.UNKNOWN
    hold_days_min: Optional[float] = None
    hold_days_max: Optional[float] = None
    buy_window_hours: Optional[float] = None
    max_copies_per_card: Optional[int] = None
    items: list[_LLMItem] = Field(default_factory=list)


class LLMParser:
    def __init__(self, client=None, model: str = DEFAULT_MODEL):
        if client is None:
            import anthropic
            client = anthropic.Anthropic()
        self.client = client
        self.model = model

    def parse(self, text: str) -> tuple[Optional[Tip], list[str]]:
        import anthropic

        try:
            resp = self.client.beta.messages.parse(
                model=self.model,
                max_tokens=8000,
                system=SYSTEM_PROMPT,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "low"},
                output_format=_LLMTip,
                messages=[{"role": "user", "content": f"<message>\n{text}\n</message>"}],
            )
        except anthropic.APIStatusError as e:
            return None, [f"llm api error {e.status_code}: {e.message}"]
        except anthropic.APIConnectionError as e:
            return None, [f"llm connection error: {e}"]

        if resp.stop_reason == "refusal":
            return None, ["llm refused"]
        if resp.stop_reason == "max_tokens":
            return None, ["llm output truncated"]
        parsed = resp.parsed_output
        if parsed is None:
            return None, ["llm returned no structured output"]

        tip = Tip(
            **parsed.model_dump(exclude={"items"}),
            items=[TipItem(**i.model_dump()) for i in parsed.items],
            parser="llm",
        )
        return tip, []
