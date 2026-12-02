"""CLI.

  python -m fcagent run                 # start the Discord listener (dry-run)
  python -m fcagent parse FILE [--llm]  # parse a pasted tip offline and show what it would do
  python -m fcagent reparse             # re-run the parser over every stored raw message
"""
from __future__ import annotations

import argparse
import logging
import sys

from .config import load_settings
from .dry_run import plan_actions
from .parser import parse_message
from .store import Store


def _setup_logging(path: str) -> None:
    from pathlib import Path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(path, encoding="utf-8")],
    )


def _llm(settings, force: bool = False):
    if not (settings.llm_enabled or force):
        return None
    if not settings.anthropic_key_present:
        logging.warning("ANTHROPIC_API_KEY not set: LLM fallback disabled, rules parser only")
        return None
    from .parser.llm_parser import LLMParser
    return LLMParser(model=settings.llm_model)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fcagent")
    ap.add_argument("--settings", default="settings.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    p = sub.add_parser("parse")
    p.add_argument("file")
    p.add_argument("--llm", action="store_true", help="force the LLM parser instead of rules")
    sub.add_parser("reparse")
    args = ap.parse_args(argv)

    settings = load_settings(args.settings)
    _setup_logging(settings.log_path)
    store = Store(settings.db_path)

    if args.cmd == "run":
        if not settings.discord_token:
            print("FCAGENT_DISCORD_TOKEN missing in .env", file=sys.stderr)
            return 2
        if not settings.tip_channel_ids:
            print("tip_channel_ids is empty in settings.yaml", file=sys.stderr)
            return 2
        from .listener import TipListener
        TipListener(settings, store, llm=_llm(settings)).run(settings.discord_token, log_handler=None)
        return 0

    if args.cmd == "parse":
        text = open(args.file, encoding="utf-8").read()
        if args.llm:
            llm = _llm(settings, force=True)
            if llm is None:
                return 2
            from .parser.validators import validate
            tip, errs = llm.parse(text)
            from .models import ParseResult
            result = validate(tip) if tip else ParseResult(ok=False, errors=errs)
        else:
            result = parse_message(text, _llm(settings))
        tip_id = store.save_parse(result, [])
        for w in result.warnings:
            print("warn:", w)
        for line in plan_actions(result, settings, store, tip_id):
            print(line)
        return 0 if result.ok else 1

    if args.cmd == "reparse":
        llm = _llm(settings)
        n_ok = 0
        rows = store.raw_messages()
        for row in rows:
            r = parse_message(row["content"], llm)
            n_ok += r.ok
            print(f"{row['message_id']} {row['author_name']}: ok={r.ok} items={len(r.tip.items) if r.tip else 0} "
                  f"{'; '.join(r.errors)}")
        print(f"{n_ok}/{len(rows)} parsed OK")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
