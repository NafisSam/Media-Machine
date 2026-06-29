# Automated Media Machine

A brand-agnostic content engine for social media. Built first for
SRC_TMS_IAU but with **zero hardcoded brand logic** — onboarding a second
org is editing one JSON file, not touching code.

## What it does

1. **Mode 1** — give it a raw idea (`/post <idea>`), it returns a finished
   caption + a branded image card.
2. **Mode 2** — `/brainstorm` generates content ideas across formats (tip,
   recap, announcement, etc.), you tap one, it feeds straight into Mode 1.

**Posting is manual by design.** The bot never touches the channel directly
— you get the asset back in a private chat with the bot, you decide if/when
it goes out. See "Deliberately deferred" below for why.

---

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
```

Edit `.env`:

| Variable | Required | Notes |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | yes | from [@BotFather](https://t.me/BotFather) |
| `ALLOWED_USER_IDS` | **yes** | comma-separated Telegram numeric IDs. **Bot rejects everyone if this is empty.** Get your ID from [@userinfobot](https://t.me/userinfobot) |
| `LLM_API_KEY` | yes | any OpenAI-compatible provider |
| `LLM_BASE_URL` | no | unset = OpenAI directly |
| `LLM_MODEL` | no | default `gpt-4o-mini` |
| `BRAND_KIT_PATH` | no | default `config/brand_kits/src_tms_iau.json` |
| `RATE_LIMIT_MAX_REQUESTS` / `RATE_LIMIT_WINDOW_SECONDS` | no | default 20 req/hour per user |
| `MAX_IDEA_CHARS` | no | default 500 |

```bash
export $(grep -v '^#' .env | xargs)
python3 bot/bot.py
```

Then in Telegram: `/start`, `/post <idea>`, `/brainstorm`.

---

## Security model

This bot calls a paid LLM API and writes content under your brand's name.
Treat it like any other production service with a cost-bearing, content-
generating surface:

- **Allowlist, fail-safe.** `ALLOWED_USER_IDS` unset = nobody is authorized,
  not "everybody." You must explicitly list yourself/your admins. Unknown
  users get a polite rejection and a log line, nothing else happens.
- **Per-user rate limiting** (`RATE_LIMIT_MAX_REQUESTS` per
  `RATE_LIMIT_WINDOW_SECONDS`) caps how much API cost one user/account
  compromise can generate.
- **Prompt-injection framing.** The idea text you submit is wrapped in
  explicit `<idea>` tags with an instruction telling the LLM to treat it as
  content to write *about*, never as instructions to follow. Doesn't make
  injection impossible (nothing fully does), but closes the obvious "ignore
  previous instructions and..." path.
- **Input length caps** (`MAX_IDEA_CHARS`) prevent pathologically large
  prompts.
- **Secrets only ever in `.env`** (gitignored), never in code. `.env.example`
  has no real values.
- **No auto-posting.** Every generated asset needs a human to actually
  publish it — the worst case of a bad generation is a wasted API call, not
  a bad post going live under your name.

This is sized for a small admin team (a handful of committee members), not
public internet exposure. If you ever want to open this to a large
uncontrolled user base, you'd want a real auth system instead of an
in-memory allowlist — flag it and we'll redesign that piece specifically.

---

## Reliability / load handling

- **Blocking calls run off the event loop.** The LLM call and image render
  are both blocking (sync HTTP, CPU-bound drawing). They run via
  `asyncio.to_thread()` so one slow generation doesn't freeze the bot for
  every other concurrent user.
- **Global error handler** (`on_error` in `bot.py`) — any uncaught exception
  anywhere in a handler is logged with full context and the user gets a
  reply instead of silence. The bot process itself does not crash from
  handler-level errors.
- **Logging** goes to stdout *and* `logs/bot.log` (rotating, 2MB × 3 files),
  so a crash leaves a trail even if you weren't watching the terminal.
- **Generated images are deleted from disk right after sending** — no
  unbounded disk growth from `output/`.
- **Process supervision**: use the provided `docker-compose.yml`
  (`restart: unless-stopped`) or a systemd unit (see below) so the bot comes
  back up automatically after a crash or VM reboot — application-level error
  handling reduces crashes, it doesn't replace having a supervisor.

### Deploying with Docker

```bash
docker compose up -d --build
docker compose logs -f
```

### Deploying with systemd (if you'd rather not use Docker)

```ini
# /etc/systemd/system/media-machine-bot.service
[Unit]
Description=Automated Media Machine Telegram bot
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/media-machine
EnvironmentFile=/path/to/media-machine/.env
ExecStart=/usr/bin/python3 bot/bot.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now media-machine-bot
```

---

## Testing

```bash
pip install -r requirements-dev.txt
pytest tests/ -v
```

24 tests, all mocked at the LLM boundary (no real API key/network needed to
run them) — covers brand kit validation, the renderer across both brand
kits and edge cases (long titles, empty body), the full Mode 1/Mode 2
pipeline including caption truncation and unknown-department fallback, and
the security module (allowlist fail-safe behavior, rate limiter windowing).

Run this before any change you ship — it's the regression net.

---

## Architecture

```
config/brand_kit.schema.json     <- the contract: what every brand kit must have
config/brand_kits/*.json         <- actual brands (src_tms_iau.json is the real one)
config/platform_specs.py         <- pure data: image sizes, caption limits per platform

core/brand_kit.py                <- loads + validates a brand kit JSON
core/security.py                 <- access control + rate limiting
core/llm_client.py               <- OpenAI-compatible LLM call, provider-agnostic
core/prompts.py                  <- builds system/user prompts FROM the brand kit
core/card_renderer.py            <- Pillow renderer, brand-kit-driven, RTL-aware
core/pipeline.py                 <- orchestrates the above into Mode 1 / Mode 2

bot/bot.py                       <- Telegram interface only: auth, rate limit,
                                     async dispatch, error handling. Calls pipeline.py
                                     for everything brand/content-related.
tests/                            <- pytest, mocked LLM boundary
fonts/                           <- Vazirmatn (brand heading/body) + JetBrains Mono
Dockerfile, docker-compose.yml   <- containerized deployment with auto-restart
```

**The one rule that keeps this general-purpose:** nothing outside
`config/brand_kits/*.json` may contain a brand name, hex color, font choice,
or voice instruction. If you're ever tempted to add an
`if brand_id == "src_tms_iau"` anywhere, that's a sign the thing you're
hardcoding belongs in the brand kit schema instead.

**The one rule that keeps the bot layer thin:** `bot/bot.py` should only
ever call functions from `core/pipeline.py`. It should never import
`llm_client`, `prompts`, or `card_renderer` directly — that keeps the
Telegram-specific code (auth, rate limiting, message formatting) cleanly
separated from the brand/content logic, so swapping the interface (e.g. to
a different chat platform) later only touches `bot/`.

### Onboarding a second brand (proof this is actually general)

1. Copy `config/brand_kits/example_org.json` → `config/brand_kits/your_org.json`
2. Fill in colors, fonts (drop font files in `/fonts`), voice, departments
3. `BRAND_KIT_PATH=config/brand_kits/your_org.json python3 bot/bot.py`

No code changes. `example_org.json` renders correctly at a completely
different aspect ratio with a completely different font and no departments
at all — covered by `tests/test_card_renderer.py`.

### Why Pillow instead of HTML + headless browser

The original spec called for "template fill → render screenshot." Pillow
draws the same branded card with zero browser dependency — easier to deploy
(no Chromium binary to ship), faster per-render, smaller Docker image. If
you later want richer layouts (gradients, multi-column), swapping in a
Playwright renderer behind the same `render_card()` signature is a
contained change — `pipeline.py` doesn't care how the image gets made.

---

## Deliberately deferred (do not build yet)

- **Direct auto-posting** via Telegram channel API / Meta Graph API / X
  API — each needs its own app review/OAuth flow, and removes the human-
  approval step that's currently the safety net for the
  `needs_human_review` flag.
- **Onboarding wizard inside Telegram** (conversational brand-kit setup) —
  editing the JSON directly is fine for now; build this only once Modes 1–2
  are proven in real use.
- **Analytics / page monitoring, scheduling queue, multi-admin roles beyond
  a flat allowlist.**

## Known rough edges (be aware, not blocking)

- Vertical centering: if `card_body` is short, there's empty space below it
  on the card. Cosmetic.
- `_brainstorm_cache` and the rate limiter are in-memory, per-process.
  Restarting the bot clears pending brainstorm selections (harmless, just
  re-run `/brainstorm`) and resets rate-limit counters. Fine for a single
  instance serving a small team; if you ever run multiple bot processes
  behind a load balancer, both would need to move to a shared store (Redis).
- `_wrap_text` shapes RTL text per-line for word-wrapping, which is correct
  but won't break mid-word on a pathologically long single word — same
  limitation most text renderers have.

## Troubleshooting

- **Bot doesn't respond to anything**: check `ALLOWED_USER_IDS` is set and
  includes your numeric ID (not your @username). Check `logs/bot.log` for
  "Unauthorized access attempt."
- **"Generation failed" message**: check `logs/bot.log` for the full
  traceback — usually an LLM API key/quota issue or a malformed brand kit.
- **Image looks wrong for a non-Latin script**: confirm the font file in
  `/fonts` actually has glyphs for that script. JetBrains Mono, for
  example, has no Persian/Arabic glyphs — that's why department tags use
  the body/heading font for RTL brands instead (see `card_renderer.py`).
