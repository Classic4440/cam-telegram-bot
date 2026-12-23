import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace

from bot.commands.moderation import track_recent_message


def _update(text, message_id):
    message = SimpleNamespace(
        message_id=message_id,
        text=text,
        caption=None,
        date=datetime.now(timezone.utc),
    )
    return SimpleNamespace(
        effective_message=message,
        effective_chat=SimpleNamespace(type="supergroup"),
    )


def test_tracker_excludes_slash_commands_from_deletion_targets():
    context = SimpleNamespace(chat_data={})
    asyncio.run(track_recent_message(_update("/delete 5", 100), context))
    assert context.chat_data.get("recent_messages", []) == []


def test_tracker_records_observed_group_messages():
    context = SimpleNamespace(chat_data={})
    asyncio.run(track_recent_message(_update("ordinary group message", 101), context))
    records = context.chat_data["recent_messages"]
    assert len(records) == 1
    assert records[0]["message_id"] == 101
