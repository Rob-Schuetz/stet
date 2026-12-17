"""Decide when two words are forms of each other."""

import re
from dataclasses import dataclass

from app.textnorm import word_key

BLANK = "____"

_TOKEN = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_PREFIXES = ("inter", "dis", "mis", "non", "un", "in", "im", "ir", "il", "re", "em", "en", "de")
# Related words that the rule below is too careful to catch.
_IRREGULAR = {
    ("abbey", "abbess"), ("chaplain", "chapel"), ("err", "error"), ("erroneous", "error"),
    ("implicate", "imply"), ("pertinacious", "tenaciously"), ("propriety", "proper"),
    ("recluse", "seclusion"), ("effeminate", "feminine"),
}  # fmt: skip


def _shared_start(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b, strict=False):
        if x != y:
            break
        n += 1
    return n


def _same_start(a: str, b: str) -> bool:
    short, long = sorted((a, b), key=len)
    if len(short) >= 4 and long.startswith(short):
        return True
    shared = _shared_start(a, b)
    return shared >= 5 and shared >= len(short) - 3


def _with_and_without_prefix(word: str) -> list[str]:
    for prefix in _PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 5:
            return [word, word[len(prefix) :]]
    return [word]


def gives_away(token: str, word: str) -> bool:
    """Would seeing `token` hint at `word`? Deliberately broad."""
    token, word = word_key(token), word_key(word)
    if token == word or (word, token) in _IRREGULAR:
        return True
    if len(token) < 4 or len(word) < 4:
        return False
    if any(
        _same_start(a, b)
        for a in _with_and_without_prefix(token)
        for b in _with_and_without_prefix(word)
    ):
        return True
    # compounds, such as "sure" in "cocksure"
    singular = token.removesuffix("s")
    return len(singular) >= 4 and singular != "able" and word.endswith(singular)


def hide_word(text: str, word: str) -> str:
    """Blank out a word, and close forms of it, wherever they appear in a text."""
    parts = word.split()
    if len(parts) > 1:
        text = re.sub(rf"\b{re.escape(word)}\b", BLANK, text, flags=re.IGNORECASE)
    return _TOKEN.sub(
        lambda m: BLANK if any(gives_away(m[0], part) for part in parts) else m[0], text
    )


def inflections(word: str) -> set[str]:
    """Regular endings: plurals, tenses, -ing and -ly."""
    forms = {word + end for end in ("s", "es", "ed", "d", "ing", "ly")}
    if word.endswith("y"):
        forms |= {word[:-1] + end for end in ("ies", "ied", "ily")}
    if word.endswith("e"):
        forms |= {word[:-1] + "ing", word[:-1] + "y"}
    if word.endswith("ic"):
        forms.add(word + "ally")
    if re.search(r"[aeiou][bdgklmnprt]$", word):
        forms |= {word + word[-1] + end for end in ("ed", "ing")}
    return forms


def is_inflection(a: str, b: str) -> bool:
    """True when one word is the other with a regular ending."""
    a, b = word_key(a), word_key(b)
    return a != b and (a in inflections(b) or b in inflections(a))


def one_typo_apart(a: str, b: str) -> bool:
    """One letter added, missing, wrong, or two neighbors swapped."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = _shared_start(a, b)
    if len(a) == len(b):
        swapped = a[i : i + 2] == b[i : i + 2][::-1] and a[i + 2 :] == b[i + 2 :]
        return swapped or a[i + 1 :] == b[i + 1 :]
    short, long = sorted((a, b), key=len)
    return short[i:] == long[i + 1 :]


# Notes that ended up at the end of a few example sentences in the source decks.
_STRAY_NOTE = re.compile(
    r"\s+(?:This word has other definitions|(?:noun|verb|adjective|adverb):).*$"
)


@dataclass(frozen=True)
class BlankedSentence:
    text: str
    # The word as the sentence uses it, such as "thriftily" for "thrifty".
    form: str


def blank_sentence(sentence: str, word: str) -> BlankedSentence | None:
    """Blank out a word in its example sentence, whatever form it takes there.

    None when the sentence doesn't use the word.
    """
    sentence = _STRAY_NOTE.sub("", sentence)
    exact = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)
    if match := exact.search(sentence):
        form = match[0]
    else:
        tokens = _TOKEN.findall(sentence)
        forms = [t for t in tokens if is_inflection(t, word)]
        related = [t for t in tokens if gives_away(t, word)]
        if forms:
            form = forms[0]
        elif related:
            form = max(related, key=lambda t: _shared_start(word_key(t), word_key(word)))
        else:
            return None

    def hide(match: re.Match[str]) -> str:
        token, key = match[0], word_key(match[0])
        if key == word_key(form) or is_inflection(token, word):
            return BLANK
        # "under" isn't a clue to "underscore", but "imitate" is one to "inimitable".
        part_of_word = word_key(word).startswith(key) or word_key(word).endswith(key)
        return BLANK if gives_away(token, word) and not part_of_word else token

    return BlankedSentence(text=_TOKEN.sub(hide, exact.sub(BLANK, sentence)), form=form)
