"""Commands for saving and retrieving a user's long-term profile."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from bot.registry import callback, command
from bot.state import get_state
from bot.store import PersistenceFailure


async def _require_private_chat(update: Update) -> bool:
    chat = getattr(update, "effective_chat", None)
    message = getattr(update, "effective_message", None)
    if chat is None or chat.type != "private":
        if message is not None:
            await message.reply_text("For privacy, use this command in a private chat with me.")
        return False
    return True


@command(
    "save",
    description="Save a private note for later",
    category="Productivity",
    usage="/save <note>",
)
async def save_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if not await _require_private_chat(update):
        return

    text = " ".join(context.args).strip()
    if not text:
        await message.reply_text("Usage: /save <note to keep>")
        return
    if len(text) > 1000:
        await message.reply_text("Please keep saved notes under 1,000 characters.")
        return

    store = get_state(context).store
    try:
        note = await store.add_note(user.id, text)
    except PersistenceFailure as exc:
        await message.reply_text(str(exc))
        return
    suffix = "" if store.durable else " (in memory only; it may be lost when the bot restarts)"
    await message.reply_text(f"Saved note #{note['id']}{suffix}. Use /saved to view it.")


def _notes_keyboard(user_id: int, notes: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for note in notes[-10:]:
        note_id = int(note["id"])
        rows.append([
            InlineKeyboardButton(f"Open #{note_id}", callback_data=f"saved:view:{user_id}:{note_id}"),
            InlineKeyboardButton(f"Delete #{note_id}", callback_data=f"saved:delete:{user_id}:{note_id}"),
        ])
    return InlineKeyboardMarkup(rows)


async def _show_notes(query, context, user_id: int) -> None:
    store = get_state(context).store
    notes = await store.list_notes(user_id)
    if not notes:
        await query.edit_message_text("You have no saved notes. Save one with /save <note>.")
        return
    lines = [f"#{note['id']}: {str(note['body'])[:90]}" for note in notes[-10:]]
    suffix = "" if store.durable else "\n\nDatabase unavailable; these results may be incomplete."
    await query.edit_message_text(
        "Your saved notes:\n" + "\n".join(lines) + suffix,
        reply_markup=_notes_keyboard(user_id, notes),
    )


@command(
    "saved",
    description="List, open or delete your saved private notes",
    category="Productivity",
    usage="/saved",
)
async def list_saved_notes(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if not await _require_private_chat(update):
        return

    store = get_state(context).store
    try:
        notes = await store.list_notes(user.id)
    except PersistenceFailure as exc:
        await message.reply_text(str(exc))
        return
    if not notes:
        suffix = "" if store.durable else " (the database is unavailable; this may not include saved notes)"
        await message.reply_text("You have no saved notes yet. Save one with /save <note>." + suffix)
        return
    lines = [f"#{note['id']}: {str(note['body'])[:90]}" for note in notes[-10:]]
    suffix = "" if store.durable else "\n\nDatabase unavailable; these results may be incomplete."
    await message.reply_text(
        "Your saved notes:\n" + "\n".join(lines) + suffix,
        reply_markup=_notes_keyboard(user.id, notes),
    )


@callback("saved")
async def handle_saved_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    payload: str,
) -> None:
    query = update.callback_query
    user = update.effective_user
    chat = update.effective_chat
    if query is None or user is None or chat is None or chat.type != "private":
        return
    parts = payload.split(":")
    if len(parts) < 2 or parts[1] != str(user.id):
        return
    action = parts[0]
    if action == "list" and len(parts) == 2:
        try:
            await _show_notes(query, context, user.id)
        except PersistenceFailure as exc:
            await query.edit_message_text(str(exc))
        return
    if len(parts) != 3 or not parts[2].isdigit():
        await query.edit_message_text("This saved-note action has expired. Send /saved to refresh.")
        return
    note_id = int(parts[2])
    store = get_state(context).store
    try:
        notes = await store.list_notes(user.id)
    except PersistenceFailure as exc:
        await query.edit_message_text(str(exc))
        return
    note = next((item for item in notes if int(item["id"]) == note_id), None)
    if note is None:
        await query.edit_message_text("That note no longer exists. Send /saved to refresh.")
        return

    if action == "view":
        await query.edit_message_text(
            f"Saved note #{note_id}\n\n{note['body']}",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Back to notes", callback_data=f"saved:list:{user.id}")
            ]]),
        )
    elif action == "delete":
        await query.edit_message_text(
            f"Delete saved note #{note_id}?\n\n{str(note['body'])[:180]}",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Confirm delete", callback_data=f"saved:confirm:{user.id}:{note_id}"),
                InlineKeyboardButton("Cancel", callback_data=f"saved:list:{user.id}"),
            ]]),
        )
    elif action == "confirm":
        try:
            deleted = await store.delete_note(user.id, note_id)
        except PersistenceFailure as exc:
            await query.edit_message_text(str(exc))
            return
        status = "Saved note deleted." if deleted else "That note was already removed."
        if deleted and not store.durable:
            status += " This change is in memory only and may be lost when the bot restarts."
        await query.edit_message_text(
            status,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Back to notes", callback_data=f"saved:list:{user.id}")
            ]]),
        )
    else:
        await query.edit_message_text("This saved-note action is not recognized.")


@command(
    "unsave",
    description="Choose and delete one of your saved private notes",
    category="Productivity",
    usage="/unsave <note_id>",
)
async def delete_saved_note(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if not await _require_private_chat(update):
        return
    if not context.args:
        await list_saved_notes(update, context)
        return
    if len(context.args) != 1:
        await message.reply_text("Usage: /unsave <note_id> or use /unsave to choose a note.")
        return
    try:
        note_id = int(context.args[0])
    except ValueError:
        await message.reply_text("Note ID must be a number. Use /saved to see your note IDs.")
        return
    store = get_state(context).store
    try:
        deleted = await store.delete_note(user.id, note_id)
    except PersistenceFailure as exc:
        await message.reply_text(str(exc))
        return
    if deleted and not store.durable:
        await message.reply_text("Note deleted in memory only; the change may be lost when the bot restarts.")
        return
    await message.reply_text(
        "Saved note deleted." if deleted else "I couldn't find that note in your saved notes."
    )


@command(
    "personal",
    description="Save information for the bot to remember about you",
    category="Core",
    usage="/personal <information>",
)
async def personal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if not await _require_private_chat(update):
        return

    text = " ".join(context.args).strip()
    if not text:
        await message.reply_text("Usage: /personal <information to remember>")
        return

    state = get_state(context)
    try:
        await state.store.save_user_profile(user.id, text)
    except PersistenceFailure as exc:
        await message.reply_text(str(exc))
        return
    suffix = "" if state.store.durable else " I can use it until this bot process restarts, but it isn't saved permanently."
    await message.reply_text("Got it! I'll remember that." + suffix)


@command(
    "update",
    description="Show the information the bot remembers about you",
    category="Core",
    usage="/update",
)
async def update_profile(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if not await _require_private_chat(update):
        return

    state = get_state(context)
    try:
        profile_data = await state.store.get_user_profile(user.id)
    except PersistenceFailure as exc:
        await message.reply_text(str(exc))
        return
    if not profile_data:
        profile_data = "No profile details have been saved yet."
    await message.reply_text(f"Here is what I remember about you: {profile_data}")
