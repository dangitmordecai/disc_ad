"""SQLite log of every raw message, parse result, and (dry-run) intended action.

Raw messages are kept verbatim so Stage 2 can re-parse and backtest them.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import ParseResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_messages (
    message_id   INTEGER PRIMARY KEY,
    channel_id   INTEGER NOT NULL,
    author_id    INTEGER,
    author_name  TEXT,
    posted_at    TEXT NOT NULL,
    edited_at    TEXT,
    content      TEXT NOT NULL,
    received_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tips (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    message_ids  TEXT NOT NULL,          -- JSON list
    channel_id   INTEGER,
    author_id    INTEGER,
    author_name  TEXT,
    posted_at    TEXT,
    parsed_at    TEXT NOT NULL,
    ok           INTEGER NOT NULL,
    kind         TEXT,
    parser       TEXT,
    errors       TEXT,                   -- JSON list
    warnings     TEXT,                   -- JSON list
    tip_json     TEXT                    -- full Tip model
);
CREATE TABLE IF NOT EXISTS tip_items (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tip_id       INTEGER NOT NULL REFERENCES tips(id),
    player_name  TEXT NOT NULL,
    card_version TEXT,
    variant      TEXT,
    platform     TEXT,
    max_buy      INTEGER,
    min_buy      INTEGER,
    sell_target  INTEGER,
    risky        INTEGER
);
CREATE TABLE IF NOT EXISTS actions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tip_id       INTEGER REFERENCES tips(id),
    created_at   TEXT NOT NULL,
    mode         TEXT NOT NULL,          -- dry_run | live
    action       TEXT NOT NULL,          -- e.g. watch_buy, skip
    detail       TEXT                    -- JSON
);
CREATE INDEX IF NOT EXISTS idx_items_player ON tip_items(player_name);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def save_raw(self, message_id: int, channel_id: int, author_id: Optional[int], author_name: Optional[str],
                 posted_at: datetime, content: str, edited_at: Optional[datetime] = None) -> None:
        self.conn.execute(
            """INSERT INTO raw_messages VALUES (?,?,?,?,?,?,?,?)
               ON CONFLICT(message_id) DO UPDATE SET content=excluded.content, edited_at=excluded.edited_at""",
            (message_id, channel_id, author_id, author_name, posted_at.isoformat(),
             edited_at.isoformat() if edited_at else None, content, _now()),
        )
        self.conn.commit()

    def save_parse(self, result: ParseResult, message_ids: list[int], channel_id: Optional[int] = None,
                   author_id: Optional[int] = None, author_name: Optional[str] = None,
                   posted_at: Optional[datetime] = None) -> int:
        tip = result.tip
        cur = self.conn.execute(
            """INSERT INTO tips (message_ids, channel_id, author_id, author_name, posted_at, parsed_at,
                                 ok, kind, parser, errors, warnings, tip_json)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (json.dumps(message_ids), channel_id, author_id, author_name,
             posted_at.isoformat() if posted_at else None, _now(), int(result.ok),
             tip.kind.value if tip else None, tip.parser if tip else None,
             json.dumps(result.errors), json.dumps(result.warnings),
             tip.model_dump_json() if tip else None),
        )
        tip_id = cur.lastrowid
        if tip and result.ok:
            self.conn.executemany(
                """INSERT INTO tip_items (tip_id, player_name, card_version, variant, platform,
                                          max_buy, min_buy, sell_target, risky) VALUES (?,?,?,?,?,?,?,?,?)""",
                [(tip_id, i.player_name, i.card_version, i.variant, i.platform.value,
                  i.max_buy, i.min_buy, i.sell_target, int(i.risky)) for i in tip.items],
            )
        self.conn.commit()
        return tip_id

    def log_action(self, tip_id: Optional[int], mode: str, action: str, detail: dict) -> None:
        self.conn.execute(
            "INSERT INTO actions (tip_id, created_at, mode, action, detail) VALUES (?,?,?,?,?)",
            (tip_id, _now(), mode, action, json.dumps(detail)),
        )
        self.conn.commit()

    def raw_messages(self):
        return self.conn.execute("SELECT * FROM raw_messages ORDER BY posted_at").fetchall()
