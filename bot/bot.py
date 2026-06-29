"""
Telegram bot wrapper around core.pipeline. Posting to the channel is manual
by design: the bot sends you caption+image privately, you forward/post it
yourself.

Security model (see core/security.py):
  - ALLOWED_USER_IDS allowlist, fail-safe (unset = nobody allowed)
  - per-user rate limiting
  - idea text is length-capped and framed against prompt injection
  - one uncaught exception in a handler never takes the whole bot down

Run:
    cp .env.example .env   # fill in real values
    export $(grep -v '^#' .env | xargs)
    python3 bot/bot.py

See README.md for the full env var reference and deployment notes.
"""

import asyncio
import logging
import logging.handlers
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction
from telegram.error import TelegramError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from core.brand_kit import load_brand_kit
from core import pipeline
from core.security import is_authorized, build_default_rate_limiter

# --- logging: stdout + rotating file, so a crash leaves a trail ---
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(
            "logs/bot.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8"
        ),
    ],
)
logger = logging.getLogger(__name__)

BRAND_KIT_PATH = os.environ.get(
    "BRAND_KIT_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "brand_kits", "src_tms_iau.json"),
)
PLATFORM_ID = os.environ.get("PLATFORM_ID", "telegram")
MAX_IDEA_CHARS = int(os.environ.get("MAX_IDEA_CHARS", "500"))

BRAND_KIT = load_brand_kit(BRAND_KIT_PATH)
RATE_LIMITER = build_default_rate_limiter()

# In-memory store of the last brainstorm batch per chat. Fine for a single
# process serving a small admin team; restarting the bot clears it (user
# just re-runs /brainstorm, harmless).
_brainstorm_cache: dict = {}


def _require_auth(handler):
    """Decorator: reject + log unauthorized users before doing any work."""

    async def wrapped(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not user or not is_authorized(user.id):
            logger.warning(f"Unauthorized access attempt from user_id={getattr(user, 'id', None)}")
            if update.effective_message:
                await update.effective_message.reply_text(
                    "You're not authorized to use this bot. Contact the admin to be added."
                )
            return
        return await handler(update, context)

    return wrapped


def _require_rate_limit(handler):
    """Decorator: enforce per-user rate limit after auth passes."""

    async def wrapped(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if not RATE_LIMITER.allow(user_id):
            wait_s = RATE_LIMITER.seconds_until_next_slot(user_id)
            await update.effective_message.reply_text(
                f"Rate limit hit. Try again in ~{wait_s // 60} min."
            )
            return
        return await handler(update, context)

    return wrapped


@_require_auth
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = BRAND_KIT.get("name_local") or BRAND_KIT["name"]
    text = (
        f"Connected to brand: {name}\n\n"
        "Commands:\n"
        "/post <idea> — turn a raw idea into a caption + branded image\n"
        "/brainstorm — get a few content ideas to pick from\n"
        "/setup — how to onboard a different brand\n\n"
        "Nothing is posted automatically. You'll get the caption and image back here, "
        "review it, then forward it to the channel yourself."
    )
    await update.message.reply_text(text)


@_require_auth
async def setup_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "To onboard a different brand: copy config/brand_kits/example_org.json, "
        "fill in your colors/fonts/voice/departments, point BRAND_KIT_PATH at the new file, "
        "and restart the bot. No code changes needed.\n\n"
        f"Currently active brand kit: {BRAND_KIT_PATH}"
    )
    await update.message.reply_text(text)


@_require_auth
@_require_rate_limit
async def post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    idea = " ".join(context.args).strip()
    if not idea:
        await update.message.reply_text("Usage: /post <your idea, in a sentence or two>")
        return
    if len(idea) > MAX_IDEA_CHARS:
        await update.message.reply_text(
            f"That's {len(idea)} chars, max is {MAX_IDEA_CHARS}. Trim it down."
        )
        return
    await _run_mode1(update, context, idea)


async def _run_mode1(update: Update, context: ContextTypes.DEFAULT_TYPE, idea: str, department_hint: str = None):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.UPLOAD_PHOTO)

    try:
        # mode1_generate_post does a blocking LLM call + CPU-bound image render.
        # Running it directly would stall the whole bot's event loop for every
        # other concurrent user while one post generates. to_thread() keeps
        # the bot responsive under concurrent load.
        result = await asyncio.to_thread(
            pipeline.mode1_generate_post,
            brand_kit=BRAND_KIT,
            platform_id=PLATFORM_ID,
            idea=idea,
            department_hint=department_hint,
        )
    except Exception:
        logger.exception(f"Mode 1 generation failed for idea={idea!r}")
        await context.bot.send_message(
            chat_id=chat_id, text="Generation failed. The error's been logged — try again in a bit."
        )
        return

    caption = result["caption"]
    if result["needs_human_review"]:
        caption = f"⚠️ NEEDS REVIEW before posting: {result['review_note']}\n\n{caption}"

    try:
        with open(result["image_path"], "rb") as f:
            await context.bot.send_photo(chat_id=chat_id, photo=f, caption=caption)
    except TelegramError as e:
        logger.exception("Failed to send generated photo")
        await context.bot.send_message(chat_id=chat_id, text=f"Generated, but failed to send: {e}")
    finally:
        # generated images aren't needed after delivery; clean up disk
        try:
            os.remove(result["image_path"])
        except OSError:
            pass


@_require_auth
@_require_rate_limit
async def brainstorm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    n = 5
    if context.args and context.args[0].isdigit():
        n = max(1, min(int(context.args[0]), 10))

    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action=ChatAction.TYPING)

    try:
        ideas = await asyncio.to_thread(pipeline.mode2_brainstorm, BRAND_KIT, n)
    except Exception:
        logger.exception("Brainstorm failed")
        await update.message.reply_text("Brainstorm failed. The error's been logged — try again.")
        return

    if not ideas:
        await update.message.reply_text("Got an empty idea list back, try again.")
        return

    _brainstorm_cache[chat_id] = ideas

    buttons = [
        [InlineKeyboardButton(f"{i+1}. {idea['format']}", callback_data=f"bs:{i}")]
        for i, idea in enumerate(ideas)
    ]
    lines = [f"{i+1}. [{idea['format']}] {idea['idea']}" for i, idea in enumerate(ideas)]
    text = "Pick one to turn into a post:\n\n" + "\n".join(lines)
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(buttons))


async def brainstorm_pick(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = query.from_user
    if not user or not is_authorized(user.id):
        await query.answer("Not authorized.", show_alert=True)
        return
    await query.answer()

    chat_id = query.message.chat_id
    ideas = _brainstorm_cache.get(chat_id)
    if not ideas:
        await query.edit_message_text("This idea list expired, run /brainstorm again.")
        return

    idx = int(query.data.split(":")[1])
    if idx >= len(ideas):
        await query.edit_message_text("Invalid selection, run /brainstorm again.")
        return

    chosen = ideas[idx]
    try:
        await query.edit_message_text(f"Generating: {chosen['idea']}")
    except TelegramError:
        pass  # message too old to edit, harmless -- we still generate below
    await _run_mode1(update, context, chosen["idea"], department_hint=chosen.get("department_id"))


@_require_auth
async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Unknown command. Try /start to see what I can do.")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    """
    Global safety net so one bad update can't take the whole process down
    silently. Logs full context and gives the user a reply instead of
    nothing happening.
    """
    logger.error("Unhandled exception while processing update", exc_info=context.error)
    try:
        if isinstance(update, Update) and update.effective_message:
            await update.effective_message.reply_text(
                "Something went wrong on my end. The error's been logged."
            )
    except Exception:
        pass  # never let the error handler itself raise


def _start_health_check_server():
    """
    Hugging Face Spaces (Docker SDK) needs something listening on a port to
    mark the Space as 'Running' -- this bot has no HTTP API of its own (it's
    long-polling Telegram), so this is purely a health-check stub. Harmless
    on any other host; just an extra background thread.
    """
    port = int(os.environ.get("PORT", "7860"))

    class _Health(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *args):
            pass  # don't spam the real log with health-check hits

    server = HTTPServer(("0.0.0.0", port), _Health)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info(f"Health check server listening on port {port}")


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN env var is not set.")

    _start_health_check_server()

    from core.security import ALLOWED_USER_IDS
    if not ALLOWED_USER_IDS:
        logger.warning(
            "Starting with an EMPTY ALLOWED_USER_IDS -- every command will be rejected "
            "until you set it. This is intentional (fail-safe), not a bug."
        )

    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("setup", setup_info))
    app.add_handler(CommandHandler("post", post))
    app.add_handler(CommandHandler("brainstorm", brainstorm))
    app.add_handler(CallbackQueryHandler(brainstorm_pick, pattern=r"^bs:\d+$"))
    app.add_handler(MessageHandler(filters.COMMAND, unknown))
    app.add_error_handler(on_error)

    logger.info(f"Bot starting. Brand kit: {BRAND_KIT_PATH}. Allowed users: {len(ALLOWED_USER_IDS)}")
    app.run_polling()


if __name__ == "__main__":
    main()
