"""Track recent group messages delivered to the bot for bounded moderation actions."""
from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from bot.commands.moderation import track_recent_message


async def track_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """MessageHandler adapter used before command handlers."""
    await track_recent_message(update, context)
