"""General message handler with wake-word, intent and group-presence routing."""
from __future__ import annotations

import logging
import math
import time

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from bot.ai import trim_history
from bot.commands.games import handle_game_text
from bot.conversation import classify_intent, group_mode, should_consider_group_message
from bot.errors import AIUnavailable
from bot.formatting import markdown_to_html, reply_ai
from bot.registry import callback, command_summary, dispatch_command, dispatch_pending_command
from bot.security import sanitize_text
from bot.state import get_state
from bot.store import PersistenceFailure

logger = logging.getLogger(__name__)


def _regenerate_keyboard(user_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔄 Regenerate", callback_data=f"regen:{user_id}")]]
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle ordinary text messages; group participation is opt-in by direct address."""
    if not update.message or not update.message.text:
        return
    await handle_user_text(update, context, update.message.text)


async def handle_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Channels are silent unless the published post explicitly addresses Cam."""
    message = update.channel_post
    if message is None or not message.text:
        return
    from bot.conversation import is_direct_address
    direct, normalized = is_direct_address(update, context)
    if group_mode(context, update.effective_chat.id) == "muted":
        return
    if not direct:
        return
    state = get_state(context)
    clean = sanitize_text(normalized, state.settings.max_input_chars)
    if not clean:
        await reply_ai(message, "I'm here. What would you like me to do?")
        return
    try:
        result = await state.ai.chat(
            clean, [], commands=command_summary(), chat_context={"type": "channel", "title": str(update.effective_chat.title or "")},
            include_profile=False,
        )
        await reply_ai(message, result.text)
    except AIUnavailable:
        await reply_ai(message, "The AI is unavailable right now. Please try again shortly.")
    except Exception:
        logger.exception("Channel post response failed")
        await reply_ai(message, "I couldn't process that request right now.")


async def handle_user_text(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    text: str,
) -> None:
    """Route direct natural-language actions safely, then use the normal chat pipeline."""
    if not update.message:
        return
    if await dispatch_pending_command(update, context, text):
        return
    consider, routed_text, explicitly_addressed = should_consider_group_message(update, context)
    if not consider:
        return
    if await handle_game_text(update, context, text):
        return

    user = update.effective_user
    if user is None:
        return

    state = get_state(context)
    sanitized_text = sanitize_text(routed_text, state.settings.max_input_chars)
    if not sanitized_text:
        return
    if len(routed_text) > state.settings.max_input_chars:
        await reply_ai(update.message, f"Please keep messages under {state.settings.max_input_chars} characters.")
        return

    wait = state.limiter.consume(user.id)
    if wait > 0:
        await reply_ai(update.message, f"⏳ Please wait {math.ceil(wait)}s before sending another message.")
        return

    chat = update.effective_chat
    if chat is None:
        return

    # In groups, classification only runs after a wake phrase, mention, reply, or social-mode question.
    # In private chats, an explicit "Cam ..." prefix enables command intent; normal chat stays natural.
    from bot.conversation import strip_wake_phrase
    _, has_wake = strip_wake_phrase(text)
    is_group = chat.type in {"group", "supergroup"}
    social_candidate = is_group and group_mode(context, chat.id) == "social" and not explicitly_addressed
    if explicitly_addressed or social_candidate or (not is_group and has_wake):
        intent = await classify_intent(state.ai, sanitized_text, command_summary())
        if intent:
            if intent["intent"] == "ignore":
                return
            if intent["intent"] == "clarify":
                await reply_ai(update.message, intent["response"] or "Could you clarify what you want me to do?")
                return
            if intent["intent"] == "command":
                if social_candidate:
                    return
                if not await dispatch_command(update, context, intent["command"], intent["args"]):
                    await reply_ai(update.message, "I couldn't find that action in my command registry.")
                return
            if intent["intent"] == "chat" and intent.get("response"):
                # Continue through the standard conversational pipeline for context and memory.
                sanitized_text = sanitized_text
        elif explicitly_addressed:
            await reply_ai(update.message, "I couldn't safely understand that request. Could you rephrase it?")
            return
        elif social_candidate:
            return

    if social_candidate:
        context.chat_data["cam_last_social_reply"] = time.time()

    chat_context = {
        "type": str(chat.type),
        "title": str(chat.title or ""),
        "username": str(chat.username or ""),
        "sender_name": str(getattr(user, "full_name", None) or getattr(user, "first_name", "") or ""),
        "sender_username": str(getattr(user, "username", "") or ""),
    }
    include_profile = chat.type == "private"
    persistence_warning: str | None = None
    try:
        async with state.user_lock(user.id):
            history = await state.store.load_history(user.id, state.settings.history_messages, chat_id=chat.id)
            result = await state.ai.chat(
                sanitized_text, history, user_id=user.id, commands=command_summary(),
                chat_context=chat_context, include_profile=include_profile,
            )
            try:
                await state.store.save_turn(user.id, sanitized_text, result.text, chat_id=chat.id)
            except PersistenceFailure as exc:
                persistence_warning = str(exc)
            state.stats.messages += 1
            state.stats.ai_chats += 1
        sent = await reply_ai(
            update.message, result.text + (f"\\n\\n⚠️ {persistence_warning}" if persistence_warning else ""),
            reply_markup=_regenerate_keyboard(user.id),
        )
        if sent is not None:
            context.user_data["ai_regenerate"] = {
                str(sent.message_id): {
                    "text": sanitized_text,
                    "history": trim_history(history, state.settings.history_chars),
                    "chat_context": chat_context,
                    "include_profile": include_profile,
                }
            }
    except AIUnavailable:
        state.stats.errors += 1
        logger.warning("AI is unavailable for user %s", user.id)
        await reply_ai(update.message, "The AI is unavailable right now. Please try again shortly.")
    except PersistenceFailure as exc:
        state.stats.errors += 1
        logger.error("Chat persistence failed for user %s: %s", user.id, exc)
        await reply_ai(update.message, str(exc))
    except Exception:
        state.stats.errors += 1
        logger.exception("Message handler failed")
        await reply_ai(update.message, "I couldn't process that message. Please try again.")


@callback("regen")
async def handle_regenerate_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    payload: str,
) -> None:
    """Regenerate the AI response attached to this user's message."""
    query = update.callback_query
    user = update.effective_user
    try:
        owner_id = int(payload)
    except ValueError:
        if query.message is not None:
            await query.edit_message_text("This regenerate button has expired.")
        return
    if user is None or user.id != owner_id:
        return
    response = query.message
    request = (
        context.user_data.get("ai_regenerate", {}).get(str(response.message_id))
        if response is not None else None
    )
    if not isinstance(request, dict):
        if response is not None:
            await query.edit_message_text("This regenerate button has expired.")
        return

    state = get_state(context)
    wait = state.limiter.consume(user.id, 0.5)
    if wait > 0:
        await response.reply_text(f"Please wait {math.ceil(wait)}s before trying again.")
        return
    try:
        async with state.user_lock(user.id):
            result = await state.ai.chat(
                request["text"], request["history"], user_id=user.id,
                commands=command_summary(), chat_context=request.get("chat_context"),
                include_profile=bool(request.get("include_profile", False)),
            )
        try:
            await query.edit_message_text(
                markdown_to_html(result.text), parse_mode=ParseMode.HTML,
                reply_markup=_regenerate_keyboard(user.id),
            )
        except BadRequest:
            await query.edit_message_text(result.text[:4000], parse_mode=None, reply_markup=_regenerate_keyboard(user.id))
        state.stats.ai_chats += 1
    except AIUnavailable:
        state.stats.errors += 1
        logger.warning("AI regeneration unavailable for user %s", user.id)
        await response.reply_text("The AI is unavailable right now. Please try again shortly.")
    except Exception:
        state.stats.errors += 1
        logger.exception("AI regeneration failed")
        await response.reply_text("I couldn't regenerate that response. Please try again.")
