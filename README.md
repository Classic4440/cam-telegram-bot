# CAM Telegram Bot

A modular Telegram bot built with Python, python-telegram-bot, Groq AI and Supabase, deployed on Render.

## Current release

- **Application version:** 2.6.3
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

The Render Build Command must be:

```sh
python scripts/check_version_bump.py && pip install -r requirements.txt
```

The checker compares the release commit's version with its first parent. It fails the build if the version is unchanged, lower, malformed, or cannot be verified. Release changes must be squash-merged into one commit so the gate compares the complete release against the previous release.

**One-time Render setting:** update the existing service's Build Command in the Render dashboard to the command above. `render.yaml` is updated too, but an existing manually configured Render service does not automatically adopt it unless it is managed by a Blueprint. Until the dashboard setting is changed, the checker is in the repository but is not yet enforced by the live service.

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

## Project documentation

- `docs/Current_Status_and_Architecture.md` — architecture and current status.
- `docs/Project_Instructions.md` — engineering and release workflow rules.
- `CHANGELOG.md` — chronological release history.
- `render.yaml` — declarative Render configuration.
