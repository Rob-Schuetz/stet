"""Today's counts, study sessions, answers, the quick sort and study settings."""

import math
import random
import uuid
from datetime import date, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.engine import get_db
from app.db.models import Question, ReviewLog, Schedule, Sense, StudySettings, Term
from app.routers.terms import StrictModel, TermOut, load_term, term_out
from app.study import clock
from app.study.grading import grade_typed
from app.study.questions import Mode, ask_again, can_ask, match_boards, questions_for
from app.study.scheduling import clear_unchecked, rebuild_schedule, schedule_known_checks
from app.study.today import (
    new_words_in_line,
    plan_today,
    streak,
    words_studied_since,
    words_to_study,
)
from app.study.wordbank import WordBank
from app.textnorm import clean

router = APIRouter(tags=["study"])

AGAIN, HARD, GOOD = 1, 2, 3
KEEP_QUESTIONS = timedelta(days=3)
SORT_BATCH = 50


# --- Today ----------------------------------------------------------------


class TodayOut(BaseModel):
    due: int
    new: int
    done: int
    postponed: int
    new_words_paused: bool
    due_tomorrow: int
    streak: int
    unsorted: int


def _unsorted():
    """New words from the decks that the quick sort hasn't shown yet."""
    return new_words_in_line().where(Term.triage.is_(None), Term.queued_at.is_(None))


@router.get("/today")
def today(db: Session = Depends(get_db)) -> TodayOut:
    moment = clock.now()
    day = clock.study_day(moment)
    tomorrow, day_after = (clock.day_start(day + timedelta(days=n)) for n in (1, 2))
    plan = plan_today(db, moment)
    due_tomorrow = db.scalar(
        select(func.count())
        .select_from(Schedule)
        .join(Schedule.term)
        .where(Schedule.due >= tomorrow, Schedule.due < day_after, ~Term.suspended)
    )
    return TodayOut(
        due=len(plan.reviews),
        new=len(plan.new),
        done=words_studied_since(db, clock.day_start(day)),
        postponed=plan.postponed,
        new_words_paused=plan.new_words_paused,
        due_tomorrow=(due_tomorrow or 0) + plan.postponed,
        streak=streak(db, moment),
        unsorted=db.scalar(select(func.count()).select_from(_unsorted().subquery())) or 0,
    )


# --- Sessions and questions -----------------------------------------------


class QuestionOut(BaseModel):
    """What the browser gets. It says nothing about the answer."""

    id: uuid.UUID
    mode: Mode
    prompt: str
    pos: str
    options: list[str]
    # Typed questions: an example with the word blanked out, under the definition.
    sentence: str | None


class StudyIn(StrictModel):
    """What to pull for the Study screen."""

    count: Annotated[int, Field(ge=1, le=5000)]
    # Leave out for every word.
    deck_id: int | None = None
    # "mixed" goes by each word's strength, like the daily review.
    mode: Literal["mixed", "match"] | Mode = "mixed"
    # Matching: how many pairs to show at a time.
    pairs: Annotated[int, Field(ge=4, le=10)] = 6


class MatchWord(BaseModel):
    id: uuid.UUID  # the question's id
    word: str


class MatchBoard(BaseModel):
    words: list[MatchWord]
    meanings: list[str]


class SessionOut(BaseModel):
    questions: list[QuestionOut] = []
    # Only for matching, which has boards instead of questions.
    boards: list[MatchBoard] = []


class HintOut(BaseModel):
    first_letter: str
    letters: int


def _question_out(question: Question, pos: str) -> QuestionOut:
    return QuestionOut(
        id=question.id,
        mode=question.mode,
        prompt=question.prompt,
        pos=pos,
        options=[option["text"] for option in question.options],
        sentence=question.sentence,
    )


@router.post("/sessions")
def start_session(study: StudyIn | None = None, db: Session = Depends(get_db)) -> SessionOut:
    """Questions for a session.

    With no body, everything left to review today. Safe to call again: words
    already answered today are left out. With a count, that many words from the
    whole list, whether or not they are due. For matching, the count is rounded
    up to fill the last board.
    """
    moment = clock.now()
    db.execute(delete(Question).where(Question.created_at < moment - KEEP_QUESTIONS))
    bank = WordBank(db)
    if study is None:
        plan = plan_today(db, moment)
        terms = plan.reviews + plan.new
        random.shuffle(terms)
        questions = questions_for(db, bank, terms)
    elif study.mode == "match":
        return _start_matching(db, bank, study)
    else:
        mode = None if study.mode == "mixed" else study.mode
        able = [
            entry.term_id
            for entry in bank.entries.values()
            if mode is None or any(can_ask(bank, entry, m, mode) for m in entry.meanings)
        ]
        terms = words_to_study(db, study.count, study.deck_id, among=able)
        random.shuffle(terms)
        questions = questions_for(db, bank, terms, "study", mode)
    pos = dict(
        db.execute(
            select(Sense.id, Sense.pos).where(Sense.id.in_([q.sense_id for q in questions]))
        ).all()
    )
    db.commit()
    return SessionOut(questions=[_question_out(q, pos[q.sense_id]) for q in questions])


def _start_matching(db: Session, bank: WordBank, study: StudyIn) -> SessionOut:
    n_boards = math.ceil(study.count / study.pairs)
    # Ask for spares, for words too close in meaning to share a board.
    wanted = 2 * n_boards * study.pairs + 50
    terms = words_to_study(db, wanted, study.deck_id, matching=True)
    boards = match_boards(db, bank, terms, n_boards, study.pairs)
    db.commit()
    return SessionOut(
        boards=[
            MatchBoard(
                words=[MatchWord(id=q.id, word=q.prompt) for q in board],
                meanings=[option["text"] for option in board[0].options],
            )
            for board in boards
        ]
    )


def _get_question(db: Session, question_id: uuid.UUID) -> Question:
    # Locked, so a double tap can't record two answers.
    question = db.get(Question, question_id, with_for_update=True)
    if question is None:
        raise HTTPException(404, "This question has expired. Start a new session.")
    return question


@router.post("/questions/{question_id}/hint")
def hint(question_id: uuid.UUID, db: Session = Depends(get_db)) -> HintOut:
    question = _get_question(db, question_id)
    if question.mode != "type_word":
        raise HTTPException(400, "Only typed questions have hints")
    question.hint_used = True
    word = db.get_one(Term, question.term_id).word
    db.commit()
    return HintOut(first_letter=word[0], letters=sum(c.isalpha() for c in word))


# --- Matching -------------------------------------------------------------


class MatchIn(StrictModel):
    question_id: uuid.UUID
    # Position of the meaning on the board.
    choice: Annotated[int, Field(ge=0)]
    response_ms: Annotated[int, Field(ge=0)] | None = None


class MatchOut(BaseModel):
    correct: bool


@router.post("/matches")
def match(data: MatchIn, db: Session = Depends(get_db)) -> MatchOut:
    """Check one pair. Only the first try for each word is recorded.

    Matching never sets a schedule: each pair solved makes the rest easier, so a
    right one proves little. A miss brings a word you are studying back tomorrow.
    """
    question = _get_question(db, data.question_id)
    if question.mode != "match" or data.choice >= len(question.options):
        raise HTTPException(422, "That isn’t on the board")
    option = question.options[data.choice]
    correct = option["term_id"] == question.term_id
    if question.log_id is None:
        log = ReviewLog(
            term_id=question.term_id,
            sense_id=question.sense_id,
            mode=question.mode,
            prompt=question.prompt,
            answer=option["text"],
            correct=correct,
            rating=GOOD if correct else AGAIN,
            response_ms=data.response_ms,
            changed_schedule=False,
            answered_at=clock.now(),
            source=question.source,
            confused_with_id=None if correct else option["term_id"],
        )
        db.add(log)
        db.flush()
        question.log_id = log.id
        if not correct:
            rebuild_schedule(db, load_term(db, question.term_id))
    db.commit()
    return MatchOut(correct=correct)


# --- Answers --------------------------------------------------------------


class AnswerIn(StrictModel):
    """Leave out both `choice` and `text` for "don't know"."""

    question_id: uuid.UUID
    choice: Annotated[int, Field(ge=0)] | None = None
    text: Annotated[str, Field(max_length=200)] | None = None
    response_ms: Annotated[int, Field(ge=0)] | None = None


class OtherWord(BaseModel):
    word: str
    definition: str


class NearMiss(BaseModel):
    result: Literal["near_miss"] = "near_miss"
    message: str


class Feedback(BaseModel):
    result: Literal["correct", "wrong"]
    answer_id: int
    message: str | None
    term: TermOut
    sense_id: int
    # The right option, for multiple choice.
    right_choice: int | None
    # The word you picked or typed instead.
    confused_with: OtherWord | None
    next_review: date | None
    # A missed word comes back later in the session, as this question.
    again: QuestionOut | None


def _next_review(term: Term) -> date | None:
    return clock.study_day(term.schedule.due) if term.schedule else None


def _feedback(
    db: Session, question: Question, log: ReviewLog, again: Question | None, message: str | None
) -> Feedback:
    term = load_term(db, question.term_id)
    other = None
    if log.confused_with_id:
        word = load_term(db, log.confused_with_id)
        picked = {log.answer, *log.answer.split(", ")}
        sense = next(
            (s for s in word.senses if s.definition in picked or picked & set(s.synonyms)),
            word.senses[0],
        )
        name = log.answer if question.mode == "choose_synonym" else word.word
        other = OtherWord(word=name, definition=sense.definition)
    right = [i for i, o in enumerate(question.options) if o["term_id"] == question.term_id]
    pos = next(s.pos for s in term.senses if s.id == question.sense_id)
    return Feedback(
        result="correct" if log.correct else "wrong",
        answer_id=log.id,
        message=message,
        term=term_out(term),
        sense_id=question.sense_id,
        right_choice=right[0] if right else None,
        confused_with=other,
        next_review=_next_review(term),
        again=_question_out(again, pos) if again else None,
    )


def _counts_today(db: Session, term: Term) -> bool:
    """Only the first answer of the day sets a schedule, and only when the word
    is new, due, or marked as known and not checked yet. The rest is practice."""
    today = clock.study_day(clock.now())
    schedule = term.schedule
    if (
        schedule
        and schedule.last_review
        and schedule.due >= clock.day_start(today + timedelta(days=1))
    ):
        return False
    return not db.scalar(
        select(func.count()).where(
            ReviewLog.term_id == term.id,
            ReviewLog.changed_schedule,
            ReviewLog.answered_at >= clock.day_start(today),
        )
    )


@router.post("/answers")
def answer(data: AnswerIn, db: Session = Depends(get_db)) -> Feedback | NearMiss:
    question = _get_question(db, data.question_id)
    if question.mode == "match":
        raise HTTPException(422, "Pairs are checked at /api/matches")
    if question.log_id:
        # Sent twice, perhaps over poor Wi-Fi. The first one stands.
        log = db.get_one(ReviewLog, question.log_id)
        again = None if log.correct else ask_again(db, question)
        result = _feedback(db, question, log, again, None)
        db.commit()
        return result

    correct, given, confused_with, message = False, "", None, None
    rating = AGAIN
    if question.mode == "type_word":
        given = clean(data.text or "")
        if given:
            bank = WordBank(db)
            verdict, other = grade_typed(bank, question.term_id, given, question.sentence_form)
            if verdict == "near_miss":
                return NearMiss(message=f"“{given}” fits, but it’s not the word. Try again.")
            correct = verdict in ("correct", "typo", "other_form")
            confused_with = other
            rating = AGAIN if not correct else GOOD if verdict == "correct" else HARD
            if verdict == "typo":
                message = f"You typed “{given}”. Close enough, but graded as hard."
            elif verdict == "other_form":
                message = f"“{given}” is another form of the word, so it’s graded as hard."
    elif data.choice is not None:
        if data.choice >= len(question.options):
            raise HTTPException(422, "That option doesn’t exist")
        option = question.options[data.choice]
        given = option["text"]
        correct = option["term_id"] == question.term_id
        rating = GOOD if correct else AGAIN
        confused_with = None if correct else option["term_id"]
    if correct and question.hint_used:
        rating = HARD

    term = load_term(db, question.term_id)
    log = ReviewLog(
        term_id=term.id,
        sense_id=question.sense_id,
        mode=question.mode,
        prompt=question.prompt,
        answer=given,
        correct=correct,
        rating=rating,
        response_ms=data.response_ms,
        changed_schedule=_counts_today(db, term),
        answered_at=clock.now(),
        source=question.source,
        hint_used=question.hint_used,
        confused_with_id=confused_with,
    )
    db.add(log)
    db.flush()
    question.log_id = log.id
    if log.changed_schedule or not correct:
        rebuild_schedule(db, term)
    again = None if correct else ask_again(db, question)
    result = _feedback(db, question, log, again, message)
    db.commit()
    return result


class OverrideOut(BaseModel):
    next_review: date | None


@router.post("/answers/{answer_id}/override")
def override(answer_id: int, db: Session = Depends(get_db)) -> OverrideOut:
    """ "I was right": count a wrong answer as correct and redo the schedule."""
    log = db.get(ReviewLog, answer_id, with_for_update=True)
    if log is None or log.overrides_id:
        raise HTTPException(404, "That answer doesn’t exist")
    if log.correct:
        raise HTTPException(400, "That answer was already correct")
    term = load_term(db, log.term_id)
    done = db.scalar(select(func.count()).where(ReviewLog.overrides_id == log.id))
    if not done:
        db.add(
            ReviewLog(
                term_id=log.term_id,
                sense_id=log.sense_id,
                mode=log.mode,
                prompt=log.prompt,
                answer=log.answer,
                correct=True,
                rating=HARD if log.hint_used else GOOD,
                changed_schedule=log.changed_schedule,
                answered_at=clock.now(),
                source=log.source,
                hint_used=log.hint_used,
                overrides_id=log.id,
            )
        )
        db.flush()
        rebuild_schedule(db, term)
    result = OverrideOut(next_review=_next_review(term))
    db.commit()
    return result


# --- Quick sort -----------------------------------------------------------


class SortWord(BaseModel):
    id: int
    word: str
    meanings: list[str]


class SortBatch(BaseModel):
    remaining: int
    words: list[SortWord]


class Choice(StrictModel):
    term_id: int
    # true: know it, false: learn it, null: take back an earlier choice
    known: bool | None


class TriageIn(StrictModel):
    choices: Annotated[list[Choice], Field(max_length=200)]


@router.get("/triage")
def words_to_sort(
    db: Session = Depends(get_db),
    limit: Annotated[int, Query(ge=1, le=200)] = SORT_BATCH,
) -> SortBatch:
    remaining = db.scalar(select(func.count()).select_from(_unsorted().subquery())) or 0
    return SortBatch(
        remaining=remaining,
        words=[
            SortWord(
                id=term.id,
                word=term.word,
                meanings=[f"{s.pos}: {s.definition}" for s in term.senses],
            )
            for term in db.scalars(_unsorted().limit(limit))
        ],
    )


@router.post("/triage")
def sort_words(data: TriageIn, db: Session = Depends(get_db)) -> SortBatch:
    """Save choices. Words you have already studied are left alone."""
    moment = clock.now()
    choices = {choice.term_id: choice.known for choice in data.choices}
    terms = db.scalars(select(Term).where(Term.id.in_(choices)).order_by(Term.id)).all()
    known = []
    for term in terms:
        if term.schedule and term.schedule.last_review:
            continue
        clear_unchecked(db, term)
        if choices[term.id] is None:
            continue
        term.triage = "known" if choices[term.id] else "learn"
        term.triaged_at = moment
        if choices[term.id]:
            known.append(term)
    db.flush()
    random.shuffle(known)  # so one deck's words don't all land on the same day
    schedule_known_checks(db, known, moment)
    db.commit()
    return words_to_sort(db)


# --- Settings -------------------------------------------------------------


class SettingsOut(BaseModel):
    new_words_per_day: int
    recall_target: float
    session_cap: int
    pairs_per_match: int


class SettingsPatch(StrictModel):
    new_words_per_day: Annotated[int, Field(ge=0, le=100)] | None = None
    recall_target: Annotated[float, Field(ge=0.7, le=0.97)] | None = None
    session_cap: Annotated[int, Field(ge=10, le=500)] | None = None
    pairs_per_match: Annotated[int, Field(ge=4, le=10)] | None = None


@router.get("/settings")
def read_settings(db: Session = Depends(get_db)) -> SettingsOut:
    return SettingsOut.model_validate(db.get_one(StudySettings, 1), from_attributes=True)


@router.patch("/settings")
def change_settings(data: SettingsPatch, db: Session = Depends(get_db)) -> SettingsOut:
    settings = db.get_one(StudySettings, 1)
    for name, value in data.model_dump(exclude_none=True).items():
        setattr(settings, name, value)
    db.commit()
    return read_settings(db)
