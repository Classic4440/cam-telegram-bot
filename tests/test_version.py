from __future__ import annotations

import asyncio
from types import SimpleNamespace

from bot.ai import build_system_prompt, is_obsolete_identity_history_message, trim_history
from bot.commands.version import cmd_version
from bot.registry import REGISTRY
from bot.version import RELEASE_NOTES, __version__


def test_version_and_release_notes_are_in_ai_system_prompt() -> None:
    prompt = build_system_prompt("default", "chat")

    assert f"Your authoritative runtime version is {__version__}." in prompt
    assert f"Here are your release notes: {RELEASE_NOTES}" in prompt
    assert "If a user asks about your version or what's new, state this exact runtime version." in prompt


def test_version_command_is_registered_and_returns_release_notes() -> None:
    assert REGISTRY["version"].handler is cmd_version

    async def run() -> None:
        replies: list[str] = []

        async def reply_text(text: str, **kwargs) -> None:
            replies.append(text)

        update = SimpleNamespace(
            effective_message=SimpleNamespace(reply_text=reply_text),
        )
        await cmd_version(update, SimpleNamespace())

        assert len(replies) == 1
        assert f"Version {__version__}" in replies[0]
        assert RELEASE_NOTES in replies[0]
        assert "authoritative identity" in RELEASE_NOTES
        assert "chat metadata" in RELEASE_NOTES
        assert "isolates AI history by user and chat" in RELEASE_NOTES
        assert "private user profiles" in RELEASE_NOTES

    asyncio.run(run())


def test_ai_prompt_has_canonical_creator_and_runtime_chat_context() -> None:
    prompt = build_system_prompt(
        "default", "chat", chat_context={"type": "supergroup", "title": "CAM HQ"}
    )
    assert "Cam was created by DanielMac (Muwonge Daniel Mark)" in prompt
    assert "founder of Cam All May (CAM)" in prompt
    assert "Do not attribute Cam to Telegram, Render, an AI provider" in prompt
    assert '"title": "CAM HQ"' in prompt
    assert '"type": "supergroup"' in prompt


def test_stale_bot_identity_history_is_filtered_but_normal_history_remains() -> None:
    history = [
        {"role": "user", "content": "Who are you?"},
        {"role": "assistant", "content": "I’m Cam, a Telegram bot (version 2.6.2)."},
        {"role": "user", "content": "Who created you?"},
        {"role": "assistant", "content": "I was built by the team behind the Telegram bot platform."},
        {"role": "user", "content": "What can you do?"},
        {"role": "assistant", "content": "I can help with commands and questions."},
    ]
    assert is_obsolete_identity_history_message(history[1])
    assert is_obsolete_identity_history_message(history[3])
    assert not is_obsolete_identity_history_message(history[5])
    cleaned = trim_history(history, 10000)
    assert [item["content"] for item in cleaned] == [
        "Who are you?", "Who created you?", "What can you do?", "I can help with commands and questions."
    ]
