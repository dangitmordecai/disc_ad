# fcagent: FC27 tip-following trading agent

Stage 1: Discord listener + tip parser. **Dry-run only**: it logs what it would buy and controls nothing.

## Setup

1. `pip install -r requirements-fcagent.txt`
2. Create a Discord bot: <https://discord.com/developers/applications> → New Application → Bot → Reset Token.
   Under **Privileged Gateway Intents**, enable **Message Content Intent**.
3. Get the tips into a channel the bot can read (pick one):
   - **Best:** a server admin invites your bot to the tip server (OAuth2 → URL Generator → scope `bot`,
     permissions *View Channels* + *Read Message History*).
   - **If the tip channels are Announcement channels:** create your own private server, invite your bot there,
     then in the tip channel click **Follow** and choose a channel in your server. Tips get copied over automatically.
   - **Fallback:** forward tips by hand into your private server's channel.
   - Never use your personal account token. That's self-botting and gets your Discord account banned.
4. Copy `.env.example` → `.env` and set `FCAGENT_DISCORD_TOKEN` (and `ANTHROPIC_API_KEY` to enable LLM fallback parsing).
5. Copy `settings.example.yaml` → `settings.yaml` and set `platform`, `tip_channel_ids`, and optionally `report_channel_id`.
   Channel IDs: Discord Settings → Advanced → Developer Mode, then right-click a channel → Copy Channel ID.

## Run

```
python -m fcagent run                       # listen; logs to data/fcagent.log + data/fcagent.db
python -m fcagent parse some_tip.txt        # test the parser on a pasted tip
python -m fcagent parse some_tip.txt --llm  # force the LLM parser (needs API key)
python -m fcagent reparse                   # re-parse every stored message (after parser changes)
python -m pytest -q                         # tests
```

## How parsing works

1. **Rules parser** handles the standard list format (platform headers, section headers, `Name <13.5k` lines,
   `HOLO`, `(risky)`, risk level, hold time, buy window, max copies). It has no cost and is deterministic.
2. **LLM fallback** (Claude, structured output) runs only when the rules parser finds no list and the message has
   a price in it.
3. **Validation** runs on both. Bad prices, sell targets that lose money after the 5% EA tax, duplicates, or
   chatter get the item dropped or the whole tip rejected, with the reason logged. Nothing gets guessed.
