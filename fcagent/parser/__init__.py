"""Parse pipeline: rules first, LLM fallback, then validation."""
from __future__ import annotations

import re
from typing import Optional

from ..models import ParseResult
from .rules_parser import parse_rules
from .validators import validate

# Cheap pre-filter: skip the LLM for messages with no price-like token at all.
_HAS_PRICE = re.compile(r"\d+(?:\.\d+)?\s*[kKmM]\b|\d{1,3},\d{3}")


def parse_message(text: str, llm=None) -> ParseResult:
    tip, warnings = parse_rules(text)
    if tip is None:
        if llm is None or not _HAS_PRICE.search(text):
            return ParseResult(ok=False, errors=["no tip structure found"], warnings=warnings)
        tip, llm_errs = llm.parse(text)
        if tip is None:
            return ParseResult(ok=False, errors=llm_errs or ["llm could not parse"], warnings=warnings)
    result = validate(tip)
    result.warnings = warnings + result.warnings
    return result


__all__ = ["parse_message", "parse_rules", "validate"]
