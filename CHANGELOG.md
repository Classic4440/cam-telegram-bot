# Changelog

All notable changes are documented here. Every change merged into main must increment the application version in bot/version.py.

## [2.6.8] - 2026-12-23

- Add interactive count presets (5, 10, 20, 50 and 100) to `/delete`, `/purge` and `/clear`.
- Show the selected message count and require an explicit confirmation before bulk deletion.
- Register the bounded group-message tracker before command handlers; exclude slash commands from deletion targets.
- Re-check both requester administrator status and the bot's Delete Messages permission at confirmation time.
- Retain per-message deletion attempts and report successful and failed deletions separately.
- Reject requests to clear an entire group history and explain Telegram's Bot API limitations.
- Add tests for count parsing, history limits, selection ordering and stale-message filtering.
- No database migration required; tracked message IDs are held in memory and reset when the process restarts.

## [2.6.7] - 2026-12-23

- Add guided argument prompts for common commands when users select bare commands from Telegram's command menu.
- Turn `/help` command listings into interactive buttons that run commands through the standard middleware and prompt for missing arguments.
- Scope pending command input to the initiating user and Telegram chat.
- Restrict `/personal`, `/update`, `/save`, `/saved` and `/unsave` to private chats; fail closed if chat context is unavailable.
- Download and validate generated image bytes server-side, then upload the file to Telegram instead of passing a remote URL to Telegram's fetcher.
- Add regression tests for guided command flow, privacy boundaries and image uploads.


All notable changes are documented here. Every change merged into main must increment the application version in bot/version.py.

## [2.6.6] - 2026-12-23

- Establish Cam's canonical identity and DanielMac creator attribution in the AI system prompt.
- Inject current Telegram chat type and title as runtime context.
- Filter obsolete bot self-descriptions and false creator claims from prior assistant history.
- Partition AI conversation history by Telegram user and chat; add an additive Supabase migration.
- Prevent private saved user profiles from being included in group-chat AI prompts.
- Add regression tests for identity, stale-history filtering, chat isolation and group profile privacy.


## [2.6.5] - 2026-12-23

- Fix the Render version gate to fetch first-parent history from the canonical HTTPS repository URL.
- Remove dependency on an `origin` remote, which is not configured in Render's build checkout.
- Update README and release documentation.

## [2.6.4] - 2026-12-23

- Fix the Render version gate when the build starts from a shallow Git checkout.
- Automatically deepen Git history before reading the first-parent version.
- Correct README deployment-enforcement instructions and update release documentation.

## [2.6.3] - 2026-12-23

- Establish mandatory semantic version increments for every repository update.
- Add a Render build-time version gate.
- Document squash-merge release workflow, release checklist and README maintenance requirements.
- Update declarative Render build configuration.

## [2.6.2] - Previous release

- Telegram command and callback handling improvements.
- Durable reminder persistence and startup restoration.
- AI response cleanup and command-registry prompt improvements.
- Supabase service-role key validation and private persistence configuration.
