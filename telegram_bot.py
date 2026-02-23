"""EX Claw Telegram Bot — run the agent from Telegram.

Usage:
  1. Create a bot via @BotFather on Telegram, get the token
  2. Set TELEGRAM_BOT_TOKEN env var or in ~/.exclaw/config.yaml
  3. Run: exclaw telegram
"""
import asyncio
import logging
import os
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, filters, ContextTypes,
)

from config.loader import load_config
from llm_providers import get_provider, LLMResponse
from auto_router import auto_route
from tools import TOOLS, TOOL_MAP, TOOL_RISK

logger = logging.getLogger("exclaw.telegram")

MAX_MSG_LEN = 4000  # Telegram max is 4096, leave room for formatting


def _get_system_prompt(persona_name: str) -> str:
    """Load system prompt + persona."""
    from exclaw_core import BASE_SYSTEM_PROMPT
    persona_dir = Path(__file__).parent / "personas"
    persona_path = persona_dir / f"{persona_name}.md"
    extra = ""
    if persona_path.exists():
        content = persona_path.read_text().strip()
        if content.startswith("---"):
            end = content.find("---", 3)
            if end != -1:
                content = content[end + 3:].strip()
        extra = "\n\n" + content
    return BASE_SYSTEM_PROMPT + extra


def _truncate(text: str, max_len: int = MAX_MSG_LEN) -> str:
    """Truncate text for Telegram message limits."""
    if len(text) <= max_len:
        return text
    return text[:max_len - 30] + "\n\n... (truncated)"


class ExClawBot:
    """Manages per-user conversation state and agent execution."""

    def __init__(self, config: dict):
        self.config = config
        self.provider = get_provider(config)
        self.sessions: dict[int, list] = {}  # user_id -> message history

    def _get_session(self, user_id: int) -> list:
        if user_id not in self.sessions:
            self.sessions[user_id] = []
        return self.sessions[user_id]

    def handle_message(self, prompt: str, user_id: int) -> list[str]:
        """Run the full agent loop for a message. Returns list of response strings."""
        messages = self._get_session(user_id)
        responses = []

        # Auto-route
        route = auto_route(prompt, provider=self.provider, explicit_persona="auto")
        persona = route["persona"]
        system_prompt = _get_system_prompt(persona)

        route_info = f"🧭 *{route['intent']}* → persona: `{persona}` (confidence: {route['confidence']})"
        responses.append(route_info)

        messages.append({"role": "user", "content": route["prompt"]})

        # Agent loop — max 5 rounds to prevent infinite loops
        for _ in range(5):
            response = self.provider.chat(system_prompt, messages, TOOLS)

            # Collect text
            for text in response.text_blocks:
                if text.strip():
                    responses.append(text.strip())

            messages.append(self.provider.build_assistant_message(response))

            if response.stop_reason == "end_turn":
                break

            if response.stop_reason == "tool_use":
                tool_outputs = []
                for tc in response.tool_calls:
                    name = tc["name"]
                    inp = tc["input"]
                    tc_id = tc["id"]
                    risk = TOOL_RISK.get(name, "read")

                    # Only auto-execute read tools on Telegram
                    if risk in ("read",):
                        try:
                            result = TOOL_MAP[name](**inp)
                        except Exception as e:
                            result = f"ERROR: {type(e).__name__}: {e}"
                        responses.append(f"🔧 `{name}` → _{_truncate(str(result), 800)}_")
                    else:
                        result = f"⚠️ Tool `{name}` ({risk}) requires manual approval. Use the CLI for write/destructive operations."
                        responses.append(result)

                    tool_outputs.append(self.provider.format_tool_result(tc_id, str(result)))

                messages.append(self.provider.build_tool_results(tool_outputs))
                continue

            break

        # Trim session history to last 20 messages
        if len(messages) > 20:
            self.sessions[user_id] = messages[-20:]

        return responses

    def clear_session(self, user_id: int):
        self.sessions.pop(user_id, None)


# --- Telegram handlers ---

bot_instance: ExClawBot = None


async def start_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    welcome = (
        "🤖 *EX Claw* — AI Software Engineering Agent\n\n"
        "Send me any task and I'll handle it:\n"
        "• `audit https://site.com for SEO`\n"
        "• `scan code for security issues`\n"
        "• `list files in the current directory`\n"
        "• `check error rates on production`\n\n"
        "Commands:\n"
        "/start — This message\n"
        "/clear — Reset conversation\n"
        "/status — Show available tools\n"
        "/persona — Show current routing info"
    )
    await update.message.reply_text(welcome, parse_mode="Markdown")


async def clear_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    bot_instance.clear_session(update.effective_user.id)
    await update.message.reply_text("🗑 Session cleared. Send a new prompt to start fresh.")


async def status_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    from tools import TOOL_STATUS
    lines = ["*EX Claw Tool Status:*\n"]
    for mod, (enabled, missing) in sorted(TOOL_STATUS.items()):
        if enabled:
            lines.append(f"✅ `{mod}`")
        else:
            lines.append(f"❌ `{mod}` — {', '.join(missing)}")
    lines.append(f"\n_{len(TOOLS)} tools loaded_")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def message_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    prompt = update.message.text.strip()

    if not prompt:
        return

    # Send "thinking" indicator
    thinking_msg = await update.message.reply_text("🧠 Thinking...")

    try:
        responses = await asyncio.to_thread(
            bot_instance.handle_message, prompt, user_id
        )

        # Delete "thinking" message (may already be gone)
        try:
            await thinking_msg.delete()
        except Exception:
            pass

        # Send responses (split long ones)
        for resp in responses:
            if not resp.strip():
                continue
            chunks = [resp[i:i + MAX_MSG_LEN] for i in range(0, len(resp), MAX_MSG_LEN)]
            for chunk in chunks:
                try:
                    await update.message.reply_text(chunk, parse_mode="Markdown")
                except Exception:
                    # Fallback without markdown if parsing fails
                    await update.message.reply_text(chunk)

    except Exception as e:
        logger.exception("Error handling message")
        try:
            await thinking_msg.edit_text(f"❌ Error: {type(e).__name__}: {str(e)[:200]}")
        except Exception:
            await update.message.reply_text(f"❌ Error: {type(e).__name__}: {str(e)[:200]}")


def run_telegram_bot(config: dict = None):
    """Start the Telegram bot."""
    global bot_instance

    config = config or load_config()
    token = config.get("telegram", {}).get("bot_token", "") or os.environ.get("TELEGRAM_BOT_TOKEN", "")

    if not token:
        print("❌ No Telegram bot token found!")
        print("   Run setup to configure your bot token:")
        print("   $ exclaw setup")
        print("\n   (You can get a token from @BotFather on Telegram)")
        return

    bot_instance = ExClawBot(config)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
    logger.info(f"Starting EX Claw Telegram bot (model: {bot_instance.provider.model})")

    app = Application.builder().token(token).connect_timeout(30).read_timeout(30).build()
    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("clear", clear_handler))
    app.add_handler(CommandHandler("status", status_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))

    print("🤖 EX Claw Telegram bot is running!")
    print(f"   Model: {bot_instance.provider.model}")
    print(f"   Tools: {len(TOOLS)} loaded")
    print("   Press Ctrl+C to stop.\n")

    app.run_polling(drop_pending_updates=True)
