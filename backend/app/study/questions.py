"""Build questions."""

import random
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.config import STRONG_ABOVE_DAYS, STRONG_TYPED_SHARE, WEAK_BELOW_DAYS
from app.db.models import Question, ReviewLog, Schedule, Term
from app.study.wordbank import Entry, Meaning, WordBank
from app.study.wordforms import blank_sentence, hide_word

Mode = Literal["choose_meaning", "choose_word", "type_word", "choose_synonym"]


def can_ask(bank: WordBank, entry: Entry, meaning: Meaning, mode: Mode | Literal["match"]) -> bool:
    if mode in ("choose_meaning", "match"):
        # A definition that names its own word would stand out among the others.
        return hide_word(meaning.definition, entry.word) == meaning.definition
    if mode == "choose_synonym":
        return bool(bank.usable_synonyms(entry, meaning))
    return True


def is_strong(schedule: Schedule | None) -> bool:
    return bool(schedule and schedule.stability and schedule.stability > STRONG_ABOVE_DAYS)


def choose_mode(
    schedule: Schedule | None, possible: Callable[[Mode], bool] = lambda mode: True
) -> Mode:
    """Questions get harder as a word gets stronger."""
    modes: list[Mode]
    if schedule is None or schedule.stability is None:
        modes = ["choose_meaning"]
    elif schedule.stability < WEAK_BELOW_DAYS:
        modes = ["choose_meaning", "choose_word"]
    elif not is_strong(schedule) or random.random() < STRONG_TYPED_SHARE:
        modes = ["type_word"]
    else:
        modes = ["choose_meaning", "choose_synonym"]
    return random.choice([mode for mode in modes if possible(mode)] or ["choose_word"])


def build_question(
    bank: WordBank,
    term_id: int,
    meaning: Meaning,
    mode: Mode,
    confused_with: Iterable[int] = (),
    with_sentence: bool = True,
) -> Question:
    entry = bank.entries[term_id]
    question = Question(term_id=term_id, sense_id=meaning.sense_id, mode=mode)
    options: list[tuple[Entry, str]] = []
    if mode in ("choose_meaning", "choose_synonym"):
        question.prompt = entry.word
    else:
        question.prompt = hide_word(meaning.definition, entry.word)

    if mode == "choose_synonym":
        options = bank.synonym_options(entry, meaning, confused_with)
    elif mode == "type_word":
        blanked = [blank_sentence(text, entry.word) for text in meaning.examples]
        usable = [sentence for sentence in blanked if sentence]
        if with_sentence and usable:
            sentence = random.choice(usable)
            question.sentence, question.sentence_form = sentence.text, sentence.form
    else:
        wrong = bank.wrong_options(entry, meaning.pos, confused_with)
        options = [
            (e, m.definition if mode == "choose_meaning" else e.word)
            for e, m in [(entry, meaning), *wrong]
        ]
    random.shuffle(options)
    question.options = [{"text": text, "term_id": e.term_id} for e, text in options]
    return question


def _confusions(db: Session) -> dict[int, set[int]]:
    """Words that have been mixed up with each other, in either direction."""
    correction = aliased(ReviewLog)
    pairs = db.execute(
        select(ReviewLog.term_id, ReviewLog.confused_with_id)
        .outerjoin(correction, correction.overrides_id == ReviewLog.id)
        .where(ReviewLog.confused_with_id.is_not(None), correction.id.is_(None))
    )
    mixed_up = defaultdict(set)
    for a, b in pairs:
        mixed_up[a].add(b)
        mixed_up[b].add(a)
    return mixed_up


def _times_asked(db: Session, terms: list[Term]) -> Counter[int]:
    """Meaning -> number of answers."""
    rows = db.execute(
        select(ReviewLog.sense_id, func.count())
        .where(ReviewLog.term_id.in_([t.id for t in terms]), ReviewLog.overrides_id.is_(None))
        .group_by(ReviewLog.sense_id)
    )
    return Counter(dict(rows.all()))


def questions_for(
    db: Session, bank: WordBank, terms: list[Term], source: str = "today", mode: Mode | None = None
) -> list[Question]:
    """One question per word, about the meaning that has been asked least.

    Without a mode, the word's strength decides. With one, words that can't be
    asked that way are left out.
    """
    asked = _times_asked(db, terms)
    confusions = _confusions(db)
    questions = []
    for term in terms:
        entry = bank.entries[term.id]
        meanings = [m for m in entry.meanings if mode is None or can_ask(bank, entry, m, mode)]
        if not meanings:
            continue
        meaning = min(meanings, key=lambda m: asked[m.sense_id])
        possible = {
            m
            for m in ("choose_meaning", "choose_word", "type_word", "choose_synonym")
            if can_ask(bank, entry, meaning, m)
        }
        question = build_question(
            bank,
            term.id,
            meaning,
            mode or choose_mode(term.schedule, possible.__contains__),
            confusions[term.id],
            # Strong words get the definition alone, as a harder test.
            with_sentence=not is_strong(term.schedule),
        )
        question.source = source
        questions.append(question)
    db.add_all(questions)
    db.flush()
    return questions


def ask_again(db: Session, question: Question) -> Question:
    """The same word and kind of question, with fresh options."""
    bank = WordBank(db)
    meaning = next(
        m for m in bank.entries[question.term_id].meanings if m.sense_id == question.sense_id
    )
    confused_with = _confusions(db)[question.term_id]
    again = build_question(bank, question.term_id, meaning, question.mode, confused_with)
    again.source = question.source
    db.add(again)
    db.flush()
    return again


def match_boards(
    db: Session, bank: WordBank, terms: list[Term], n_boards: int, pairs: int
) -> list[list[Question]]:
    """Sets of words to pair with their meanings.

    Within a board every word is clearly different from every other, so each
    meaning fits only one word. `terms` should hold spares, because a word that
    fits no board is left out.
    """
    asked = _times_asked(db, terms)
    boards: list[list[tuple[Entry, Meaning]]] = [[] for _ in range(n_boards)]
    for term in terms:
        entry = bank.entries[term.id]
        meanings = [m for m in entry.meanings if can_ask(bank, entry, m, "match")]
        if not meanings:
            continue
        meaning = min(meanings, key=lambda m: asked[m.sense_id])
        for board in boards:
            if len(board) < pairs and all(bank.clearly_different(entry, e) for e, _ in board):
                board.append((entry, meaning))
                break
        if all(len(board) == pairs for board in boards):
            break

    result = []
    for board in boards:
        if len(board) < 2:  # a small deck can run out
            continue
        options = [{"text": m.definition, "term_id": e.term_id} for e, m in board]
        random.shuffle(options)
        random.shuffle(board)
        result.append(
            [
                Question(
                    term_id=entry.term_id,
                    sense_id=meaning.sense_id,
                    mode="match",
                    prompt=entry.word,
                    options=options,
                    source="study",
                )
                for entry, meaning in board
            ]
        )
    db.add_all(question for board in result for question in board)
    db.flush()
    return result
