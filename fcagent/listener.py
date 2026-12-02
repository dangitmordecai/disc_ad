"""Discord listener (official bot account only; never a user token).

Watches the configured tip channels. Works with either:
  * the bot invited directly into the tip server, or
  * a private server you own that 'Follows' the tip server's announcement
    channels (messages arrive via a channel-follow webhook), or messages you
    forward into it by hand.

Messages from one author that arrive in a quick burst (Discord's 2000-char
limit splits long lists) are merged before parsing.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import discord

from .config import Settings
from .dry_run import plan_actions
from .parser import parse_message
from .store import Store

log = logging.getLogger("fcagent.listener")


@dataclass
class _Burst:
    channel_id: int
    author_id: Optional[int]
    author_name: str
    posted_at: datetime
    message_ids: list[int] = field(default_factory=list)
    parts: list[str] = field(default_factory=list)
    task: Optional[asyncio.Task] = None


def _author_key(msg: discord.Message) -> tuple[int, int]:
    # Followed-channel posts come from a webhook; key on webhook id + display name.
    ident = msg.webhook_id or msg.author.id
    return msg.channel.id, hash((ident, msg.author.display_name))


def _content(msg: discord.Message) -> str:
    text = msg.content or ""
    # Some tip bots post as embeds; include their text.
    for e in msg.embeds:
        bits = [e.title or "", e.description or ""] + [f"{f.name}\n{f.value}" for f in e.fields]
        text += "\n" + "\n".join(b for b in bits if b)
    return text.strip()


class TipListener(discord.Client):
    def __init__(self, settings: Settings, store: Store, llm=None):
        intents = discord.Intents.default()
        intents.message_content = True  # must also be enabled in the Developer Portal
        super().__init__(intents=intents)
        self.settings = settings
        self.store = store
        self.llm = llm
        self._bursts: dict[tuple[int, int], _Burst] = {}

    async def on_ready(self):
        log.info("logged in as %s; watching channels %s (mode=%s, platform=%s)", self.user,
                 self.settings.tip_channel_ids, self.settings.mode, self.settings.platform.value)
        missing = [c for c in self.settings.tip_channel_ids if self.get_channel(c) is None]
        if missing:
            log.warning("bot cannot see channels %s (not invited, or missing View Channel permission)", missing)

    def _is_tip_message(self, msg: discord.Message) -> bool:
        if msg.channel.id not in self.settings.tip_channel_ids:
            return False
        if self.user and msg.author.id == self.user.id:
            return False
        if self.settings.trusted_author_ids and msg.author.id not in self.settings.trusted_author_ids \
                and not msg.webhook_id:
            return False
        return True

    async def on_message(self, msg: discord.Message):
        if not self._is_tip_message(msg):
            return
        text = _content(msg)
        if not text:
            return
        self.store.save_raw(msg.id, msg.channel.id, msg.author.id, msg.author.display_name,
                            msg.created_at, text)
        key = _author_key(msg)
        burst = self._bursts.get(key)
        if burst is None:
            burst = _Burst(msg.channel.id, msg.author.id, msg.author.display_name, msg.created_at)
            self._bursts[key] = burst
        burst.message_ids.append(msg.id)
        burst.parts.append(text)
        if burst.task:
            burst.task.cancel()
        burst.task = asyncio.create_task(self._flush_later(key))

    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        # Tip authors update lists in place ("I will update on the whole list"). Re-parse edits.
        if not self._is_tip_message(after) or before.content == after.content:
            return
        text = _content(after)
        self.store.save_raw(after.id, after.channel.id, after.author.id, after.author.display_name,
                            after.created_at, text, edited_at=after.edited_at)
        burst = _Burst(after.channel.id, after.author.id, after.author.display_name, after.created_at,
                       [after.id], [text])
        await self._process(burst, edited=True)

    async def _flush_later(self, key):
        try:
            await asyncio.sleep(self.settings.merge_window_seconds)
        except asyncio.CancelledError:
            return
        burst = self._bursts.pop(key, None)
        if burst:
            await self._process(burst)

    async def _process(self, burst: _Burst, edited: bool = False):
        text = "\n".join(burst.parts)
        result = await asyncio.to_thread(parse_message, text, self.llm)
        if result.tip:
            result.tip.source_message_ids = burst.message_ids
            result.tip.channel_id = burst.channel_id
            result.tip.author_id = burst.author_id
            result.tip.author_name = burst.author_name
            result.tip.posted_at = burst.posted_at
        tip_id = self.store.save_parse(result, burst.message_ids, burst.channel_id, burst.author_id,
                                       burst.author_name, burst.posted_at)
        lines = plan_actions(result, self.settings, self.store, tip_id)
        if edited:
            lines[0] = "(edited) " + lines[0]
        await self._report(lines, result.ok)

    async def _report(self, lines: list[str], ok: bool):
        if not self.settings.report_channel_id:
            return
        ch = self.get_channel(self.settings.report_channel_id)
        if ch is None:
            return
        body = "\n".join(lines)
        if len(body) > 1900:
            body = body[:1850] + f"\n... ({len(lines) - 1} items total, see log)"
        prefix = "🧪 DRY RUN" if ok else "⏭️ skipped"
        await ch.send(f"{prefix}\n```\n{body}\n```")
