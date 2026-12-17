"""Checks that run over every word: no giveaways, and only one right answer."""

import random

import pytest
from sqlalchemy import select

from app.config import WEAK_BELOW_DAYS
from app.db.engine import get_session_factory
from app.db.models import Schedule, Term
from app.seeding.seed import seed_database
from app.study.grading import grade_typed
from app.study.questions import build_question, can_ask, choose_mode
from app.study.wordbank import WordBank, meaning_stems
from app.study.wordforms import (
    BLANK,
    blank_sentence,
    gives_away,
    hide_word,
    is_inflection,
    one_typo_apart,
)
from app.tests.conftest import empty_database
from app.textnorm import word_key

RARE = {"adverb", "preposition"}  # too few words to stay within the part of speech


@pytest.fixture(scope="module")
def bank():
    empty_database()
    with get_session_factory()() as session:
        seed_database(session)
        return WordBank(session)


def every_meaning(bank):
    for entry in bank.entries.values():
        for meaning in entry.meanings:
            yield entry, meaning


def test_no_choice_question_has_two_right_answers(bank):
    random.seed(1)
    checked = 0
    for entry, meaning in every_meaning(bank):
        # The word itself and others on the list that could also be right.
        too_close = {
            e.term_id
            for e in bank.entries.values()
            if e is not entry and bank.near_synonyms(entry, e)
        }
        for _ in range(3):
            options = bank.wrong_options(entry, meaning.pos)
            assert len({e.term_id for e, _ in options}) == 3, entry.word
            for other, shown in options:
                assert other.term_id != entry.term_id
                assert other.term_id not in too_close, (entry.word, other.word)
                # No meaningful word in common, so neither definition fits the other.
                assert meaning_stems(meaning.definition).isdisjoint(meaning_stems(shown.definition))
                if meaning.pos not in RARE:
                    assert shown.pos == meaning.pos
            checked += 1
    assert checked == 1949 * 3


@pytest.mark.parametrize("mode", ["choose_meaning", "choose_word", "type_word", "choose_synonym"])
def test_no_prompt_contains_its_answer(bank, mode):
    for entry, meaning in every_meaning(bank):
        if not can_ask(bank, entry, meaning, mode):
            continue
        question = build_question(bank, entry.term_id, meaning, mode)
        if mode == "choose_meaning":
            assert word_key(meaning.definition) not in word_key(question.prompt)
            continue
        if mode == "choose_synonym":
            right = next(o["text"] for o in question.options if o["term_id"] == entry.term_id)
            assert not any(gives_away(part.strip(","), entry.word) for part in right.split())
            continue
        assert question.prompt.strip(f"{BLANK} .,;"), entry.word
        for token in question.prompt.replace(BLANK, " ").split():
            assert not gives_away(token.strip(".,;:()'\"“”"), entry.word), (entry.word, token)


def test_every_typed_question_has_its_definition_and_a_clean_sentence(bank):
    for entry, meaning in every_meaning(bank):
        question = build_question(bank, entry.term_id, meaning, "type_word")
        assert question.prompt == hide_word(meaning.definition, entry.word)
        assert BLANK in question.sentence, entry.word
        for token in question.sentence.replace(BLANK, " ").split():
            token = word_key(token.strip(".,;:!?()'\"“”"))
            # "under" in a sentence about "underscore" isn't a clue.
            if not (entry.key.startswith(token) or entry.key.endswith(token)):
                assert not gives_away(token, entry.word), (entry.word, token)
        # The form in the blank is right, and so is the word itself.
        for typed in (question.sentence_form, entry.word):
            verdict, _ = grade_typed(bank, entry.term_id, typed, question.sentence_form)
            assert verdict == "correct", (entry.word, typed)


def test_strong_words_get_the_definition_alone(bank):
    entry = next(iter(bank.entries.values()))
    question = build_question(
        bank, entry.term_id, entry.meanings[0], "type_word", with_sentence=False
    )
    assert (question.prompt, question.sentence) == (entry.meanings[0].definition, None)


def test_no_synonym_question_has_two_right_answers(bank):
    random.seed(2)
    words = set()
    for entry, meaning in every_meaning(bank):
        if not can_ask(bank, entry, meaning, "choose_synonym"):
            continue
        words.add(entry.term_id)
        question = build_question(bank, entry.term_id, meaning, "choose_synonym")
        texts = {o["term_id"]: o["text"] for o in question.options}
        assert len(set(texts.values())) == 4, entry.word
        assert set(texts.pop(entry.term_id).split(", ")) <= set(meaning.synonyms)
        for other_id, text in texts.items():
            assert {word_key(t) for t in text.split(", ")}.isdisjoint(entry.synonyms), entry.word
            assert meaning_stems(text).isdisjoint(entry.stems), (entry.word, text)
            assert bank.clearly_different(entry, bank.entries[other_id])
    assert len(words) > 1300


def test_a_definition_that_names_its_word_is_not_among_meanings_to_choose(db):
    """None of the standard definitions do, but one you write yourself might."""
    libel = db.scalar(select(Term).where(Term.word == "libel"))
    libel.senses[0].definition = "a libelous statement"
    db.flush()
    bank = WordBank(db)
    entry = bank.entries[libel.id]
    assert not can_ask(bank, entry, entry.meanings[0], "choose_meaning")
    assert can_ask(bank, entry, entry.meanings[0], "type_word")
    assert choose_mode(None, lambda mode: mode != "choose_meaning") == "choose_word"


def test_exactly_one_option_is_right(bank):
    entry = next(iter(bank.entries.values()))
    for mode in ("choose_meaning", "choose_word"):
        question = build_question(bank, entry.term_id, entry.meanings[0], mode)
        assert len(question.options) == 4
        assert [o["term_id"] for o in question.options].count(entry.term_id) == 1


def test_confused_words_come_first_unless_they_could_be_right(bank):
    by_word = {e.word: e for e in bank.entries.values()}
    libel, slander, modicum = by_word["libel"], by_word["slander"], by_word["modicum"]
    for _ in range(10):
        options = bank.wrong_options(libel, "noun", {modicum.term_id, slander.term_id})
        assert modicum.term_id in {e.term_id for e, _ in options}
        assert slander.term_id not in {e.term_id for e, _ in options}


def test_question_type_follows_strength():
    def modes(stability, possible=lambda mode: True):
        schedule = Schedule(stability=stability)
        return {choose_mode(schedule, possible) for _ in range(300)}

    assert choose_mode(None) == "choose_meaning"
    assert modes(WEAK_BELOW_DAYS - 0.1) == {"choose_meaning", "choose_word"}
    assert modes(WEAK_BELOW_DAYS) == modes(30) == {"type_word"}
    assert modes(31) == {"type_word", "choose_meaning", "choose_synonym"}
    assert modes(31, lambda m: m != "choose_synonym") == {"type_word", "choose_meaning"}


@pytest.mark.parametrize(
    ("text", "word", "expected"),
    [
        ("a naive or simple act", "naivete", "a ____ or simple act"),
        ("to make bitter; cause to feel bitterness", "embitter",
         "to make ____; cause to feel ____"),
        ("made ad hoc, for one use", "ad hoc", "made ____, for one use"),
        ("Label or brand", "label", "____ or brand"),
        ("lacking money", "penurious", "lacking money"),
    ],
)  # fmt: skip
def test_hiding_a_word(text, word, expected):
    assert hide_word(text, word) == expected


def test_typos_and_endings():
    assert all(
        one_typo_apart("obdurate", t) for t in ("obdurat", "obduratte", "obdurote", "obudrate")
    )
    assert not any(one_typo_apart("obdurate", t) for t in ("obdurate", "obdura", "abdurote"))
    pairs = [
        ("thrifty", "thriftily"),
        ("abate", "abating"),
        ("abet", "abetted"),
        ("decry", "decried"),
        ("caustic", "caustically"),
        ("traipsing", "traipse"),
    ]
    assert all(is_inflection(a, b) and is_inflection(b, a) for a, b in pairs)
    assert not is_inflection("content", "contend")


@pytest.mark.parametrize(
    ("sentence", "word", "text", "form"),
    [
        ("He spent thriftily.", "thrifty", "He spent ____.", "thriftily"),
        ("He was dogged by doubt.", "dog", "He was ____ by doubt.", "dogged"),
        ("It was an ad hoc fix.", "ad hoc", "It was an ____ fix.", "ad hoc"),
        ("Anyone could imitate it, so it is not inimitable.", "inimitable",
         "Anyone could ____ it, so it is not ____.", "inimitable"),
    ],
)  # fmt: skip
def test_blanking_a_sentence(sentence, word, text, form):
    blanked = blank_sentence(sentence, word)
    assert (blanked.text, blanked.form) == (text, form)


def test_a_sentence_without_the_word_is_not_used():
    assert blank_sentence("Nothing to see here.", "libel") is None
