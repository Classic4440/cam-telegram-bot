"""Wake-word intent routing and per-chat AI presence controls."""
from __future__ import annotations

import json
import logging
import re
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from bot.registry import command, callback, command_summary
from bot.formatting import safe_reply

logger = logging.getLogger(__name__)
_WAKE_RE = re.compile(r"^\s*(?:(?:hey|yo|yoo|okay|ok|hello|hi)\s+)?cam\b[,:!\s-]*", re.I)
_MODES = ("muted", "quiet", "selective", "social")
_MODE_HELP = {
    "muted": "Cam is muted in this chat. Slash commands still work.",
    "quiet": "Cam only responds when directly addressed, mentioned or replied to.",
    "selective": "Cam responds when directly addressed and can handle clear questions about its own features.",
    "social": "Cam can occasionally join relevant questions, but stays rate-limited and ignores ordinary conversation.",
}


def strip_wake_phrase(text: str) -> tuple[str, bool]:
    match = _WAKE_RE.match(text or "")
    return (text[match.end():].strip(), True) if match else (text, False)


def has_bot_mention(message, bot_username: str | None) -> bool:
    if not bot_username:
        return False
    text = (getattr(message, "text", None) or getattr(message, "caption", None) or "").lower()
    if f"@{bot_username.lower()}" in text:
        return True
    for entity in (getattr(message, "entities", None) or getattr(message, "caption_entities", None) or []):
        if getattr(entity, "type", None) == "mention":
            offset, length = entity.offset, entity.length
            if text[offset:offset + length].lower() == f"@{bot_username.lower()}":
                return True
    return False


def group_mode(context, chat_id: int) -> str:
    all_settings = context.bot_data.get("cam_presence_by_chat", {})
    settings = all_settings.get(str(chat_id), {}) if isinstance(all_settings, dict) else {}
    if not settings:
        settings = context.chat_data.get("cam_presence", {})
    mode = settings.get("mode", "quiet") if isinstance(settings, dict) else "quiet"
    return mode if mode in _MODES else "quiet"


def is_direct_address(update: Update, context) -> tuple[bool, str]:
    message = update.effective_message
    if message is None:
        return False, ""
    raw = message.text or message.caption or ""
    clean, wake = strip_wake_phrase(raw)
    username = getattr(context.bot, "username", None)
    mention = has_bot_mention(message, username)
    replied = bool(message.reply_to_message and message.reply_to_message.from_user
                   and message.reply_to_message.from_user.id == context.bot.id)
    return wake or mention or replied, clean if wake else raw


def _mode_keyboard(chat_id: int, owner_id: int, is_channel: bool = False) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("🔇 Muted", callback_data=f"cam_mode:muted:{owner_id}:{chat_id}"),
         InlineKeyboardButton("Quiet", callback_data=f"cam_mode:quiet:{owner_id}:{chat_id}")],
        [InlineKeyboardButton("Selective", callback_data=f"cam_mode:selective:{owner_id}:{chat_id}"),
         InlineKeyboardButton("Social", callback_data=f"cam_mode:social:{owner_id}:{chat_id}")],
    ]
    if is_channel:
        rows = rows[:1]
    return InlineKeyboardMarkup(rows)


@command("cam_mode", description="Configure Cam's group or channel presence (admins only)", category="Admin")
async def cam_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat, user, message = update.effective_chat, update.effective_user, update.effective_message
    if chat is None or user is None or message is None:
        return
    target = chat
    if chat.type == "private":
        if not context.args:
            await safe_reply(update, "In a private chat, use /cam_mode @channelusername to configure a channel. In a group, use /cam_mode directly.")
            return
        try:
            target = await context.bot.get_chat(context.args[0])
        except TelegramError:
            await safe_reply(update, "I couldn't find that channel. Use its public @username or numeric chat ID.")
            return
    if target.type not in {"group", "supergroup", "channel"}:
        await safe_reply(update, "Cam presence settings are available for groups and channels.")
        return
    try:
        member = await context.bot.get_chat_member(target.id, user.id)
    except TelegramError:
        await safe_reply(update, "I couldn't verify your admin permissions in that chat. Make sure Cam is an administrator there.")
        return
    if member.status not in {"administrator", "creator"}:
        await safe_reply(update, "Only chat administrators can change Cam's conversation mode.")
        return
    current = group_mode(context, target.id)
    available_modes = ("muted", "quiet") if target.type == "channel" else _MODES
    await message.reply_text(
        f"Cam's current mode in {target.title or 'this chat'}: {current}.\n\n"
        + "\n".join(f"• {name}: {_MODE_HELP[name]}" for name in available_modes),
        reply_markup=_mode_keyboard(target.id, user.id, target.type == "channel"),
    )


@callback("cam_mode")
async def set_cam_mode(update: Update, context: ContextTypes.DEFAULT_TYPE, payload: str) -> None:
    query, user = update.callback_query, update.effective_user
    parts = payload.split(":")
    if query is None or user is None or len(parts) != 3:
        return
    mode, owner, target_text = parts
    if mode not in _MODES or not owner.isdigit() or int(owner) != user.id or not target_text.lstrip("-").isdigit():
        return
    target_chat_id = int(target_text)
    try:
        target_chat = await context.bot.get_chat(target_chat_id)
        if target_chat.type == "channel" and mode not in {"muted", "quiet"}:
            await query.answer("Channels support only Muted and Quiet modes.", show_alert=True)
            return
        member = await context.bot.get_chat_member(target_chat_id, user.id)
    except TelegramError:
        await query.answer("Could not verify your admin permissions in that chat.", show_alert=True)
        return
    if member.status not in {"administrator", "creator"}:
        await query.answer("Only that chat's administrators can change this.", show_alert=True)
        return
    settings = context.bot_data.setdefault("cam_presence_by_chat", {})
    settings[str(target_chat_id)] = {"mode": mode, "updated_by": user.id, "updated_at": time.time()}
    if update.effective_chat and update.effective_chat.id == target_chat_id:
        context.chat_data["cam_presence"] = settings[str(target_chat_id)]
    await query.edit_message_text(f"Cam mode set to {mode} for chat {target_chat_id}.\n{_MODE_HELP[mode]}")


def should_consider_group_message(update: Update, context) -> tuple[bool, str, bool]:
    """Return (consider, normalized text, explicitly addressed)."""
    message, chat = update.effective_message, update.effective_chat
    if message is None or chat is None:
        return False, "", False
    raw = message.text or message.caption or ""
    direct, normalized = is_direct_address(update, context)
    if chat.type == "private":
        return True, normalized, direct
    if chat.type not in {"group", "supergroup"}:
        return direct, normalized, direct
    mode = group_mode(context, chat.id)
    if mode == "muted":
        return False, normalized, direct
    if direct:
        return True, normalized, True
    if mode == "selective" and "?" in raw and re.search(r"\bcam\b", raw, re.I):
        return True, raw, True
    if mode == "social" and "?" in raw:
        last = float(context.chat_data.get("cam_last_social_reply", 0))
        if time.time() - last >= 180:
            return True, raw, False
    return False, raw, False


async def classify_intent(ai, text: str, commands: list[tuple[str, str]]) -> dict | None:
    """Ask the fast model for a strict action/chat/ignore decision; never execute model-generated code."""
    allowed = {name for name, _ in commands}
    catalog = "\n".join(f"{name}: {description}" for name, description in commands)
    prompt = (
        "Classify this Telegram request. Return ONLY JSON with keys intent, command, args, response. "
        "intent must be one of command, chat, clarify, ignore. command must be an exact name from this "
        "allow-list or null. args must be an array of strings. response is a short clarification or "
        "reply when appropriate. Never invent capabilities. Choose ignore for ordinary group chatter "
        "not addressed to the bot. Destructive actions must route to their existing command handler. "
        f"Allowed commands:\n{catalog}\nUser message: {text}"
    )
    try:
        raw, _ = await ai.complete([{"role": "system", "content": prompt}], tier="fast", temperature=0, max_tokens=220)
        match = re.search(r"\{.*\}", raw, re.S)
        if not match:
            return None
        data = json.loads(match.group(0))
        if not isinstance(data, dict) or data.get("intent") not in {"command", "chat", "clarify", "ignore"}:
            return None
        command_name = data.get("command")
        if data["intent"] == "command" and command_name not in allowed:
            return {"intent": "clarify", "command": None, "args": [], "response": "I can't safely map that request to an available action. What exactly should I do?"}
        args = data.get("args", [])
        if not isinstance(args, list) or any(not isinstance(item, str) for item in args):
            return None
        return {"intent": data["intent"], "command": command_name, "args": args[:30], "response": str(data.get("response") or "")[:1000]}
    except Exception:
        logger.exception("Natural-language intent classification failed")
        return None
