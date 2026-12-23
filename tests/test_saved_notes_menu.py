from bot.commands.personal import _notes_keyboard


def test_saved_notes_keyboard_has_owner_scoped_open_and_delete_actions():
    keyboard = _notes_keyboard(
        42,
        [
            {"id": 7, "body": "first note"},
            {"id": 8, "body": "second note"},
        ],
    )

    assert keyboard.inline_keyboard[0][0].callback_data == "saved:view:42:7"
    assert keyboard.inline_keyboard[0][1].callback_data == "saved:delete:42:7"
    assert keyboard.inline_keyboard[1][0].callback_data == "saved:view:42:8"
    assert keyboard.inline_keyboard[1][1].callback_data == "saved:delete:42:8"
