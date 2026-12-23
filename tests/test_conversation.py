from __future__ import annotations

import asyncio
from types import SimpleNamespace

from bot.conversation import (
    classify_intent,
    group_mode,
    should_consider_group_message,
    strip_wake_phrase,
)


def _context(mode="quiet"):
    return SimpleNamespace(
        chat_data={"cam_presence": {"mode": mode}},
        bot_data={},
        bot=SimpleNamespace(username="DanielMacBot", id=900),
    )


def _update(text, chat_type="group"):
    message = SimpleNamespace(
        text=text,
        caption=None,
        entities=[],
        caption_entities=[],
        reply_to_message=None,
    )
    chat = SimpleNamespace(id=-100, type=chat_type)
    return SimpleNamespace(effective_message=message, effective_chat=chat)


def test_wake_phrase_is_only_recognized_at_message_start():
    assert strip_wake_phrase("Hey Cam, set a timer for 50 seconds") == (
        "set a timer for 50 seconds", True
    )
    assert strip_wake_phrase("Yoo CAM what's the weather?") == (
        "what's the weather?", True
    )
    assert strip_wake_phrase("I spoke to Cam yesterday") == (
        "I spoke to Cam yesterday", False
    )


def test_quiet_group_ignores_unaddressed_conversation():
    update = _update("What time is the match?")
    assert should_consider_group_message(update, _context()) == (
        False, "What time is the match?", False
    )


def test_quiet_group_accepts_wake_phrase():
    update = _update("Cam, what time is it?")
    assert should_consider_group_message(update, _context()) == (
        True, "what time is it?", True
    )


def test_muted_group_ignores_even_direct_address():
    update = _update("Hey Cam, tell a joke")
    assert should_consider_group_message(update, _context("muted"))[0] is False


def test_selective_mode_requires_cam_in_question():
    context = _context("selective")
    assert should_consider_group_message(_update("What can Cam do?"), context)[0] is True
    assert should_consider_group_message(_update("What can this bot do?"), context)[0] is False


def test_social_mode_considers_questions_for_ai_relevance_gate():
    update = _update("Does anyone know the weather?")
    considered, _, addressed = should_consider_group_message(update, _context("social"))
    assert considered is True
    assert addressed is False


class _FakeAI:
    def __init__(self, response):
        self.response = response

    async def complete(self, *args, **kwargs):
        return self.response, "test-model"


def test_intent_router_accepts_only_registered_commands():
    commands = [("weather", "Get weather"), ("delete", "Delete messages")]
    valid = asyncio.run(classify_intent(
        _FakeAI('{"intent":"command","command":"weather","args":["Matugga"],"response":""}'),
        "what is the weather in Matugga", commands,
    ))
    assert valid["command"] == "weather"
    invalid = asyncio.run(classify_intent(
        _FakeAI('{"intent":"command","command":"shell","args":["rm -rf"],"response":""}'),
        "do something", commands,
    ))
    assert invalid["intent"] == "clarify"


def test_group_mode_uses_per_chat_bot_settings():
    context = SimpleNamespace(
        chat_data={},
        bot_data={"cam_presence_by_chat": {"-100": {"mode": "muted"}}},
    )
    assert group_mode(context, -100) == "muted"


def test_private_plain_chat_does_not_require_wake_phrase():
    considered, text, addressed = should_consider_group_message(
        _update("Just saying hello", chat_type="private"), _context()
    )
    assert considered is True
    assert text == "Just saying hello"
    assert addressed is False
