"""Input normalization and validation constants."""

VALID_DIFFICULTIES = ("Beginner", "Intermediate", "Advanced")
MAX_LECTURE_CHARS = 9000


def normalize_difficulty(difficulty: str | None) -> str:
    """Return a valid difficulty level, defaulting to Beginner."""
    if difficulty in VALID_DIFFICULTIES:
        return difficulty
    return "Beginner"
