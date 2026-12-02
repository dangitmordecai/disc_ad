"""Settings: secrets from .env, everything else from settings.yaml (all optional)."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from .models import Platform


class Limits(BaseModel):
    # Search budget (your numbers). Enforced by the controller in Stage 3.
    searches_per_hour: int = 500
    searches_per_day: int = 1500
    # Coin caps. Conservative placeholders until the agent can read your balance.
    max_coins_per_trade: int = 50_000
    max_coins_per_day: int = 200_000
    max_daily_loss: int = 50_000
    max_open_exposure: int = 300_000


class Settings(BaseModel):
    mode: str = "dry_run"  # dry_run | live  (live is not wired up until Stage 3)
    platform: Platform = Platform.CONSOLE
    tip_channel_ids: list[int] = Field(default_factory=list)
    trusted_author_ids: list[int] = Field(default_factory=list)  # empty = accept any author in tip channels
    report_channel_id: Optional[int] = None
    owner_user_id: Optional[int] = None
    merge_window_seconds: float = 8.0  # merge a burst of split messages from one author
    llm_enabled: bool = True
    llm_model: str = "claude-opus-5-5"
    db_path: str = "data/fcagent.db"
    log_path: str = "data/fcagent.log"
    limits: Limits = Field(default_factory=Limits)

    # secrets (env only)
    discord_token: str = ""
    anthropic_key_present: bool = False


def load_settings(path: str | Path = "settings.yaml") -> Settings:
    load_dotenv()
    data: dict = {}
    p = Path(path)
    if p.exists():
        data = yaml.safe_load(p.read_text()) or {}
    s = Settings(**data)
    s.discord_token = os.getenv("FCAGENT_DISCORD_TOKEN", "").strip()
    s.anthropic_key_present = bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
    if s.mode != "dry_run":
        raise RuntimeError("Only mode: dry_run is supported in Stage 1.")
    return s
