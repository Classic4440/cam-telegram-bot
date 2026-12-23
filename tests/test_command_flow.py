from __future__ import annotations

import asyncio
from collections import Counter
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from bot.config import Settings
from bot.registry import REGISTRY, dispatch_command, dispatch_pending_command, discover


def _context(chat_id: int = 100, chat_type: str = "private"):
    state = SimpleNamespace(
        settings=Settings.for_testing(),
        limiter=SimpleNamespace(consume=Mock(return_value=0)),
        stats=SimpleNamespace(commands=Counter(), errors=0),
        store=SimpleNamespace(add_xp=Mock()),
    )
    context = SimpleNamespace(
        application=SimpleNamespace(bot_data={"state": state}),
        user_data={},
        args=[],
    )
    user = SimpleNamespace(id=42, username="danielmac", first_name="Daniel")
    chat = SimpleNamespace(id=chat_id, type=chat_type)
    message = SimpleNamespace(reply_text=AsyncMock(), reply_photo=AsyncMock(), message_id=1)
    update = SimpleNamespace(
        effective_user=user,
        effective_chat=chat,
        effective_message=message,
        message=message,
    )
    return update, context, state, message


def test_bare_weather_command_prompts_and_followup_runs_it() -> None:
    async def run() -> None:
        discover()
        update, context, state, message = _context()
        with patch("bot.registry.reply", new=AsyncMock()) as reply:
            await dispatch_command(update, context, "weather", [])
        assert context.user_data["pending_command"] == {"name": "weather", "chat_id": 100}
        assert "Which city" in reply.await_args.args[1]

        with (
            patch("bot.commands.ai._fetch_weather", return_value="Kampala: +25C"),
            patch("bot.commands.ai.reply_ai", new=AsyncMock()) as reply_ai,
        ):
            consumed = await dispatch_pending_command(update, context, "Kampala")
        assert consumed is True
        reply_ai.assert_awaited_once_with(message, "Kampala: +25C")
        assert "pending_command" not in context.user_data
        assert state.stats.commands["weather"] == 1

    asyncio.run(run())


def test_pending_command_is_scoped_to_the_chat() -> None:
    async def run() -> None:
        discover()
        update, context, _state, _message = _context()
        context.user_data["pending_command"] = {"name": "weather", "chat_id": 100}
        update.effective_chat = SimpleNamespace(id=-1009, type="supergroup")
        assert await dispatch_pending_command(update, context, "Kampala") is False
        assert context.user_data["pending_command"]["chat_id"] == 100

    asyncio.run(run())


def test_private_profile_commands_are_blocked_in_groups_before_prompt_or_read() -> None:
    async def run() -> None:
        discover()
        update, context, state, _message = _context(chat_id=-1009, chat_type="supergroup")
        with patch("bot.registry.reply", new=AsyncMock()) as reply:
            await dispatch_command(update, context, "update", [])
        assert "private chat" in reply.await_args.args[1]
        assert "pending_command" not in context.user_data
        state.store.add_xp.assert_not_called()

    asyncio.run(run())


def test_image_command_uploads_downloaded_bytes_not_a_remote_url() -> None:
    async def run() -> None:
        discover()
        from bot.commands.ai import image

        update, context, _state, message = _context()
        context.args = ["a", "fluffy", "orange", "cat"]
        image_bytes = b"\\xff\\xd8\\xffgenerated-image"
        with patch(
            "bot.commands.ai.asyncio.to_thread",
            new=AsyncMock(return_value=(image_bytes, "cam-generated.jpg")),
        ):
            await image(update, context)

        message.reply_photo.assert_awaited_once()
        photo = message.reply_photo.await_args.kwargs["photo"]
        assert isinstance(photo, BytesIO)
        assert photo.getvalue() == image_bytes
        assert photo.name == "cam-generated.jpg"

    asyncio.run(run())


def test_registered_command_prompts_cover_common_argument_commands() -> None:
    discover()
    expected = {"weather", "translate", "image", "math", "prime", "factor", "chord", "scale"}
    assert expected.issubset(REGISTRY)
    assert all(REGISTRY[name].prompt for name in expected)
