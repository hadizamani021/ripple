"""Shared exception types."""


class RippleError(Exception):
    """Raised for user-facing failures (bad git ref, not a git repo, etc.)."""
