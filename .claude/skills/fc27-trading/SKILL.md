---
name: fc27-trading
description: EA Sports FC 27 Ultimate Team trading and transfer-market knowledge, the user's tipster Discord, and the FUTSnipingBot sniping bot. Use for anything about FC27 card prices, promos, investing, sniping filters, tip interpretation, the fcagent decision rules, or controlling FUTSnipingBot.
---

# FC27 trading knowledge

This skill is the knowledge base for the user's FC27 Ultimate Team trading and for the `fcagent/` project in this repo.
Facts here came from the user or from documents they supplied. They override general knowledge, which may be out of date for FC27.

## How to use it
1. Read the reference file(s) that match the question. Read only what you need:
   - `reference/market-basics.md`: tax, price steps, market rhythm, how prices move
   - `reference/trading-methods.md`: the playbook (sniping margins, buy windows, OOP, EVOs, MM, icons...)
   - `reference/promos-and-calendar.md`: promos, content drops, card types (TOTW, RTTK, Future Stars...)
   - `reference/tipsters.md`: the tip server, tip formats, what each tipster's signals mean
   - `reference/futsnipingbot.md`: how the sniping bot works and how it's controlled
   - `reference/risk-and-limits.md`: ban-risk rules and the user's coin and search limits
   - `reference/sources.md`: links the user trusts, with what each is good for
2. Check `inbox/` for raw material that hasn't been sorted into reference files yet.
3. If something isn't covered, say so and ask the user. Don't fill gaps with guesses about FC27 specifics such as prices, promo dates or card names.

## Maintaining it
When the user gives new info (pasted text, docs, screenshots, links):
- Put the gist into the right `reference/` file as short factual bullets, with the date and where it came from.
- Keep the original raw file in `inbox/` (or move it to `inbox/processed/` once summarized).
- When new info contradicts an old line, update the old line rather than adding a conflicting one, and note the date.
- Keep each reference file under ~300 lines. Split by topic if one grows past that.
