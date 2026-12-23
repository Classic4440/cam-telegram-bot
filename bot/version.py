"""Application version and release notes."""

__version__ = "2.6.6"

RELEASE_NOTES = (
    "Corrected Cam's authoritative identity and creator attribution; injects live Telegram chat "
    "metadata; filters obsolete self-identification replies; isolates AI history by user and chat; "
    "and prevents private user profiles from being injected into group conversations. Adds the "
    "chat-scoped history migration and regression coverage."
)
