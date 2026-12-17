"""Build questions."""

import random
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.config import STRONG_ABOVE_DAYS, STRONG_TYPED_SHARE, WEAK_BELOW_DAYS
from app.db.models import Question, ReviewLog, Schedule, Term
from app.study.wordbank import Meaning, WordBank
from app.study.wordforms import hide_word

Mode = Literal["choose_meaning", "choose_word", "type_word"]


def choose_mode(schedule: Schedule | None, word: str, meaning: Meaning) -> Mode:
    """Questions get harder as a word gets stronger."""
    if schedule is None or schedule.stability is None:
        mode = "choose_meaning"
    elif schedule.stability < WEAK_BELOW_DAYS:
        mode = random.choice(["choose_meaning", "choose_word"])
    elif schedule.stability <= STRONG_ABOVE_DAYS or random.random() < STRONG_TYPED_SHARE:
        return "type_word"
    else:
        mode = "choose_meaning"
    # A definition that contains its own word would point to itself among the options.
    if hide_word(meaning.definition, word) != meaning.definition:
        return "choose_word"
    return mode


def build_question(
    bank: WordBank, term_id: int, meaning: Meaning, mode: Mode, confused_with: Iterable[int] = ()
) -> Question:
    entry = bank.entries[term_id]
    question = Question(term_id=term_id, sense_id=meaning.sense_id, mode=mode, options=[])
    if mode == "choose_meaning":
        question.prompt = entry.word
    else:
        question.prompt = hide_word(meaning.definition, entry.word)
    if mode != "type_word":
        options = [(entry, meaning), *bank.wrong_options(entry, meaning.pos, confused_with)]
        random.shuffle(options)
        question.options = [
            {"text": m.definition if mode == "choose_meaning" else e.word, "term_id": e.term_id}
            for e, m in options
        ]
    return question


def _confusions(db: Session, term_ids: list[int]) -> dict[int, set[int]]:
    """Words that have been mixed up with each of these, in either direction."""
    correction = aliased(ReviewLog)
    pairs = db.execute(
        select(ReviewLog.term_id, ReviewLog.confused_with_id)
        .outerjoin(correction, correction.overrides_id == ReviewLog.id)
        .where(ReviewLog.confused_with_id.is_not(None), correction.id.is_(None))
    ).all()
    mixed_up = defaultdict(set)
    for a, b in pairs:
        mixed_up[a].add(b)
        mixed_up[b].add(a)
    return {term_id: mixed_up[term_id] for term_id in term_ids}


def questions_for(db: Session, terms: list[Term], source: str = "today") -> list[Question]:
    """One question per word, about the meaning that has been asked least."""
    if not terms:
        return []
    bank = WordBank(db)
    ids = [term.id for term in terms]
    asked = Counter(
        dict(
            db.execute(
                select(ReviewLog.sense_id, func.count())
                .where(ReviewLog.term_id.in_(ids), ReviewLog.overrides_id.is_(None))
                .group_by(ReviewLog.sense_id)
            ).all()
        )
    )
    confusions = _confusions(db, ids)
    questions = []
    for term in terms:
        meaning = min(bank.entries[term.id].meanings, key=lambda m: asked[m.sense_id])
        mode = choose_mode(term.schedule, term.word, meaning)
        question = build_question(bank, term.id, meaning, mode, confusions[term.id])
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
    confused_with = _confusions(db, [question.term_id])[question.term_id]
    again = build_question(bank, question.term_id, meaning, question.mode, confused_with)
    again.source = question.source
    db.add(again)
    db.flush()
    return again
