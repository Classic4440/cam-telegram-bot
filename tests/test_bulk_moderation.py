from __future__ import annotations

from bot.commands.moderation import parse_delete_count, select_recent_message_ids


def test_parse_delete_count_accepts_plain_and_last_count_forms() -> None:
    assert parse_delete_count(["5"]) == (5, None)
    assert parse_delete_count(["last", "12"]) == (12, None)
    assert parse_delete_count(["messages", "7"]) == (7, None)


def test_parse_delete_count_rejects_empty_invalid_and_out_of_range_values() -> None:
    assert parse_delete_count([])[0] is None
    assert parse_delete_count(["many"])[0] is None
    assert parse_delete_count(["0"])[0] is None
    assert parse_delete_count(["101"])[0] is None


def test_parse_delete_count_explains_why_clear_all_is_unsupported() -> None:
    count, error = parse_delete_count(["all"])
    assert count is None
    assert error is not None
    assert "does not let bots fetch arbitrary past messages" in error


def test_select_recent_message_ids_excludes_invocation_and_expired_messages() -> None:
    now = 2_000_000
    records = [
        {"message_id": 10, "timestamp": now - 60},
        {"message_id": 11, "timestamp": now - 50},
        {"message_id": 12, "timestamp": now - 49 * 60 * 60},
        {"message_id": 13, "timestamp": now - 10},
    ]
    assert select_recent_message_ids(records, current_message_id=13, count=10, now=now) == [10, 11]


def test_select_recent_message_ids_returns_only_the_requested_tail() -> None:
    now = 2_000_000
    records = [{"message_id": item, "timestamp": now - 100 + item} for item in range(1, 8)]
    assert select_recent_message_ids(records, current_message_id=8, count=3, now=now) == [5, 6, 7]

from bot.commands.admin import is_natural_delete_request


def test_natural_language_delete_detects_a_last_n_messages_request() -> None:
    assert is_natural_delete_request("Please delete the last 5 messages")
