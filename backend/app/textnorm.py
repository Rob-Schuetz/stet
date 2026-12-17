"""Text helpers shared by the seed loader and the API."""

import re
import unicodedata


def clean(text: str) -> str:
    """Trim, and collapse runs of whitespace to single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def word_key(word: str) -> str:
    """The form used to decide whether two entries are the same word.

    Ignores case, accents and extra spaces, so "Ad  Hoc" matches "ad hoc".
    """
    decomposed = unicodedata.normalize("NFKD", clean(word))
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
