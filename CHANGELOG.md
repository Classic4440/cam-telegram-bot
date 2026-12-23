# Changelog

## [2.6.6] - 2026-12-23

- Establish Cam's canonical identity and DanielMac creator attribution in the AI system prompt.
- Inject current Telegram chat type and title as runtime context.
- Filter obsolete bot self-descriptions and false creator claims from prior assistant history.
- Partition AI conversation history by Telegram user and chat; add an additive Supabase migration.
- Prevent private saved user profiles from being included in group-chat AI prompts.
- Add regression tests for identity, stale-history filtering, chat isolation and group profile privacy.


All notable changes are documented here. Every change merged into `main`, including documentation-only changes, must increment the application version in `bot/version.py`.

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
