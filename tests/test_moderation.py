from bot.commands.moderation import parse_delete_count, select_recent_message_ids


def test_parse_delete_count_accepts_numeric_presets_and_bounds():
    assert parse_delete_count(["20"]) == (20, None)
    assert parse_delete_count(["101"])[0] is None
    assert parse_delete_count(["ten"])[0] is None


def test_parse_delete_count_rejects_entire_chat_history():
    count, error = parse_delete_count(["all"])
    assert count is None
    assert "entire group history" in error


def test_select_recent_message_ids_excludes_invoking_command_and_old_records():
    now = 2_000_000.0
    records = [
        {"message_id": 10, "timestamp": now - 60},
        {"message_id": 11, "timestamp": now - 50},
        {"message_id": 12, "timestamp": now - 49 * 60 * 60},
        {"message_id": 13, "timestamp": now},
    ]

    assert select_recent_message_ids(records, current_message_id=13, count=5, now=now) == [10, 11]
