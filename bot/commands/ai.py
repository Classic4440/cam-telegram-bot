"""AI-powered translation and lightweight hosted image/weather commands."""
from __future__ import annotations

import asyncio
import logging
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from bot.errors import AIUnavailable
from bot.formatting import markdown_to_html, reply_ai
from bot.registry import command, command_summary
from bot.state import get_state

logger = logging.getLogger(__name__)
_WEATHER_FORMAT = "%l:+%c+%t+(feels+like+%f),+humidity+%h,+wind+%w"


def _download_generated_image(prompt: str, api_key: str | None = None) -> tuple[bytes, str]:
    """Fetch and validate generated image bytes using the documented Pollinations endpoint."""
    endpoint = "https://gen.pollinations.ai/image/" if api_key else "https://image.pollinations.ai/prompt/"
    image_url = f"{endpoint}{quote(prompt, safe='')}?width=768&height=768&nologo=true"
    headers = {"User-Agent": "cam-telegram-bot/2.8.0", "Accept": "image/*"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = Request(image_url, headers=headers)
    try:
        with urlopen(request, timeout=120) as response:
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
            image_bytes = response.read(10 * 1024 * 1024 + 1)
    except HTTPError as exc:
        detail = exc.read(1200).decode("utf-8", errors="replace").replace("\n", " ")[:500]
        logger.warning("Pollinations image request failed: status=%s body=%s", exc.code, detail)
        raise

    if not image_bytes or len(image_bytes) > 10 * 1024 * 1024:
        raise ValueError("Image provider returned an empty or oversized file.")
    if image_bytes.startswith(b"\xff\xd8\xff"):
        return image_bytes, "cam-generated.jpg"
    if image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        return image_bytes, "cam-generated.png"
    raise ValueError(f"Image provider returned an unsupported file type ({content_type or 'unknown'}).")


@command("image", description="Generate an image from a text prompt", category="AI", usage="/image <prompt>")
async def image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    prompt = " ".join(context.args).strip()
    if not prompt:
        await reply_ai(message, "Usage: /image <description of the image>")
        return
    if len(prompt) > 1000:
        await reply_ai(message, "Please keep image prompts under 1,000 characters.")
        return

    try:
        image_bytes, filename = await asyncio.to_thread(
            _download_generated_image, prompt, get_state(context).settings.pollinations_api_key
        )
    except HTTPError as exc:
        api_key_configured = bool(get_state(context).settings.pollinations_api_key)
        if exc.code == 401:
            user_message = "The image provider rejected its API key. The bot owner needs to check POLLINATIONS_API_KEY."
        elif exc.code == 402 and not api_key_configured:
            user_message = "The provider's free image-generation allowance is unavailable or exhausted. Configure a server-side POLLINATIONS_API_KEY for authenticated generation."
        elif exc.code in {402, 403}:
            user_message = "The image provider has no available generation balance or the API key lacks permission. Check POLLINATIONS_API_KEY and its balance."
        elif exc.code == 429:
            user_message = "The image provider is rate-limiting requests. Please wait before generating another image."
        elif exc.code == 422:
            user_message = "The image provider rejected that prompt under its content rules. Try changing the description."
        else:
            user_message = f"The image provider returned HTTP {exc.code}. Please try again later."
        await reply_ai(message, user_message)
        return
    except (URLError, TimeoutError, OSError, ValueError) as exc:
        logger.warning("Image generation provider failed (%s)", type(exc).__name__)
        await reply_ai(message, "The image provider could not complete the request. Please try again shortly.")
        return

    try:
        photo = BytesIO(image_bytes)
        photo.name = filename
        await message.reply_photo(
            photo=photo,
            caption=markdown_to_html(f"Image prompt: {prompt[:900]}"),
            parse_mode="HTML",
        )
    except TelegramError:
        logger.exception("Telegram could not upload the generated image bytes")
        await reply_ai(message, "The image was generated, but Telegram could not upload it. Please try again.")


def _fetch_weather(city: str) -> str:
    url = f"https://wttr.in/{quote(city, safe='')}?format={_WEATHER_FORMAT}"
    request = Request(url, headers={"User-Agent": "cam-telegram-bot/1.0"})
    with urlopen(request, timeout=10) as response:
        body = response.read(4000).decode("utf-8", errors="replace").strip()
    if not body or body.startswith("ERROR"):
        raise ValueError("Weather service returned no forecast for that location.")
    return body


@command("weather", description="Get current weather from wttr.in", category="Info", usage="/weather <city>")
async def weather(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None:
        return
    city = " ".join(context.args).strip()
    if not city:
        await reply_ai(message, "Usage: /weather <city>\nExample: /weather Kampala")
        return
    try:
        forecast = await asyncio.to_thread(_fetch_weather, city)
    except (HTTPError, URLError, TimeoutError, UnicodeError, ValueError) as exc:
        logger.warning("Weather lookup failed for requested location: %s", type(exc).__name__)
        await reply_ai(message, "I couldn't get the weather right now. Check the city name and try again.")
        return
    await reply_ai(message, forecast)


@command("translate", description="Translate text using AI", category="AI", usage="/translate <language> <text>")
async def translate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    user = update.effective_user
    if message is None or user is None:
        return
    if len(context.args) < 2:
        await reply_ai(message, "Usage: /translate <language> <text>\nExample: /translate French Good morning")
        return

    language = context.args[0].strip()
    text = " ".join(context.args[1:]).strip()
    if len(language) > 60 or not text:
        await reply_ai(message, "Usage: /translate <language> <text>")
        return
    state = get_state(context)
    try:
        result = await state.ai.task(
            f"Translate the user's text into {language}. Return only the translation.",
            text,
            user_id=user.id,
            commands=command_summary(),
            include_profile=bool(update.effective_chat and update.effective_chat.type == "private"),
        )
    except AIUnavailable:
        logger.warning("AI translation service is unavailable")
        await reply_ai(message, "Translation is unavailable right now. Please try again shortly.")
        return
    await reply_ai(message, result)
