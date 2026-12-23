"""Decorator-based command registry with auto-discovery.

Adding a feature = adding a function in ``bot/commands/<anything>.py``::

    @command("hello", description="Say hello", category="Fun", usage="/hello [name]")
    async def hello(update, context):
        await reply(update.effective_message, "Hello!")

The registry then (a) builds the Telegram handlers, (b) publishes the slash-command menu, (c) generates
``/help``, and (d) feeds the AI system prompt, so those four can never drift apart.

Every registered handler is wrapped with the same middleware: admin gate, token-bucket rate limit,
usage metrics, XP, and a single error boundary that turns exceptions into friendly replies.
"""
from __future__ import annotations

import importlib
import logging
import math
import pkgutil
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from telegram import BotCommand
from telegram.error import TelegramError
from telegram.ext import CallbackQueryHandler, CommandHandler

from .errors import AIUnavailable, UserError
from .formatting import reply
from .state import get_state
from .store import PersistenceFailure

logger = logging.getLogger(__name__)

Handler = Callable[..., Awaitable[None]]
_NAME = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_PRIVATE_COMMANDS = frozenset({"personal", "update", "save", "saved", "unsave"})
_COMMAND_PROMPTS = {
    "weather": "Which city or location should I check? Send the place name, for example: Kampala.",
    "translate": "Send the target language followed by the text, for example: French Good morning.",
    "image": "Describe the image you want me to generate.",
    "math": "Send the math expression to calculate, for example: sqrt(81) + 20.",
    "prime": "Send the whole number you want me to check.",
    "factor": "Send the whole number you want me to factor.",
    "chord": "Send the chord name, for example: Cmaj7.",
    "scale": "Send a root note and optional scale, for example: C major.",
    "personal": "What information should I remember? Send it here in this private chat.",
    "save": "What note should I save? Send the note text.",
    "unsave": "Which saved note ID should I delete? Send its number.",
    "logic": "Send the logic expression you want me to solve.",
    "units": "Send the conversion, for example: 10 km to mi.",
    "convert": "Send the number-base conversion, for example: 255 from 10 to 16.",
    "time": "Which city or timezone do you want the time for?",
    "search": "What should I search for?",
}

CATEGORY_ORDER = ["Core", "AI", "Fun", "Games", "Logic", "Tools", "Music", "Info", "Productivity", "Admin"]
CATEGORY_ICONS = {
    "Core": "🧭", "AI": "🧠", "Fun": "🎉", "Games": "🎮", "Logic": "🧮", "Tools": "🛠",
    "Music": "🎧", "Info": "🌍", "Productivity": "🗓", "Admin": "🔒",
}


@dataclass(slots=True)
class CommandSpec:
    name: str
    handler: Handler
    description: str
    category: str = "Core"
    usage: str = ""
    prompt: str | None = None
    private_only: bool = False
    aliases: tuple[str, ...] = ()
    admin_only: bool = False
    hidden: bool = False
    cost: float = 1.0
    xp: int = 1


REGISTRY: dict[str, CommandSpec] = {}
CALLBACKS: dict[str, Handler] = {}


def command(
    name: str,
    *,
    description: str,
    category: str = "Core",
    usage: str = "",
    prompt: str | None = None,
    private_only: bool = False,
    aliases: tuple[str, ...] = (),
    admin_only: bool = False,
    hidden: bool = False,
    cost: float = 1.0,
    xp: int = 1,
) -> Callable[[Handler], Handler]:
    names = (name, *aliases)
    for item in names:
        if not _NAME.match(item):
            raise ValueError(f"Invalid command name {item!r}")
        if item in REGISTRY or any(item in spec.aliases for spec in REGISTRY.values()):
            raise ValueError(f"Duplicate command name {item!r}")

    def decorator(func: Handler) -> Handler:
        REGISTRY[name] = CommandSpec(
            name=name, handler=func, description=description, category=category,
            usage=usage or f"/{name}", prompt=prompt or _COMMAND_PROMPTS.get(name),
            private_only=private_only or name in _PRIVATE_COMMANDS, aliases=aliases,
            admin_only=admin_only, hidden=hidden, cost=cost, xp=xp,
        )
        return func

    return decorator


def register(
    name: str, *, prompt: str | None = None, private_only: bool = False
) -> Callable[[Handler], Handler]:
    """Compatibility decorator for Phase 4 command modules."""
    def decorator(func: Handler) -> Handler:
        description = (func.__doc__ or f"Run the /{name} command").strip()
        return command(name, description=description, prompt=prompt, private_only=private_only)(func)

    return decorator


def callback(prefix: str) -> Callable[[Handler], Handler]:
    """Register an inline-keyboard handler for ``callback_data`` of the form ``"<prefix>:<payload>"``."""
    if ":" in prefix or not prefix:
        raise ValueError("callback prefix must be non-empty and contain no colon")

    def decorator(func: Handler) -> Handler:
        if prefix in CALLBACKS:
            raise ValueError(f"Duplicate callback prefix {prefix!r}")
        CALLBACKS[prefix] = func
        return func

    return decorator


def discover(package: str = "bot.commands") -> list[str]:
    """Import every module in the commands package so their decorators run."""
    pkg = importlib.import_module(package)
    loaded = []
    for module in pkgutil.iter_modules(pkg.__path__):
        if module.name.startswith("_"):
            continue
        importlib.import_module(f"{package}.{module.name}")
        loaded.append(module.name)
    return loaded


# --------------------------------------------------------------------------------------
# introspection (help text, bot menu, AI prompt)
# --------------------------------------------------------------------------------------
def visible_commands(include_admin: bool = False) -> list[CommandSpec]:
    specs = [s for s in REGISTRY.values() if not s.hidden and (include_admin or not s.admin_only)]
    order = {name: i for i, name in enumerate(CATEGORY_ORDER)}
    return sorted(specs, key=lambda s: (order.get(s.category, 99), s.name))


def command_summary(include_admin: bool = False) -> list[tuple[str, str]]:
    return [(s.name, s.description) for s in visible_commands(include_admin)]


def grouped_commands(include_admin: bool = False) -> dict[str, list[CommandSpec]]:
    groups: dict[str, list[CommandSpec]] = {}
    for spec in visible_commands(include_admin):
        groups.setdefault(spec.category, []).append(spec)
    return groups


def bot_menu() -> list[BotCommand]:
    """Telegram allows 100 menu entries of <=256 chars; we publish the non-admin visible ones."""
    return [BotCommand(s.name, s.description[:250]) for s in visible_commands()][:100]


# --------------------------------------------------------------------------------------
# middleware
# --------------------------------------------------------------------------------------
def _wrap(spec: CommandSpec) -> Handler:
    async def wrapper(update, context) -> None:
        message = update.effective_message
        user = update.effective_user
        if message is None or user is None:
            return
        state = get_state(context)
        user_data = getattr(context, "user_data", None)
        if user_data is not None:
            user_data.pop("pending_command", None)

        chat = getattr(update, "effective_chat", None)
        if spec.private_only and (chat is None or chat.type != "private"):
            await reply(message, "🔒 For privacy, use this command in a private chat with me.")
            return

        if spec.prompt and not getattr(context, "args", None):
            if user_data is not None:
                user_data["pending_command"] = {
                    "name": spec.name,
                    "chat_id": getattr(chat, "id", None),
                }
            await reply(message, spec.prompt)
            return

        if spec.admin_only and user.id not in state.settings.admin_ids:
            await reply(message, "🔒 That command is for bot admins only.")
            return

        wait = state.limiter.consume(user.id, spec.cost)
        if wait > 0:
            await reply(message, f"⏳ Easy there! Try again in {math.ceil(wait)}s.")
            return

        state.stats.commands[spec.name] += 1
        try:
            await spec.handler(update, context)
        except UserError as exc:
            await reply(message, exc.message)
        except PersistenceFailure as exc:
            state.stats.errors += 1
            logger.error("Persistence failure in /%s: %s", spec.name, exc)
            await _safe_reply(message, str(exc))
        except AIUnavailable:
            await reply(message, "🤖 The AI is busy right now. Please try again in a moment.")
        except TelegramError:
            state.stats.errors += 1
            logger.exception("Telegram error in /%s", spec.name)
            await _safe_reply(message, "⚠️ Telegram rejected that response. Please try again.")
        except Exception:  # noqa: BLE001 - last-resort error boundary
            state.stats.errors += 1
            logger.exception("Unhandled error in /%s", spec.name)
            await _safe_reply(message, "⚠️ Something went wrong on my side. Please try again.")
        else:
            state.store.add_xp(user.id, user.username or user.first_name, spec.xp)

    wrapper.__name__ = f"cmd_{spec.name}"
    return wrapper


async def _safe_reply(message, text: str) -> None:
    try:
        await reply(message, text)
    except Exception:  # noqa: BLE001
        logger.exception("Could not deliver error message")


async def dispatch_callback(update, context) -> None:
    query = update.callback_query
    if query is None:
        return
    state = None
    try:
        await query.answer()
        if query.data is None or update.effective_user is None:
            return
        state = get_state(context)
        prefix, _, payload = query.data.partition(":")
        handler = CALLBACKS.get(prefix)
        if handler is None:
            return
        if state.limiter.consume(update.effective_user.id, 0.5) > 0:
            return
        state.stats.callbacks += 1
        await handler(update, context, payload)
    except UserError as exc:
        await _answer(query, exc.message)
    except PersistenceFailure as exc:
        logger.error("Persistence failure in callback routing: %s", exc)
        if state is not None:
            state.stats.errors += 1
        try:
            await query.answer(text=str(exc)[:190], show_alert=True)
        except TelegramError:
            logger.exception("Could not show persistence error alert")
    except Exception:  # noqa: BLE001
        logger.exception("Unhandled callback routing error")
        if state is not None:
            state.stats.errors += 1
        try:
            await query.answer(text="An error occurred.", show_alert=True)
        except TelegramError:
            logger.exception("Could not show callback error alert")


async def _answer(query, text: str) -> None:
    try:
        await query.answer(text[:190], show_alert=False)
    except TelegramError:
        pass


def build_handlers() -> list:
    handlers: list = []
    for spec in REGISTRY.values():
        handlers.append(CommandHandler([spec.name, *spec.aliases], _wrap(spec)))
    handlers.append(CallbackQueryHandler(dispatch_callback))
    return handlers



async def dispatch_command(update, context, name: str, args: list[str] | None = None) -> bool:
    """Run a registered command through its normal middleware."""
    spec = REGISTRY.get(name)
    if spec is None:
        return False
    previous_args = getattr(context, "args", None)
    context.args = list(args or [])
    try:
        await _wrap(spec)(update, context)
    finally:
        context.args = previous_args
    return True


async def dispatch_pending_command(update, context, text: str) -> bool:
    """Route the next text message to the command that requested its arguments."""
    user_data = getattr(context, "user_data", None)
    pending = user_data.get("pending_command") if user_data is not None else None
    chat = getattr(update, "effective_chat", None)
    if not isinstance(pending, dict) or chat is None:
        return False
    if pending.get("chat_id") != chat.id:
        return False
    name = pending.get("name")
    if not isinstance(name, str):
        user_data.pop("pending_command", None)
        return False
    user_data.pop("pending_command", None)
    return await dispatch_command(update, context, name, args=text.split())
