"""Every word at once, for choosing wrong options that are truly wrong.

A wrong option must not be a second right answer. Two words are never offered
together when any of these is true:

- one lists the other as a synonym, or they share a listed synonym
- their definitions or synonyms share any meaningful word
- WordNet says they are close (seed_data/near_words.json)
"""

import json
import random
import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Sense, Term, TermDeck
from app.study.wordforms import gives_away, hide_word
from app.textnorm import word_key

N_WRONG_OPTIONS = 3

_STOPWORDS = frozenset(
    """
    about across act after again against all along also and another any anyone anything are
    around away back based because been before being beyond but can cause caused causes causing
    certain characterized could did does done especially etc even from get gets give given giving
    had has have having highly how into its itself just kind lack like made make makes making
    manner many may means might more most much must not nothing off often one ones oneself only
    other others out over own particular people person quality relating same shall should showing
    some someone something sort state such take than that the their them then there these they
    thing things this those through too toward towards under unduly upon use used useful using
    usually very was way were what when where which while who whom whose will with within without
    would you your
    """.split()
)
_ENDINGS = (
    "ations", "ation", "ingly", "edly", "fully", "iness", "ments", "ment", "ness", "ities", "ity",
    "ously", "ous", "ively", "ive", "ably", "ible", "able", "ions", "ion", "ies", "ing", "ers",
    "er", "est", "ed", "ful", "less", "ly", "es", "al", "s", "e", "y",
)  # fmt: skip


def _stem(word: str) -> str:
    for ending in _ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[: -len(ending)]
    return word


def meaning_stems(*texts: str) -> frozenset[str]:
    words = re.findall(r"[a-z]+", word_key(" ".join(texts)))
    return frozenset(_stem(w) for w in words if len(w) > 2 and w not in _STOPWORDS)


@lru_cache(maxsize=1)
def _near_words(path: Path) -> dict[str, frozenset[str]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {word: frozenset(others) for word, others in data.items()}


@dataclass(frozen=True)
class Meaning:
    sense_id: int
    pos: str
    definition: str


@dataclass(frozen=True)
class Entry:
    term_id: int
    word: str
    key: str
    seed_key: str | None
    synonyms: frozenset[str]
    stems: frozenset[str]
    meanings: tuple[Meaning, ...]


class WordBank:
    def __init__(self, db: Session) -> None:
        self._near = _near_words(get_settings().seed_dir / "near_words.json")
        senses = defaultdict(list)
        for sense in db.execute(
            select(Sense.term_id, Sense.id, Sense.pos, Sense.definition, Sense.synonyms).order_by(
                Sense.term_id, Sense.position
            )
        ):
            senses[sense.term_id].append(sense)
        self.entries = {}
        for term in db.execute(select(Term.id, Term.word, Term.word_key, Term.seed_key)):
            own = senses[term.id]
            synonyms = [s for sense in own for s in sense.synonyms]
            self.entries[term.id] = Entry(
                term_id=term.id,
                word=term.word,
                key=term.word_key,
                seed_key=term.seed_key,
                synonyms=frozenset(word_key(s) for s in synonyms),
                stems=meaning_stems(term.word, *synonyms, *(s.definition for s in own)),
                meanings=tuple(Meaning(s.id, s.pos, s.definition) for s in own),
            )
        self._decks = defaultdict(set)
        for term_id, deck_id in db.execute(select(TermDeck.term_id, TermDeck.deck_id)):
            self._decks[deck_id].add(term_id)

    @cached_property
    def _by_pos(self) -> dict[str, list[int]]:
        by_pos = defaultdict(list)
        for entry in self.entries.values():
            for pos in {m.pos for m in entry.meanings}:
                by_pos[pos].append(entry.term_id)
        return by_pos

    def near_synonyms(self, a: Entry, b: Entry) -> bool:
        """Close enough that one could fairly be given for the other."""
        return bool(
            a.key in b.synonyms
            or b.key in a.synonyms
            or a.synonyms & b.synonyms
            or (a.seed_key and b.seed_key in self._near.get(a.seed_key, ()))
        )

    def clearly_different(self, a: Entry, b: Entry) -> bool:
        return not (
            a.term_id == b.term_id
            or a.stems & b.stems
            or self.near_synonyms(a, b)
            or gives_away(a.key, b.key)
        )

    def wrong_options(
        self, answer: Entry, pos: str, confused_with: Iterable[int] = ()
    ) -> list[tuple[Entry, Meaning]]:
        """Pick words that are clearly wrong: first ones you have confused with
        this word, then ones from the same deck, then any."""
        deck_mates = set().union(*(d for d in self._decks.values() if answer.term_id in d))
        same_pos = set(self._by_pos.get(pos, ()))
        everyone = set(self.entries)
        # The last two only matter for rare parts of speech, such as prepositions.
        groups = [
            set(confused_with) & same_pos,
            deck_mates & same_pos,
            same_pos,
            set(self._by_pos.get("adverb", ())),
            everyone,
        ]
        chosen: list[tuple[Entry, Meaning]] = []
        seen: set[int] = set()
        for group in groups:
            candidates = sorted(group - seen)
            random.shuffle(candidates)
            for term_id in candidates:
                if len(chosen) == N_WRONG_OPTIONS:
                    return chosen
                seen.add(term_id)
                entry = self.entries[term_id]
                if not self.clearly_different(answer, entry):
                    continue
                fitting = [m for m in entry.meanings if m.pos == pos] or list(entry.meanings)
                # A definition with its own word in it would need a blank, which stands out.
                fitting = [
                    m for m in fitting if hide_word(m.definition, entry.word) == m.definition
                ]
                if fitting and all(entry.stems.isdisjoint(e.stems) for e, _ in chosen):
                    chosen.append((entry, random.choice(fitting)))
        return chosen
