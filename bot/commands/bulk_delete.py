"""Interactive, permission-checked bulk message deletion for groups.

Telegram does not expose chat history to bots. This module therefore deletes
only messages observed since this process started and retained in chat_data.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from bot.formatting import safe_reply
from bot.registry import callback, register

logger = logging.getLogger(__name__)
_TRACKED_KEY = "cam_recent_messages"
_PENDING_KEY = "cam_pending_bulk_delete"
_MAX_TRACKED = 200
_MAX_BULK = 50
_MAX_AGE = timedelta(hours=48)
_ALLOWED_COUNTS = {5, 10, 20, 50}


async def track_recent_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Remember group messages the bot can actually observe."""
    message = update.effective_message
    chat = update.effective_chat
    sender = update.effective_user
    if message is None or chat is None or sender is None:
        return
    if chat.type not in {"group", "supergroup"} or sender.is_bot:
        return
    # Commands are not moderation targets; do not add them to the queue.
    text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    if text.lstrip().startswith("/"):
        return
    records = context.chat_data.setdefault(_TRACKED_KEY, [])
    records.append({
        "message_id": message.message_id,
        "date": message.date.isoformat(),
        "sender_id": sender.id,
        "sender_name": sender.full_name[:80],
    })
    del records[:-_MAX_TRACKED]


async def _check_permissions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    chat = update.effective_chat
    user = update.effective_user
    if chat is None or chat.type not in {"group", "supergroup"}:
        await safe_reply(update, "This action is available only in groups and supergroups.")
        return False
    if user is None:
        await safe_reply(update, "I couldn't verify who requested this action.")
        return False
    try:
        requester = await context.bot.get_chat_member(chat.id, user.id)
        bot_member = await context.bot.get_chat_member(chat.id, context.bot.id)
    except TelegramError:
        logger.exception("Could not verify moderation permissions in chat %s", chat.id)
        await safe_reply(update, "I couldn't verify the required group permissions. Try /myrights.")
        return False
    if requester.status not in {"administrator", "creator"}:
        await safe_reply(update, "Only group administrators can delete multiple messages.")
        return False
    if bot_member.status not in {"administrator", "creator"} or (
        bot_member.status != "creator"
        and not getattr(bot_member, "can_delete_messages", False)
    ):
        await safe_reply(update, "I need administrator permission to delete messages. Check /myrights.")
        return False
    return True


def _recent_candidates(context: ContextTypes.DEFAULT_TYPE, count: int) -> list[dict]:
    now = datetime.now(timezone.utc)
    records = context.chat_data.get(_TRACKED_KEY, [])
    candidates = []
    for record in reversed(records):
        try:
            sent_at = datetime.fromisoformat(record["date"])
            if sent_at.tzinfo is None:
                sent_at = sent_at.replace(tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            continue
        if now - sent_at > _MAX_AGE or sent_at > now + timedelta(minutes=1):
            continue
        candidates.append(record)
        if len(candidates) >= min(count, _MAX_BULK):
            break
    return candidates


def _delete_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Delete last 5", callback_data="bulkdel:5"),
         InlineKeyboardButton("Last 10", callback_data="bulkdel:10")],
        [InlineKeyboardButton("Last 20", callback_data="bulkdel:20"),
         InlineKeyboardButton("Last 50", callback_data="bulkdel:50")],
        [InlineKeyboardButton("Cancel", callback_data="bulkdel:cancel")],
    ])


async def _start_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    if message.reply_to_message is not None:
        await _delete_replied(update, context)
        return
    args = getattr(context, "args", None) or []
    if args:
        try:
            count = int(args[0])
        except (TypeError, ValueError):
            count = 0
        if count not in _ALLOWED_COUNTS:
            await safe_reply(update, "Choose a supported count: /delete 5, /delete 10, /delete 20 or /delete 50.")
            return
        await _prepare_bulk(update, context, count)
        return
    await safe_reply(
        update,
        "Choose how many recently observed messages to remove. I will show a preview and ask for confirmation.",
        reply_markup=_delete_menu(),
    )


@register("delete")
async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Open the interactive message deletion menu or delete a selected recent count."""
    await _start_delete(update, context)


@register("purge")
async def cmd_purge(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Open the bulk cleanup menu for recently observed messages."""
    await _start_delete(update, context)


@register("clear")
async def cmd_clear(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Explain and offer supported recent-message cleanup."""
    await safe_reply(
        update,
        "Telegram does not let bots erase an entire group's chat history. I can remove up to 50 "
        "recent messages that I have observed and that Telegram still allows me to delete. "
        "Choose a recent-message cleanup below.",
        reply_markup=_delete_menu(),
    )


async def _delete_replied(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    chat = update.effective_chat
    if message is None or message.reply_to_message is None or chat is None:
        return
    if not await _check_permissions(update, context):
        return
    try:
        await message.reply_to_message.delete()
    except TelegramError:
        logger.exception("Could not delete replied-to message in chat %s", chat.id)
        await safe_reply(update, "I couldn't delete that message. Telegram may consider it too old or unavailable.")
        return
    await safe_reply(update, "Message deleted.")


async def _prepare_bulk(update: Update, context: ContextTypes.DEFAULT_TYPE, count: int) -> None:
    if not await _check_permissions(update, context):
        return
    candidates = _recent_candidates(context, count)
    if not candidates:
        await safe_reply(
            update,
            "I have no eligible tracked messages yet. I can only track messages I receive after this version starts; "
            "privacy settings may also limit what I can see.",
        )
        return
    user = update.effective_user
    chat = update.effective_chat
    context.user_data[_PENDING_KEY] = {
        "chat_id": chat.id,
        "owner_id": user.id,
        "message_ids": [item["message_id"] for item in candidates],
    }
    preview = "\n".join(
        f"• {item['sender_name']} — message #{item['message_id']}"
        for item in candidates[:10]
    )
    if len(candidates) > 10:
        preview += f"\n• …and {len(candidates) - 10} more"
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            f"Confirm delete ({len(candidates)})",
            callback_data="bulkdelconfirm:yes",
        )],
        [InlineKeyboardButton("Cancel", callback_data="bulkdelconfirm:no")],
    ])
    await safe_reply(
        update,
        f"Deletion preview: {len(candidates)} eligible messages from the bot's recent-message buffer.\n\n"
        f"{preview}\n\nThis cannot be undone. Confirm to continue.",
        reply_markup=keyboard,
    )


@callback("bulkdel")
async def handle_delete_choice(update: Update, context: ContextTypes.DEFAULT_TYPE, payload: str) -> None:
    query = update.callback_query
    if query is None or query.message is None:
        return
    if payload == "cancel":
        await query.edit_message_text("Deletion cancelled.")
        return
    try:
        count = int(payload)
    except ValueError:
        await query.edit_message_text("That selection is invalid.")
        return
    if count not in _ALLOWED_COUNTS:
        await query.edit_message_text("That selection is invalid.")
        return
    if not await _check_permissions(update, context):
        await query.edit_message_text("I couldn't authorize that deletion.")
        return
    candidates = _recent_candidates(context, count)
    if not candidates:
        await query.edit_message_text("No eligible tracked messages are available.")
        return
    user = update.effective_user
    chat = update.effective_chat
    context.user_data[_PENDING_KEY] = {
        "chat_id": chat.id,
        "owner_id": user.id,
        "message_ids": [item["message_id"] for item in candidates],
    }
    preview = "\n".join(
        f"• {item['sender_name']} — message #{item['message_id']}"
        for item in candidates[:10]
    )
    if len(candidates) > 10:
        preview += f"\n• …and {len(candidates) - 10} more"
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(f"Confirm delete ({len(candidates)})", callback_data="bulkdelconfirm:yes")],
        [InlineKeyboardButton("Cancel", callback_data="bulkdelconfirm:no")],
    ])
    await query.edit_message_text(
        f"Deletion preview: {len(candidates)} eligible tracked messages.\n\n{preview}\n\n"
        "This cannot be undone. Confirm to continue.",
        reply_markup=keyboard,
    )


@callback("bulkdelconfirm")
async def handle_delete_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE, payload: str) -> None:
    query = update.callback_query
    user = update.effective_user
    chat = update.effective_chat
    pending = context.user_data.get(_PENDING_KEY)
    if payload != "yes":
        context.user_data.pop(_PENDING_KEY, None)
        if query and query.message:
            await query.edit_message_text("Deletion cancelled.")
        return
    if (
        query is None or query.message is None or user is None or chat is None
        or not isinstance(pending, dict)
        or pending.get("owner_id") != user.id
        or pending.get("chat_id") != chat.id
    ):
        if query and query.message:
            await query.edit_message_text("This confirmation has expired or belongs to another user.")
        return
    if not await _check_permissions(update, context):
        context.user_data.pop(_PENDING_KEY, None)
        await query.edit_message_text("Deletion was not authorized.")
        return
    message_ids = pending.get("message_ids")
    if not isinstance(message_ids, list) or not message_ids or len(message_ids) > _MAX_BULK:
        context.user_data.pop(_PENDING_KEY, None)
        await query.edit_message_text("The deletion selection is invalid or expired.")
        return
    try:
        await context.bot.delete_messages(chat_id=chat.id, message_ids=message_ids)
    except TelegramError:
        logger.exception("Bulk deletion failed in chat %s", chat.id)
        context.user_data.pop(_PENDING_KEY, None)
        await query.edit_message_text(
            "Telegram rejected the bulk deletion. Some messages may be too old or unavailable; "
            "no success count can be guaranteed."
        )
        return
    deleted = set(message_ids)
    context.chat_data[_TRACKED_KEY] = [
        item for item in context.chat_data.get(_TRACKED_KEY, [])
        if item.get("message_id") not in deleted
    ]
    context.user_data.pop(_PENDING_KEY, None)
    await query.edit_message_text(f"Deleted {len(message_ids)} messages.")
