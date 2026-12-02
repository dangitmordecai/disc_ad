"""Deterministic parser for the list-style tips the server posts.

Handles the format seen so far:

    🎮 **__CONSOLE__**          <- platform header
    **TOTW**                    <- section (card version)
    Nmecha <13.5k               <- item: name, '<' max buy
    Kika <46.5k (risky)         <- item with note
    Mora HOLO <18k              <- variant tag

Plus tip-level metadata from the prose (risk, hold time, buy window, max copies).
Anything it can't place goes into warnings; the LLM parser is the fallback when
this finds no items at all.
"""
from __future__ import annotations

import re
from typing import Optional

from ..models import Platform, RiskLevel, Tip, TipItem, TipKind
from .prices import parse_price

_MD = re.compile(r"[*_~`|>]+")
_EMOJI = re.compile(r"[^\w\s<>/().,+\-!?:&'%#]", re.UNICODE)

# "Name <13.5k", "Name < 13,500", "Name -> 13.5k", "Name max 13.5k", "Name 12-13.5k"
_ITEM_RE = re.compile(
    r"^(?P<name>[A-Za-zÀ-ÿ'.\- ]{2,60}?)\s*"
    r"(?:<|≤|<=|->|=>|:|-|max|under|below)?\s*"
    r"(?P<range_lo>\d+(?:\.\d+)?\s*[kKmM]?\s*[-–]\s*)?"
    r"(?P<price>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<suffix>[kKmM])?"
    r"\s*(?P<rest>.*)$"
)
_REST_OK = re.compile(
    r"^(?:\([^)]*\))?\s*(?:(?:sell|->|target)\s*:?\s*\d+(?:\.\d+)?\s*[kKmM]?)?\s*(?:\([^)]*\))?\s*[!.]*$", re.I)
_LEADING_VERBS = {"buy", "sell", "grab", "snipe", "get", "list", "bid", "maybe", "if", "and", "or"}
_FILLER = {"at", "for", "around", "about", "if", "maybe", "when", "you", "the", "is", "are"}
_VARIANTS = ("HOLO", "TOTS", "ICON", "HERO")
_PLATFORM_WORDS = {
    "CONSOLE": Platform.CONSOLE, "PS": Platform.CONSOLE, "PLAYSTATION": Platform.CONSOLE,
    "XBOX": Platform.CONSOLE, "PC": Platform.PC,
}
_RISK_RE = re.compile(r"\b(low|medium|med|high)[\s-]*risk", re.I)
_HOLD_RE = re.compile(r"hold(?:\s+time)?(?:\s+is)?\s*(?:of\s*)?(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*d", re.I)
_HOLD_FEW_RE = re.compile(r"hold(?:\s+time)?\s+is\s+a\s+few\s+days", re.I)
_WINDOW_RE = re.compile(r"(\d+)\s*(?:hr|hrs|hour|hours|h)\+?\s*to\s*buy", re.I)
_MAXCOPIES_RE = re.compile(r"max\s+(\d+)(?:\s*/\s*(\d+))?\s+of\s+each", re.I)
_SNIPE_HINT = re.compile(r"\b(snipe|sniping|filter|bid|chem\s*style|rarity)\b", re.I)
_INVEST_HINT = re.compile(r"\b(buy\s*list|invest|hold|re-?release|we\s+buy)\b", re.I)


def _clean(line: str) -> str:
    line = _MD.sub("", line)
    line = _EMOJI.sub(" ", line)
    return re.sub(r"\s+", " ", line).strip()


def _platform_of(clean: str) -> Optional[Platform]:
    word = clean.upper().strip(" :-")
    return _PLATFORM_WORDS.get(word)


def _is_bold_header(raw: str, clean: str) -> bool:
    s = raw.strip()
    return s.startswith("**") and not re.search(r"\d", clean) and 1 <= len(clean) <= 40


def _split_variant(name: str) -> tuple[str, Optional[str]]:
    parts = name.split()
    variant = None
    kept = []
    for p in parts:
        if p.upper() in _VARIANTS and variant is None:
            variant = p.upper()
        else:
            kept.append(p)
    return " ".join(kept).strip(), variant


def _money(num: str, suffix: Optional[str]) -> Optional[int]:
    return parse_price(num + (suffix or ""))


def parse_item_line(clean: str) -> Optional[TipItem]:
    if not re.search(r"\d", clean):
        return None
    m = _ITEM_RE.match(clean)
    if not m:
        return None
    name = m.group("name").strip(" -:")
    if len(name) < 2 or name.lower() in {"max", "buy", "sell", "price"}:
        return None
    max_buy = _money(m.group("price"), m.group("suffix"))
    if max_buy is None:
        return None
    min_buy = None
    if m.group("range_lo"):
        lo = m.group("range_lo").rstrip(" -–")
        # "12-13.5k": suffix of the upper bound applies to the lower if missing
        if not re.search(r"[kKmM]$", lo) and m.group("suffix"):
            lo += m.group("suffix")
        min_buy = parse_price(lo)
    rest = (m.group("rest") or "").strip()
    if not _REST_OK.match(rest):
        return None  # trailing prose -> not a clean list line; leave it to the LLM
    if name.split()[0].lower() in _LEADING_VERBS or any(w in _FILLER for w in name.lower().split()):
        return None
    risky = "risk" in rest.lower()
    sell_target = None
    sm = re.search(r"(?:sell|->|target)\s*:?\s*(\d+(?:\.\d+)?\s*[kKmM]?)", rest, re.I)
    if sm:
        sell_target = parse_price(sm.group(1))
    base, variant = _split_variant(name)
    if not base:
        return None
    note = rest.strip("() ") or None
    return TipItem(
        player_name=base, variant=variant, max_buy=max_buy, min_buy=min_buy,
        sell_target=sell_target, risky=risky, note=note,
    )


def _guess_kind(text: str, n_items: int) -> TipKind:
    if n_items == 0:
        return TipKind.OTHER
    if _SNIPE_HINT.search(text) and not _INVEST_HINT.search(text):
        return TipKind.SNIPE_FILTER
    return TipKind.INVESTMENT


def parse_rules(text: str) -> tuple[Optional[Tip], list[str]]:
    """Returns (tip or None, warnings). None means 'no list structure found'."""
    warnings: list[str] = []
    platform = Platform.ANY
    section: Optional[str] = None
    title: Optional[str] = None
    items: list[TipItem] = []
    notes: list[str] = []

    for raw in text.splitlines():
        if not raw.strip():
            continue
        clean = _clean(raw)
        if not clean:
            continue

        plat = _platform_of(clean)
        if plat is not None:
            platform, section = plat, None
            continue

        if clean.lstrip().startswith("-") and not re.search(r"<\s*\d", clean):
            notes.append(clean.lstrip("- ").strip())
            continue

        if _is_bold_header(raw, clean):
            if title is None and not items:
                title = clean
            section = clean.upper()
            continue

        # Long prose lines are metadata, not items
        if len(clean) > 80 or clean.count(" ") > 8:
            notes.append(clean)
            continue

        item = parse_item_line(clean)
        if item is not None:
            item.platform = platform
            item.card_version = section
            items.append(item)
        else:
            warnings.append(f"unparsed line: {clean!r}")

    if not items:
        return None, warnings

    full = text
    tip = Tip(kind=_guess_kind(full, len(items)), title=title, items=items, notes=notes, parser="rules")

    rm = _RISK_RE.search(full)
    if rm:
        tip.risk = {"low": RiskLevel.LOW, "medium": RiskLevel.MEDIUM, "med": RiskLevel.MEDIUM,
                    "high": RiskLevel.HIGH}[rm.group(1).lower()]
    hm = _HOLD_RE.search(full)
    if hm:
        tip.hold_days_min, tip.hold_days_max = float(hm.group(1)), float(hm.group(2))
    elif _HOLD_FEW_RE.search(full):
        tip.hold_days_min, tip.hold_days_max = 2.0, 5.0
    wm = _WINDOW_RE.search(full)
    if wm:
        tip.buy_window_hours = float(wm.group(1))
    cm = _MAXCOPIES_RE.search(full)
    if cm:
        tip.max_copies_per_card = int(cm.group(2) or cm.group(1))
    return tip, warnings
