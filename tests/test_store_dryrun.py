from datetime import datetime, timezone
from pathlib import Path

from fcagent.config import Settings
from fcagent.dry_run import plan_actions
from fcagent.models import Platform
from fcagent.parser import parse_message
from fcagent.store import Store

FIX = Path(__file__).parent / "fixtures" / "investment_rerelease.txt"


def test_dry_run_filters_platform_and_logs(tmp_path):
    store = Store(tmp_path / "t.db")
    store.save_raw(1, 10, 99, "tipster", datetime.now(timezone.utc), FIX.read_text())
    r = parse_message(FIX.read_text())
    tip_id = store.save_parse(r, [1], 10, 99, "tipster")

    lines = plan_actions(r, Settings(platform=Platform.PC), store, tip_id)
    assert "28/49 items for pc" in lines[0]
    assert any("Fellaini" in ln and "200,000" in ln and "x2" in ln for ln in lines)

    n_actions = store.conn.execute("SELECT COUNT(*) FROM actions WHERE action='would_watch_buy'").fetchone()[0]
    n_items = store.conn.execute("SELECT COUNT(*) FROM tip_items WHERE tip_id=?", (tip_id,)).fetchone()[0]
    assert (n_actions, n_items) == (28, 49)


def test_rejected_tip_logged_as_skip(tmp_path):
    store = Store(tmp_path / "t.db")
    r = parse_message("gm")
    tip_id = store.save_parse(r, [2])
    lines = plan_actions(r, Settings(), store, tip_id)
    assert lines[0].startswith("SKIP")
    assert store.conn.execute("SELECT action FROM actions").fetchone()[0] == "skip"


def test_raw_message_edit_upserts(tmp_path):
    store = Store(tmp_path / "t.db")
    now = datetime.now(timezone.utc)
    store.save_raw(1, 10, 99, "a", now, "v1")
    store.save_raw(1, 10, 99, "a", now, "v2", edited_at=now)
    rows = store.raw_messages()
    assert len(rows) == 1 and rows[0]["content"] == "v2"
