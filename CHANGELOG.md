# Changelog

## [2.8.1] - 2026-12-23

- Fix channel-post handler registration for python-telegram-bot 22.8 by using `filters.UpdateType.CHANNEL_POST` instead of the removed constructor argument.
- Keep the existing quiet-by-default group and channel presence behavior unchanged.

## [2.8.0] - 2026-12-23

- Add Cam wake phrases including "Cam", "Hey Cam", "Yo Cam" and "Yoo Cam" at the start of a message.
- Add AI intent classification that can route natural-language requests to exact registered commands and their existing validation, permission and confirmation handlers.
- Keep normal private chat conversational; explicit wake phrases enable action routing.
- Make groups quiet by default: Cam only responds to direct wake phrases, @mentions and replies to Cam.
- Add admin-controlled group presence modes: muted, quiet, selective and social. Social mode considers question-like messages through an AI relevance gate and is throttled to one possible response per three minutes.
- Add channel-post handling that remains silent unless the post explicitly addresses Cam.
- Add /cam_mode with inline controls and administrator verification; channel admins can configure Muted/Quiet from private chat using /cam_mode @channelusername.
- Improve Pollinations image error diagnostics, return actionable messages for authentication, balance, rate-limit and policy errors, and support the optional POLLINATIONS_API_KEY for the authenticated generation endpoint.
- Add regression tests for wake phrases, quiet/muted group behavior, selective/social mode routing and command allow-list enforcement.
- Group presence selections are currently held in process chat state and reset when the service restarts; persistent group settings are a follow-up item. Channel posts are wake/mention-only and do not execute privileged actions because Telegram channel-post updates do not reliably identify the human actor.
- No database migration required.

## [2.7.0] - 2026-12-23

- Turn `/saved` into an interactive private-note browser with Open and Delete actions for the latest 10 notes.
- Add a confirmation step before deleting a note from the inline menu, with Cancel and Back-to-list actions.
- Make bare `/unsave` open the same selector instead of requiring users to find and type a note ID.
- Preserve explicit `/unsave <note_id>` for users who prefer direct command syntax.
- Re-check note ownership by loading the requesting user's notes before every view or delete action; callbacks are private-chat-only and user-scoped.
- Add regression coverage for owner-scoped note selection buttons.
- No database migration required.

## [2.6.9] - 2026-12-23

- Add inline count-selection buttons to bare `/delete`, `/purge` and `/clear` commands (5, 10, 20, 50 and 100).
- Keep typed count forms such as `/delete 5`, `/delete last 5`, `/purge 10` and natural-language “delete the last 5 messages”.
- Exclude slash commands from the tracked deletion target index so invoking commands cannot be selected by a later button action.
- Continue to preview the target count and require explicit confirmation, with requester and bot permissions rechecked at execution.
- Add regression coverage for the menu count parser and tracked-message selection.
- No database migration required.

All notable changes are documented here. Every change merged into main must increment the application version in bot/version.py.

## [2.6.8] - 2026-12-23

- Extend `/delete` to accept a message count while preserving reply-to-delete behavior.
- Add `/purge` and `/clear` with guided count prompts, a preview and explicit confirmation/cancellation.
- Track a bounded set of recent group messages delivered to the bot; bulk actions exclude the invoking command, enforce the 48-hour Telegram limit, and re-check administrator permissions at confirmation.
- Explicitly reject whole-chat history deletion because Telegram Bot API does not expose arbitrary message history.
- Add tests for count parsing and recent-message selection.

All notable changes are documented here. Every change merged into main must increment the application version in bot/version.py.

## [2.6.7] - 2026-12-23

- Add guided argument prompts for common commands when users select bare commands from Telegram's command menu.
- Turn `/help` command listings into interactive buttons that run commands through the standard middleware and prompt for missing arguments.
- Scope pending command input to the initiating user and chat.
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
