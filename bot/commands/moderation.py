"""Confirmed bulk message moderation for Telegram groups.

Telegram does not expose an API for reading arbitrary chat history. The bot therefore
keeps a bounded in-memory index of messages delivered to it while it is running.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from bot.formatting import safe_reply
from bot.registry import callback, register

logger = logging.getLogger(__name__)
_MAX_BULK_DELETE = 100
_MAX_TRACKED_MESSAGES = 200
_MAX_MESSAGE_AGE_SECONDS = 48 * 60 * 60


def select_recent_message_ids(
    records: list[dict[str, Any]],
    current_message_id: int | None,
    count: int,
    now: float | None = None,
) -> list[int]:
    """Return up to count recent, tracked message IDs, excluding the invoking command."""
    current_time = time.time() if now is None else now
    eligible: list[int] = []
    for record in records:
        message_id = record.get("message_id")
        timestamp = record.get("timestamp")
        if not isinstance(message_id, int) or message_id == current_message_id:
            continue
        if not isinstance(timestamp, (int, float)):
            continue
        age = current_time - float(timestamp)
        if 0 <= age < _MAX_MESSAGE_AGE_SECONDS:
            eligible.append(message_id)
    return eligible[-count:]


def parse_delete_count(args: list[str]) -> tuple[int | None, str | None]:
    """Parse a numeric count and reject unsupported whole-chat deletion requests."""
    tokens = [str(item).strip().lower() for item in args if str(item).strip()]
    if not tokens:
        return None, "Enter how many recent messages to remove, for example: /purge 10."
    if any(token in {"all", "everything", "entire", "whole"} for token in tokens):
        return None, (
            "I can't clear the entire group history: Telegram's Bot API does not let bots "
            "fetch arbitrary past messages. Use /clear 20 to remove up to 20 recent messages "
            "that I have observed while running."
        )
    numeric = next((token for token in reversed(tokens) if token.isdigit()), None)
    if numeric is None:
        return None, "Enter a number from 1 to 100, for example: /purge 10."
    count = int(numeric)
    if not 1 <= count <= _MAX_BULK_DELETE:
        return None, "Bulk deletion supports 1 to 100 recent messages per request."
    return count, None


async def _permission_error(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str | None:
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or chat.type not in {"group", "supergroup"}:
        return "Bulk deletion is available in groups and supergroups only."
    if user is None:
        return "I couldn't verify who requested this action."
    try:
        requester = await context.bot.get_chat_member(chat.id, user.id)
        bot_member = await context.bot.get_chat_member(chat.id, context.bot.id)
    except TelegramError:
        logger.exception("Could not verify bulk-delete permissions in chat %s", chat.id)
        return "I couldn't verify the permissions needed to delete messages."
    if requester.status not in {"administrator", "creator"}:
        return "Only group administrators can request bulk deletion."
    if bot_member.status not in {"administrator", "creator"} or (
        bot_member.status != "creator"
        and not getattr(bot_member, "can_delete_messages", False)
    ):
        return "I need the Delete Messages administrator permission. Check /myrights."
    return None


async def request_bulk_delete(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    args: list[str],
) -> None:
    """Show selection presets or preview a bounded set of messages for confirmation."""
    permission_error = await _permission_error(update, context)
    if permission_error:
        await safe_reply(update, permission_error)
        return
    if not args:
        user = update.effective_user
        if user is None:
            return
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("Last 5", callback_data=f"purge:select:5:{user.id}"),
             InlineKeyboardButton("Last 10", callback_data=f"purge:select:10:{user.id}")],
            [InlineKeyboardButton("Last 20", callback_data=f"purge:select:20:{user.id}"),
             InlineKeyboardButton("Last 50", callback_data=f"purge:select:50:{user.id}")],
            [InlineKeyboardButton("Last 100", callback_data=f"purge:select:100:{user.id}")],
        ])
        await safe_reply(
            update,
            "Choose how many recently observed messages to remove. I will preview the targets before deleting anything.",
            reply_markup=keyboard,
        )
        return
    count, error = parse_delete_count(args)
    if error:
        await safe_reply(update, error)
        return

    message = update.effective_message
    chat = update.effective_chat
    user = update.effective_user
    if message is None or chat is None or user is None:
        return
    records = context.chat_data.get("recent_messages", [])
    if not isinstance(records, list):
        records = []
    selected = select_recent_message_ids(records, message.message_id, count or 1)
    if not selected:
        await safe_reply(
            update,
            "I have no eligible recent messages to delete yet. I can only select messages "
            "that Telegram has delivered to me since this bot started.",
        )
        return

    pending = context.chat_data.setdefault("pending_bulk_delete", {})
    pending[str(user.id)] = {
        "message_ids": selected,
        "created_at": time.time(),
        "chat_id": chat.id,
    }
    warning = ""
    if len(selected) < (count or 0):
        warning = f"\nI have only observed {len(selected)} eligible messages in this session."
    keyboard = InlineKeyboardMarkup(
        [[
            InlineKeyboardButton(
                f"Delete {len(selected)} messages",
                callback_data=f"purge:confirm:{user.id}",
            ),
            InlineKeyboardButton("Cancel", callback_data=f"purge:cancel:{user.id}"),
        ]]
    )
    await safe_reply(
        update,
        f"Confirm deletion of the {len(selected)} most recent tracked messages?{warning}\n"
        "This cannot be undone.",
        reply_markup=keyboard,
    )


@register("purge")
async def cmd_purge(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Preview and confirm deletion of a number of recent group messages."""
    await request_bulk_delete(update, context, list(getattr(context, "args", []) or []))


@register("clear")
async def cmd_clear(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Clear a selected number of recent tracked group messages."""
    await request_bulk_delete(update, context, list(getattr(context, "args", []) or []))


@callback("purge")
async def handle_bulk_delete_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    payload: str,
) -> None:
    """Confirm or cancel a bulk deletion owned by the requesting administrator."""
    query = update.callback_query
    user = update.effective_user
    chat = update.effective_chat
    if query is None or user is None or chat is None:
        return
    parts = payload.split(":")
    action = parts[0] if parts else ""
    if action == "select":
        if len(parts) != 3 or not parts[2].isdigit() or int(parts[2]) != user.id:
            return
        count_text = parts[1]
        if not count_text.isdigit() or not 1 <= int(count_text) <= _MAX_BULK_DELETE:
            await query.edit_message_text("That message count is not supported.")
            return
        await request_bulk_delete(update, context, [count_text])
        return
    owner_text = parts[1] if len(parts) == 2 else ""
    if not owner_text.isdigit() or int(owner_text) != user.id:
        # The central callback dispatcher has already acknowledged this callback query.
        return

    pending_by_user = context.chat_data.get("pending_bulk_delete", {})
    pending = pending_by_user.get(str(user.id)) if isinstance(pending_by_user, dict) else None
    if not isinstance(pending, dict) or pending.get("chat_id") != chat.id:
        await query.edit_message_text("This deletion request has expired.")
        return
    if time.time() - float(pending.get("created_at", 0)) > 60:
        pending_by_user.pop(str(user.id), None)
        await query.edit_message_text("This deletion request expired. Run the command again.")
        return
    if action == "cancel":
        pending_by_user.pop(str(user.id), None)
        await query.edit_message_text("Deletion cancelled.")
        return
    if action != "confirm":
        await query.edit_message_text("This deletion action is not recognized.")
        return

    permission_error = await _permission_error(update, context)
    if permission_error:
        pending_by_user.pop(str(user.id), None)
        await query.edit_message_text(permission_error)
        return

    message_ids = pending.get("message_ids", [])
    deleted = 0
    failed = 0
    for message_id in reversed(message_ids):
        try:
            await context.bot.delete_message(chat_id=chat.id, message_id=message_id)
            deleted += 1
        except TelegramError:
            failed += 1
            logger.info("Bulk delete skipped message %s in chat %s", message_id, chat.id)
    pending_by_user.pop(str(user.id), None)
    await query.edit_message_text(
        f"Bulk deletion finished: {deleted} deleted"
        + (f", {failed} could not be deleted." if failed else ".")
    )


async def track_recent_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Keep a bounded, short-lived index of messages delivered to this bot in groups."""
    message = update.effective_message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in {"group", "supergroup"}:
        return
    # Do not make slash commands (including /delete itself) eligible targets.
    text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    if text.lstrip().startswith("/"):
        return
    records = context.chat_data.setdefault("recent_messages", [])
    if records and records[-1].get("message_id") == message.message_id:
        return
    now = message.date.timestamp() if getattr(message, "date", None) else time.time()
    records.append({"message_id": message.message_id, "timestamp": now})
    cutoff = time.time() - _MAX_MESSAGE_AGE_SECONDS
    records[:] = [
        record for record in records
        if isinstance(record, dict)
        and isinstance(record.get("timestamp"), (int, float))
        and record["timestamp"] >= cutoff
    ][-_MAX_TRACKED_MESSAGES:]
