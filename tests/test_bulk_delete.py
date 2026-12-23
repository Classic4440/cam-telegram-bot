from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from bot.commands.bulk_delete import _recent_candidates, _TRACKED_KEY


def _context(records):
    return SimpleNamespace(chat_data={_TRACKED_KEY: records})


def test_recent_candidates_returns_newest_first_and_respects_count():
    now = datetime.now(timezone.utc)
    records = [
        {"message_id": index, "date": (now - timedelta(minutes=index)).isoformat()}
        for index in range(1, 8)
    ]

    result = _recent_candidates(_context(records), 3)

    assert [item["message_id"] for item in result] == [1, 2, 3]


def test_recent_candidates_excludes_messages_outside_telegram_window():
    now = datetime.now(timezone.utc)
    records = [
        {"message_id": 1, "date": (now - timedelta(hours=49)).isoformat()},
        {"message_id": 2, "date": (now - timedelta(hours=1)).isoformat()},
    ]

    result = _recent_candidates(_context(records), 5)

    assert [item["message_id"] for item in result] == [2]


def test_recent_candidates_skips_malformed_records():
    now = datetime.now(timezone.utc)
    records = [
        {"message_id": 1, "date": "not-a-date"},
        {"message_id": 2, "date": now.isoformat()},
    ]

    result = _recent_candidates(_context(records), 5)

    assert [item["message_id"] for item in result] == [2]
