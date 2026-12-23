# Current Status & Architecture — Telegram Bot Project

## Project Overview

This is a **high-power, modular Telegram bot** built with python-telegram-bot 22.8, Flask, and Groq LLM. The bot is designed for extensibility via a plugin-style command registry, deterministic content generation, and a secure Supabase backend.

**Primary Goal**: Build "the largest bot ever" — maximum logic, power, variety, and robustness.

## Architecture

### Core Components

#### 1. **Command Registry & Dispatcher** (`bot/registry.py`)
- Decorator-based plugin system (`@command`).
- Auto-discovery of commands.
- Middleware stack:
  - **Admin gate**: restrict commands to admins.
  - **Token-bucket rate limit**: 10 req/sec per user, 1 sec/burst.
  - **Stats**: track command usage.
  - **XP**: award experience points per interaction.
  - **Error boundary**: graceful failure with user-friendly messages.
- Dynamic `/help` and bot menu built from registry.
- `/start` opens inline navigation to games or categorized help; game and help selections edit the existing message and acknowledge callbacks.
- `/game` offers Rock Paper Scissors, Hangman, and Tic-Tac-Toe, with Back navigation.
- `/help` lists every visible registered command in a category; newly added commands without a category mapping are included under Settings.
- `/timezone` saves a selected IANA timezone in the user's Supabase profile. `/time` and `/remind` use that preference (UTC by default).
- `/remind` supports both `/remind <when> <message>` and a two-step inline-cancelable conversation.
- AI replies offer a user-scoped Regenerate button; free-text and media work share per-user token-bucket limits.
- `/save`, `/saved`, and `/unsave` provide private notes backed by the existing notes store.
- AI system prompt auto-generated from command metadata.

#### 2. **AI Service** (`bot/ai.py`)
- **Intent Routing**: regex-based command dispatch.
- **Persona & Mode**: customize bot behavior per conversation.
- **Model Fallback Chain**: Groq (primary) → local fallback.
- **Retry & Jitter**: 3 retries, exponential backoff + random jitter.
- **History Trimming**: keep recent context under token limits.
- **Long-term memory**: profile data from `user_profiles` is included in chat and task prompts.
- **Log Redaction**: mask sensitive data (API keys, user IDs).

#### 3. **Store Facade** (`bot/store.py`)
- **Supabase Backend**: PostgreSQL with RLS.
- **Circuit Breaker**: transient reads may use in-memory fallback; writes report when they were not persisted and are only in memory.
- **Caching Layer** (`bot/cache.py`): local in-memory with TTL.
- **Security**: private bot data is granted only to the server-side `service_role`; RLS stays enabled and no public access policy is created.
- **User profiles**: `/personal` and `/update` persist profile data in Supabase when configured; memory-only writes are identified to users.

#### 4. **Content System** (`bot/content.py`)
- Loads curated (`<kind>.json`) and generated (`<kind>.generated.json`) content.
- **Merge strategy**: sorted read, first-copy-wins de-dup.
- **De-dup fingerprint**: `re.sub(r"\W+", " ", s.lower()).strip()`.
- Categories: jokes, quotes, facts, trivia, games, compliments, fortunes, would-you-rather.

#### 5. **Content Generator** (`scripts/generate_content.md` → `.py`)
- **Deterministic seeded generation**: `rng_for(seed, name)`.
- **Stages**:
  1. ✅ **Core & I/O** — atomic writes, validation, fingerprint, builder framework.
  2. ✅ **Reference Data** — 195+ countries, 118 elements, quiz functions.
  3. ✅ **Template Text** — jokes, quotes, compliments, fortunes, would-you-rather.
  4. ⏳ **Computed Generators** — trivia from Stage 2, element facts, math facts.
  5. ⏳ **Curated Pass-Through** — `.json` → `.generated.json` builder wiring.
  6. ⏳ **Strict Validation** — 5-letter words, trivia q/a validation, real run to `bot/data`, loader round-trip.
- **Capacity Allocation** (Stage 3 complete):
  - Jokes: 16,152
  - Quotes: 2,504
  - Compliments: 206
  - Fortunes: ~2,339
  - Would-you-rather: 1,540

#### 6. **Services** (`bot/services/*.py`)
- `mathx.py`: safe math eval (AST whitelist, no `eval`), symbolic differentiation, matrix ops.
- `logic.py`: boolean algebra, truth tables, simplification.
- `units.py`: unit conversion (length, mass, temperature, energy, etc.).
- `dice.py`: weighted dice, probability distribution.
- `textcodec.py`: rot13, base64, morse, phonetic alphabet, substitution ciphers.
- `music.py`: chord theory, scale modes, interval calculations, MIDI.
- `numbers.py`: prime sieve, factorization, gcd/lcm, fibonacci.
- `timeparse.py`: natural language time parsing.
- `gamelogic.py`: rock-paper-scissors, hangman, connect-4, tic-tac-toe state machine.

## Release and Version Enforcement

- Current application version: **2.6.4**, defined in `bot/version.py`.
- Every change merged into `main`, including documentation-only and configuration-only changes, must increment MAJOR.MINOR.PATCH and update `RELEASE_NOTES`.
- `CHANGELOG.md` and `README.md` must be updated in the same release change set.
- Render's build command runs `python scripts/check_version_bump.py` before dependency installation.
- If the checkout is shallow, the checker runs `git fetch --deepen=2 origin main` and retries the first-parent lookup.
- The gate rejects a missing, malformed, unchanged, downgraded or unverifiable version.
- Release pull requests must be squash-merged into `main` so the gate evaluates one release commit against the previous release.
