# CAM Telegram Bot

A modular Telegram bot built with Python, python-telegram-bot, Groq AI and Supabase, deployed on Render.

## Current release

- **Application version:** 2.8.0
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

## Wake-word natural-language actions (2.8.0)

- Start a message with `Cam`, `Hey Cam`, `Yo Cam`, `Yoo Cam`, `Okay Cam` or `Hi Cam` to ask Cam to perform an action in plain English.
- Examples: `Hey Cam, set a timer for 50 seconds`, `Cam, what's the weather in Matugga?`, `Yoo Cam, delete the last 5 messages`.
- The fast AI model classifies the request into a registered command, ordinary chat, clarification or ignore decision. It cannot execute arbitrary code or invent a command.
- Actions are dispatched through the existing command registry and middleware. Permission checks, rate limits, input validation and destructive-action confirmation remain in the actual command handlers.
- Normal private conversation remains available without a wake phrase. A wake phrase enables explicit action routing.

## Group and channel presence (2.8.0)

- Groups start in **quiet** mode. Cam ignores ordinary human-to-human conversation.
- Cam responds when directly addressed with a wake phrase, mentioned as `@DanielMacBot`, or when a user replies to one of Cam's messages.
- Admins can use `/cam_mode` in a group to select:
  - **Muted:** suppresses Cam's natural-language AI replies in the group. Slash commands remain available.
  - **Quiet:** direct address, mention or reply only (default).
  - **Selective:** also considers questions that explicitly mention Cam.
  - **Social:** considers question-like messages through an AI relevance classifier, with a three-minute per-chat response throttle. It should ignore unrelated human conversation.
- Only Telegram group administrators or the group creator can change the mode. Admin status is rechecked when a mode button is used.\n- Channel admins can DM Cam and use `/cam_mode @channelusername` to switch that channel between Muted and Quiet. Cam must be an administrator in the target channel so Telegram can verify the requesting admin. Channel posts never trigger Social mode or privileged commands.\n- Social mode can only inspect ordinary group questions if Telegram delivers those messages to the bot. If privacy mode is enabled, disable it with BotFather `/setprivacy` or make Cam a group administrator.
- Group mode settings are currently in process chat state and reset when the Render service restarts. Durable per-group settings are planned as a follow-up.
- Channel posts are silent unless the post begins with a Cam wake phrase or mentions the bot. Channel admins can configure Muted/Quiet from a private chat with `/cam_mode @channelusername`. Channel posts receive conversational replies only; privileged command execution is not enabled because Telegram channel-post updates do not reliably identify the human actor who published them.

## Image generation

- Image prompts are downloaded and validated server-side, then uploaded to Telegram.
- The unauthenticated Pollinations Classic endpoint is used when no key is configured and is subject to provider limits.
- For authenticated generation, add a secret `POLLINATIONS_API_KEY` to Render environment variables. Create a server-side secret key at https://enter.pollinations.ai/keys; never put it in source code or a public URL.
- HTTP authentication/balance errors, rate limits and prompt-policy rejections now produce distinct user-facing messages. Provider status and a sanitized error excerpt are recorded in logs.

## AI identity, context and memory boundaries

- Cam's identity and creator attribution are defined in the AI system prompt; runtime version is authoritative over conversation history.
- AI history is partitioned by Telegram user and chat. Legacy history without a known chat ID is retained but is not replayed into new chat-scoped conversations.
- The current Telegram chat title and type are passed as metadata, not instructions.
- Saved user profiles are injected into private-chat AI requests only; group conversations do not receive the user's private profile.
- Old assistant self-descriptions with stale versions or false creator claims are filtered before prompt construction.

## Command interaction and privacy

- Telegram's native bot-command menu sends a selected command immediately; the Bot API does not let a bot place arbitrary text into the user's composer. Bare argument-taking commands start a guided prompt.
- `/help` category listings provide interactive command buttons. Selecting one runs the command inside the bot and asks for missing details where needed.
- Pending command input is scoped to the initiating Telegram user and chat.
- `/personal`, `/update`, `/save`, `/saved` and `/unsave` are private-chat-only.
- `/saved` shows an interactive list of your latest 10 notes with Open and Delete actions. Deletion requires a separate confirmation; bare `/unsave` opens the same selector.

## Group moderation commands

- Reply to a message with `/delete` to remove that one message.
- `/delete 5`, `/purge 5` or `/clear 5` previews the five most recent eligible messages and requires an administrator to confirm.
- Bare `/delete`, `/purge` and `/clear` open inline count presets (5, 10, 20, 50 or 100). Typed forms and natural-language requests are also supported.
- Bulk requests require the requester to be a group administrator and the bot to have Delete Messages permission; permissions are rechecked when confirmed.
- Telegram does not provide bots with an API to retrieve arbitrary chat history. The bot can only select messages it has observed since its current process started; its in-memory selection index resets on restart. Whole-group deletion is unsupported, and Telegram prevents deletion of messages older than 48 hours.

## Project documentation

- `docs/Current_Status_and_Architecture.md` — architecture and current status.
- `docs/Project_Instructions.md` — engineering and release workflow rules.
- `CHANGELOG.md` — chronological release history.
- `render.yaml` — declarative Render configuration.
