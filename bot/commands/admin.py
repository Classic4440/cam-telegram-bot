"""Admin commands."""
from __future__ import annotations

import logging
import re

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from bot.formatting import code_block, safe_reply
from bot.registry import register
from bot.commands.moderation import request_bulk_delete

logger = logging.getLogger(__name__)
_NATURAL_DELETE_RE = re.compile(
    r"^\s*(?:(?:please\s+)?(?:can|could|would)\s+you\s+|"
    r"i\s+(?:want|need)\s+you\s+to\s+|(?:please\s+)?)(?:please\s+)?"
    r"(?:delete|remove)\b(?=.*\b(?:message|post|this|that|it|last|previous)\b)",
    re.IGNORECASE,
)


_ADMIN_PERMISSIONS = (
    ("can_manage_chat", "Manage chat"),
    ("can_delete_messages", "Delete messages"),
    ("can_manage_video_chats", "Manage video chats"),
    ("can_restrict_members", "Restrict members"),
    ("can_promote_members", "Promote members"),
    ("can_change_info", "Change group info"),
    ("can_invite_users", "Invite users"),
    ("can_post_messages", "Post messages"),
    ("can_edit_messages", "Edit messages"),
    ("can_pin_messages", "Pin messages"),
    ("can_manage_topics", "Manage topics"),
    ("can_post_stories", "Post stories"),
    ("can_edit_stories", "Edit stories"),
    ("can_delete_stories", "Delete stories"),
    ("can_manage_direct_messages", "Manage direct messages"),
)


def is_admin(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Check if user is admin."""
    state = context.bot_data.get("state")
    settings = getattr(state, "settings", None)
    return settings is not None and user_id in settings.admin_ids


@register("myrights")
async def cmd_myrights(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Check the bot's current status and permissions in this group."""
    chat = update.effective_chat
    if chat is None or chat.type not in {"group", "supergroup"}:
        await safe_reply(update, "Use /myrights in a group or supergroup to check my permissions.")
        return

    try:
        member = await context.bot.get_chat_member(
            chat_id=chat.id,
            user_id=context.bot.id,
        )
    except TelegramError:
        logger.exception("Could not check bot permissions in chat %s", chat.id)
        await safe_reply(update, "I couldn't verify my permissions in this group. Please try again.")
        return

    if member.status in {"administrator", "creator"}:
        if member.status == "creator":
            response = "✅ I am the group owner/creator and have all administrator permissions."
        else:
            permissions = [
                label
                for attribute, label in _ADMIN_PERMISSIONS
                if getattr(member, attribute, False)
            ]
            response = "✅ I am an administrator."
            response += "\n\nPermissions:\n" + (
                "\n".join(f"• {permission}" for permission in permissions)
                if permissions
                else "No administrator permissions are enabled."
            )
    else:
        response = f"ℹ️ I am not an administrator in this group (status: {member.status})."

    await safe_reply(update, response)


@register("admin")
async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admin panel."""
    user = update.effective_user
    if user is None or not is_admin(user.id, context):
        await safe_reply(update, "❌ Admin only")
        return

    response = """👨‍💼 **Admin Panel**

/stats - Show statistics
/reload - Reload content
/users - List active users
/cache - Show cache stats
"""
    await safe_reply(update, response)


@register("delete")
async def cmd_delete(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Delete a replied-to message or request a confirmed bulk delete with /delete 5."""
    message = update.message
    chat = update.effective_chat
    if message is None or chat is None or chat.type not in {"group", "supergroup"}:
        await safe_reply(update, "Message deletion is available in groups and supergroups only.")
        return

    if context.args:
        await request_bulk_delete(update, context, context.args)
        return

    if message.reply_to_message is not None:
        await _delete_replied_message(update, context)
        return

    await safe_reply(
        update,
        "Choose a target by replying with /delete, or remove recent messages with /delete 5. "
        "Bulk deletion always shows a confirmation first.",
    )


def is_natural_delete_request(text: str) -> bool:
    """Recognize explicit natural-language requests to delete a message."""
    return _NATURAL_DELETE_RE.search(text) is not None


async def handle_natural_delete_request(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.message
    chat = update.effective_chat
    if message is None:
        return
    if message.reply_to_message is None:
        count_match = re.search(r"\b(?:last|previous)\s+(\d+)\s+(?:messages?|posts?)?\b", message.text or "", re.IGNORECASE)
        if count_match and chat is not None and chat.type in {"group", "supergroup"}:
            await request_bulk_delete(update, context, [count_match.group(1)])
            return
        if chat is not None and chat.type in {"group", "supergroup"}:
            response = (
                "Reply to a message and ask me to delete it, or say “delete the last 5 messages”. "
                "For bulk deletion I will show a confirmation first."
            )
        else:
            response = "I can only delete messages in groups, and only when the required permissions are available."
        await safe_reply(update, response)
        return

    await _delete_replied_message(update, context)


async def _delete_replied_message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    message = update.message
    chat = update.effective_chat
    user = update.effective_user
    if message is None or message.reply_to_message is None or chat is None:
        return
    if user is None:
        await safe_reply(update, "I couldn't verify your group permissions.")
        return
    if chat.type not in {"group", "supergroup"}:
        await safe_reply(update, "I can only delete messages in groups.")
        return

    try:
        requesting_member = await context.bot.get_chat_member(chat.id, user.id)
    except TelegramError:
        logger.exception("Could not verify requesting user's /delete permissions in chat %s", chat.id)
        await safe_reply(update, "I couldn't verify the permissions needed to delete that message.")
        return

    if requesting_member.status not in {"administrator", "creator"}:
        await safe_reply(update, "Only group administrators can use /delete.")
        return

    try:
        bot_member = await context.bot.get_chat_member(chat.id, context.bot.id)
    except TelegramError:
        logger.exception("Could not verify bot's /delete permissions in chat %s", chat.id)
        await safe_reply(update, "I couldn't verify the permissions needed to delete that message.")
        return

    if bot_member.status not in {"administrator", "creator"} or (
        bot_member.status != "creator"
        and not getattr(bot_member, "can_delete_messages", False)
    ):
        await safe_reply(
            update,
            "I don't have permission to delete messages in this group. Check /myrights.",
        )
        return

    try:
        await message.reply_to_message.delete()
    except TelegramError:
        logger.exception("Could not delete replied-to message in chat %s", chat.id)
        await safe_reply(update, "I couldn't delete that message. It may be too old or no longer available.")
        return

    await safe_reply(update, "✅ Message deleted.")


@register("stats")
async def cmd_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show bot statistics."""
    try:
        state = context.bot_data.get("state")
        lib = context.bot_data.get("content_lib")

        stats = {
            "users_total": len(getattr(state, "user_stats", {})) if state else 0,
            "content_kinds": len(lib.kinds()) if lib else 0,
            "content_total": lib.total() if lib else 0,
        }

        response = f"""📊 **Bot Statistics**

Users: {stats['users_total']}
Content kinds: {stats['content_kinds']}
Total entries: {stats['content_total']}
"""
        await safe_reply(update, response)
    except Exception as e:
        logger.exception("Stats failed")
        await safe_reply(update, f"❌ Error: {e}")


@register("reload")
async def cmd_reload(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Reload content library."""
    user = update.effective_user
    if user is None or not is_admin(user.id, context):
        await safe_reply(update, "❌ Admin only")
        return

    try:
        lib = context.bot_data.get("content_lib")
        if lib:
            counts = lib.reload()
            response = f"✅ Content reloaded\n\n{code_block(str(counts))}"
        else:
            response = "❌ Content library not initialized"

        await safe_reply(update, response)
    except Exception as e:
        logger.exception("Reload failed")
        await safe_reply(update, f"❌ Error: {e}")
