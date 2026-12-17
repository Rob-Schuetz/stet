"""Grade a typed answer."""

from typing import Literal

from app.study.wordbank import WordBank
from app.study.wordforms import is_inflection, one_typo_apart
from app.textnorm import word_key

Verdict = Literal["correct", "typo", "other_form", "near_miss", "wrong"]
MIN_LENGTH_FOR_TYPOS = 6


def grade_typed(
    bank: WordBank, term_id: int, typed: str, sentence_form: str | None = None
) -> tuple[Verdict, int | None]:
    """The verdict, and the id of the other word that was typed, if there is one.

    When the question came with a sentence, the form that fits its blank is as
    right as the word itself.
    """
    answer = bank.entries[term_id]
    key = word_key(typed)
    if key == answer.key or (sentence_form and key == word_key(sentence_form)):
        return "correct", None
    other = bank.by_key.get(key)
    if other is None:
        # A slip is only forgiven when it doesn't spell another word on the list.
        if len(answer.key) >= MIN_LENGTH_FOR_TYPOS and one_typo_apart(key, answer.key):
            return "typo", None
        if is_inflection(key, answer.key):
            return "other_form", None
    if key in answer.synonyms or (other and bank.near_synonyms(answer, other)):
        return "near_miss", other.term_id if other else None
    return "wrong", other.term_id if other else None
