# Current Status & Architecture — Telegram Bot Project

## Project Overview

This is a **high-power, modular Telegram bot** built with python-telegram-bot 22.8, Flask, and Groq LLM. The bot is designed for extensibility via a plugin-style command registry, deterministic content generation, and a secure Supabase backend.

**Primary Goal**: Build "the largest bot ever" — maximum logic, variety, and robustness.

## Architecture

### Core Components

#### 1. Command Registry & Dispatcher (`bot/registry.py`)
- Decorator-based plugin system (`@command`) and automatic discovery.
- Middleware: admin gate, token-bucket rate limit, stats, XP, and error boundary.
- Dynamic `/help`, bot menu and AI system prompt generated from command metadata.
- `/timezone` stores an IANA timezone; `/time` and `/remind` use it.
- `/remind` supports direct and two-step inline-cancelable flows.
- AI replies provide a user-scoped Regenerate button.
- `/save`, `/saved` and `/unsave` provide private notes; `/saved` and bare `/unsave` expose owner-scoped inline Open/Delete actions with explicit delete confirmation. Explicit `/unsave <note_id>` remains available. `/personal` and `/update` are also private-chat-only.
- Bare argument-taking commands launch user/chat-scoped guided prompts; `/help` exposes interactive command buttons that dispatch through standard middleware and ask for missing arguments.
- Group cleanup: `/delete`, `/purge` and `/clear` open inline count presets (5, 10, 20, 50 and 100); typed counts and natural-language “delete last N” requests are supported. The bot previews tracked target messages and requires confirmation. Slash commands are excluded from the target index. Single-message reply deletion remains supported.

#### 2. AI Service (`bot/ai.py`)
- Regex intent routing, persona/mode customization, Groq primary model with fallback.
- Retry with exponential backoff and jitter; history trimming and log redaction.
- Canonical identity and creator attribution are system-level facts; runtime version supersedes historical claims.
- Current Telegram chat title/type are injected as untrusted metadata; stale identity answers are filtered from history.
- Saved user profiles are injected into private-chat AI requests only, never group-chat requests.
- `/personal` and `/update` reject non-private chats, including missing chat context.
- Image generation downloads and validates the provider image before uploading bytes to Telegram.

#### 3. Store Facade (`bot/store.py`)
- Supabase PostgreSQL backend with RLS and service-role-only private data access.
- AI conversation history is partitioned by Telegram user ID and chat ID; legacy rows with unknown chat provenance are retained but excluded from scoped replay.
- Circuit breaker and clearly identified in-memory fallback for transient failures.
- In-memory TTL cache.

#### 4. Content System (`bot/content.py`)
- Loads curated and generated JSON content with normalized de-duplication.
- Categories include jokes, quotes, facts, trivia, games, compliments, fortunes and would-you-rather.

#### 5. Content Generator
- Deterministic seeded generation via `rng_for(seed, name)`.
- Staged generation and strict validation; incomplete stages remain marked as pending.

#### 6. Services
- Math, logic, unit conversion, dice, text codecs, music theory, number utilities, time parsing and game logic.

## Release and Version Enforcement

- Current application version: **2.8.1**, defined in `bot/version.py`.
- Every change merged into `main`, including docs-only and config-only changes, must increment MAJOR.MINOR.PATCH and update release notes.
- `CHANGELOG.md` and `README.md` must be updated in the same release.
- Render runs `python scripts/check_version_bump.py` before installing dependencies.
- When the checkout lacks first-parent history or a configured remote, the checker fetches the canonical GitHub HTTPS repository URL and reads the first-parent version from `FETCH_HEAD`.
- The gate rejects missing, malformed, unchanged, downgraded or unverifiable versions.
- Release PRs must be squash-merged into `main`.
- Apply `supabase/migrations/20261223_02_chat_scoped_ai_history.sql` before deploying 2.6.6. Releases 2.6.7–2.7.0 require no additional database migration. Group moderation tracks up to 200 observed message IDs per chat in process memory and resets on restart. Telegram does not expose arbitrary chat history to bots, so whole-chat deletion is unsupported. Bulk deletion is capped at 100 messages, enforces a 48-hour age limit, and revalidates the requesting administrator and the bot's Delete Messages permission.


## Wake-word and presence routing (2.8.0)

- `bot/conversation.py` recognizes wake phrases at the beginning of messages (Cam, Hey Cam, Yo Cam, Yoo Cam, Okay Cam, Hi Cam), bot @mentions and replies to Cam.
- A fast-model intent classifier emits a strict JSON decision: registered command, chat, clarification or ignore. Command names are validated against the live command registry; arbitrary code and unregistered actions are never dispatched.
- Natural-language commands use `dispatch_command`, preserving command middleware, rate limits, handler-level authorization and destructive-action confirmation.
- Private chats remain ordinary conversational by default; explicit wake phrases activate action classification.
- Group AI presence defaults to quiet. Unaddressed group messages are ignored. Admins can use `/cam_mode` to select muted, quiet, selective or social behavior. Muted mode suppresses natural-language AI replies; slash commands remain separately available.
- Selective mode considers questions explicitly mentioning Cam. Social mode considers question-like messages through the intent classifier, ignores irrelevant messages, prevents undirected command execution and applies a three-minute per-chat response throttle.
- Group presence mode is currently held in process chat state and resets on service restart. Durable per-chat settings are a follow-up; do not describe these settings as persistent.
- Channel posts are handled only when a wake phrase or bot mention is present. Channel admins can configure Muted or Quiet from private chat using `/cam_mode @channelusername`. Channel replies are conversational only; privileged action dispatch is intentionally disabled because channel-post updates do not reliably identify the human publisher.
- Pollinations image generation supports the documented authenticated `gen.pollinations.ai/image` endpoint when `POLLINATIONS_API_KEY` is configured. Without it, the bot uses the unauthenticated Classic endpoint, which is subject to provider limits. HTTP status and sanitized provider error details are logged.


## 2.8.1 compatibility fix

- Register channel-post handling with `filters.UpdateType.CHANNEL_POST`, supported by python-telegram-bot 22.8. The previous `channel_post_updates` constructor argument is not supported by this version.
