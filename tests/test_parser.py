from pathlib import Path
from types import SimpleNamespace

import pytest

from fcagent.models import Platform, RiskLevel, TipKind
from fcagent.parser import parse_message
from fcagent.parser.llm_parser import LLMParser, _LLMItem, _LLMTip
from fcagent.parser.prices import ea_tax_net, parse_price, round_to_ea_step
from fcagent.parser.rules_parser import parse_item_line

FIXTURES = Path(__file__).parent / "fixtures"


# ---------- prices ----------
@pytest.mark.parametrize("text,expected", [
    ("13.5k", 13_500), ("<13.5K", 13_500), ("210k", 210_000), ("1.2m", 1_200_000),
    ("214,000", 214_000), ("214 000", 214_000), ("850", 850), ("no price", None),
])
def test_parse_price(text, expected):
    assert parse_price(text) == expected


def test_tax_and_steps():
    assert ea_tax_net(214_000) == 203_300
    assert round_to_ea_step(13_620) == 13_500
    assert round_to_ea_step(123_456) == 123_000
    assert round_to_ea_step(950) == 950


# ---------- item lines ----------
def test_item_basic():
    it = parse_item_line("Nmecha <13.5k")
    assert (it.player_name, it.max_buy, it.variant, it.risky) == ("Nmecha", 13_500, None, False)


def test_item_variant_and_risky():
    it = parse_item_line("Kika <46.5k (risky)")
    assert it.max_buy == 46_500 and it.risky
    it = parse_item_line("Busseck HOLO <13.5K")
    assert (it.player_name, it.variant, it.max_buy) == ("Busseck", "HOLO", 13_500)
    it = parse_item_line("Marquinhos Holo <25k")
    assert (it.player_name, it.variant) == ("Marquinhos", "HOLO")


def test_item_multiword_and_range():
    it = parse_item_line("Lauren James <29k")
    assert it.player_name == "Lauren James"
    it = parse_item_line("Dos Santos 70-77k")
    assert (it.min_buy, it.max_buy) == (70_000, 77_000)


def test_item_with_sell():
    it = parse_item_line("Salah <14k sell 19k")
    assert it.sell_target == 19_000


# ---------- full real tip ----------
@pytest.fixture
def rerelease():
    return parse_message((FIXTURES / "investment_rerelease.txt").read_text())


def test_real_tip_metadata(rerelease):
    assert rerelease.ok, rerelease.errors
    tip = rerelease.tip
    assert tip.kind == TipKind.INVESTMENT
    assert tip.title == "BIG RE-RELEASE BUY LIST"
    assert tip.risk == RiskLevel.MEDIUM
    assert (tip.hold_days_min, tip.hold_days_max) == (4, 6)
    assert tip.buy_window_hours == 24
    assert tip.max_copies_per_card == 2
    assert rerelease.warnings == []


def test_real_tip_items(rerelease):
    items = rerelease.tip.items
    console = [i for i in items if i.platform == Platform.CONSOLE]
    pc = [i for i in items if i.platform == Platform.PC]
    assert len(console) == 21 and len(pc) == 28

    def find(plat, name, variant=None):
        return next(i for i in items if i.platform == plat and i.player_name == name and i.variant == variant)

    assert find(Platform.CONSOLE, "Fellaini").max_buy == 210_000
    assert find(Platform.PC, "Fellaini").max_buy == 200_000
    assert find(Platform.CONSOLE, "Fellaini").card_version == "HALL OF FUT"
    assert find(Platform.CONSOLE, "Marquinhos", "HOLO").max_buy == 25_000
    assert find(Platform.CONSOLE, "Marquinhos").max_buy == 14_500
    assert find(Platform.PC, "Kika").risky
    assert find(Platform.CONSOLE, "Hasegawa").card_version == "RTTK"
    # bullet notes at the bottom must not become items
    assert not any("PREFERRED" in i.player_name.upper() for i in items)


# ---------- rejection ----------
@pytest.mark.parametrize("text", [
    "gm everyone, market looks slow today",
    "anyone know when TOTW drops?",
    "",
])
def test_chatter_rejected(text):
    r = parse_message(text)
    assert not r.ok


def test_insane_price_dropped():
    r = parse_message("**TOTW**\nNmecha <13.5k\nFakeguy <99999m")
    assert r.ok
    assert [i.player_name for i in r.tip.items] == ["Nmecha"]
    assert any("sane range" in w for w in r.warnings)


def test_unprofitable_sell_target_dropped():
    r = parse_message("**TOTW**\nSalah <14k sell 14.5k\nNmecha <13.5k")
    names = [i.player_name for i in r.tip.items]
    assert names == ["Nmecha"]
    assert any("tax" in w for w in r.warnings)


def test_all_items_invalid_rejects_tip():
    r = parse_message("**TOTW**\nFakeguy <99999m")
    assert not r.ok and "no valid items" in r.errors[0]


# ---------- LLM fallback (no network: fake client) ----------
class _FakeMessages:
    def __init__(self, parsed, stop_reason="end_turn"):
        self.parsed, self.stop_reason, self.calls = parsed, stop_reason, []

    def parse(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=self.parsed)


def _fake_client(parsed, stop_reason="end_turn"):
    msgs = _FakeMessages(parsed, stop_reason)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def test_llm_fallback_used_when_rules_find_nothing():
    parsed = _LLMTip(kind=TipKind.SNIPE_FILTER, items=[
        _LLMItem(player_name="Salah", card_version="TOTW", max_buy=14_000, sell_target=19_000),
    ])
    client, msgs = _fake_client(parsed)
    r = parse_message("Snipe filter today: grab Salah totw if you see him around 14k, flip at 19k", LLMParser(client))
    assert r.ok and r.tip.parser == "llm" and r.tip.kind == TipKind.SNIPE_FILTER
    assert r.tip.items[0].sell_target == 19_000
    assert len(msgs.calls) == 1


def test_llm_not_called_without_prices():
    client, msgs = _fake_client(None)
    r = parse_message("market is crashing lol", LLMParser(client))
    assert not r.ok and msgs.calls == []


def test_llm_output_still_validated():
    parsed = _LLMTip(kind=TipKind.INVESTMENT, items=[_LLMItem(player_name="Salah", max_buy=5)])
    client, _ = _fake_client(parsed)
    r = parse_message("buy salah at 5k maybe idk", LLMParser(client))
    assert not r.ok


def test_llm_refusal_rejected():
    client, _ = _fake_client(None, stop_reason="refusal")
    r = parse_message("buy salah 14k", LLMParser(client))
    assert not r.ok and "refused" in r.errors[0]


@pytest.mark.parametrize("line", [
    "buy salah at 5k maybe idk", "buy salah 14k", "if you see Tel under 20k grab him",
    "Salah <14k but only if it dips",
])
def test_prose_lines_are_not_items(line):
    assert parse_item_line(line) is None
