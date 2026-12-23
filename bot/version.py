"""Application version and release notes."""

__version__ = "2.6.4"

RELEASE_NOTES = (
    "Fixed the Render version gate for shallow Git checkouts by deepening repository history "
    "before reading the first-parent version. Updated release documentation and deployment "
    "verification guidance. Retains all features from 2.6.3."
)
