# CAM Telegram Bot

A modular Telegram bot built with Python, python-telegram-bot, Groq AI and Supabase, deployed on Render.

## Current release

- **Application version:** 2.7.0
- **Version source of truth:** `bot/version.py`
- **Production service:** https://cam-telegram-bot.onrender.com
- **Canonical repository:** https://github.com/Classic4440/cam-telegram-bot
- **Deployment:** Render auto-deploys `main`; no GitHub Actions workflow is used.

## Mandatory release/version policy

**Every change merged into `main` must increment `bot/version.py::__version__`, including documentation-only, configuration-only, dependency, test and code changes.**

Use semantic versioning:
- PATCH: compatible fixes, maintenance, documentation and small improvements.
- MINOR: backward-compatible features.
- MAJOR: breaking changes or incompatible migrations.

Every release change set must update together:
1. `bot/version.py`: increment `__version__` and update `RELEASE_NOTES`.
2. `CHANGELOG.md`: add a dated release entry.
3. `README.md`: keep release and operational instructions current.
4. Relevant architecture and project documentation.

### Deployment enforcement

The Render Build Command is:

```sh
python scripts/check_version_bump.py && pip install -r requirements.txt
```

The checker compares the release commit's version with its first parent. If Render provides a shallow checkout without a configured remote, it fetches history directly from the canonical GitHub HTTPS URL. It fails if the version is unchanged, lower, malformed, or cannot be verified.

Release changes must be squash-merged into one commit so the gate compares the complete release against the previous release. The existing Render service has this Build Command configured; `render.yaml` also carries the same command for declarative configuration.

## Required release workflow

1. Audit current `main` and production.
2. Create a feature branch from latest `main`.
3. Complete and test the whole change set.
4. Increment semantic version and update release notes, changelog and README.
5. Run `python scripts/check_version_bump.py` with Git history available.
6. Open a PR and **squash merge** into `main`.
7. Confirm Render's version gate passes, deployment becomes live, and runtime checks pass.
8. Report version, commit, deployment ID and test evidence.

Do not deploy intermediate commits from a release branch. Do not claim tests or deployment checks passed unless they were actually run and observed.

## AI identity, context and memory boundaries

- Cam's identity and creator attribution are defined in the AI system prompt; runtime version is authoritative over conversation history.
- AI history is partitioned by Telegram user and chat. Legacy history without a known chat ID is retained but is not replayed into new chat-scoped conversations.
- The current Telegram chat title and type are passed as metadata, not instructions.
- Saved user profiles are injected into private-chat AI requests only; group conversations do not receive the user's private profile.
- Old assistant self-descriptions with stale versions or false creator claims are filtered before prompt construction.
- The chat-scoped history migration from 2.6.6 is already applied in production; 2.6.7 adds no database migration.

## Command interaction and privacy

- Telegram's native bot-command menu sends a selected command immediately; the Bot API does not let a bot place arbitrary text into the user's composer. Bare argument-taking commands now start a guided prompt instead of stopping at a usage error.
- `/help` category listings provide interactive command buttons. Selecting one runs the command inside the bot and asks for missing details where needed.
- Pending command input is scoped to the initiating Telegram user and chat; the next text message is consumed as that command's arguments.
- `/personal`, `/update`, `/save`, `/saved` and `/unsave` are private-chat-only. The bot fails closed when the chat type is unavailable.\n- `/saved` shows an interactive list of your latest 10 notes with Open and Delete actions. Deletion requires a separate confirmation; bare `/unsave` opens the same selector, while `/unsave <note_id>` remains supported.
- Image generation downloads and validates the provider's image bytes on the server, then uploads the file to Telegram; Telegram no longer has to fetch a third-party URL.

## Group moderation commands (2.6.9)

- Reply to a message with `/delete` to remove that one message.
- `/delete 5`, `/purge 5` or `/clear 5` previews the five most recent eligible messages and requires an administrator to confirm.
- Bare `/delete`, `/purge` and `/clear` open inline count presets (5, 10, 20, 50 or 100). Typed forms such as `/delete last 5` and natural-language requests such as “delete the last 5 messages” are also supported.
- Bulk requests are limited to 1–100 messages, require the requester to be a group administrator and the bot to have Delete Messages permission, and re-check permissions when confirmed.
- Telegram does not provide bots with an API to retrieve arbitrary chat history. The bot can only select messages it has observed since its current process started; its in-memory selection index resets on restart. Whole-group “delete everything” is therefore not supported. Telegram also prevents deletion of messages older than 48 hours.

## Project documentation

- `docs/Current_Status_and_Architecture.md` — architecture and current status.
- `docs/Project_Instructions.md` — engineering and release workflow rules.
- `CHANGELOG.md` — chronological release history.
- `render.yaml` — declarative Render configuration.
