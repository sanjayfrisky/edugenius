"""Text cleaning utilities for extracted PDF pages."""

import re


def clean_page_text(raw_text: str) -> str:
    """Normalize whitespace, line breaks, and control characters in PDF text."""
    if not raw_text:
        return ""

    # Remove null bytes and non-printable control characters (keep \n and \t).
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", raw_text)
    # Normalize Windows/Mac line endings to \n.
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse horizontal whitespace (spaces/tabs) on each line.
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    # Strip trailing spaces on each line.
    cleaned = "\n".join(line.strip() for line in cleaned.split("\n"))
    # Collapse 3+ consecutive newlines into 2 (paragraph break).
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()
