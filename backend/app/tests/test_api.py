import csv
import io

import pytest
from sqlalchemy import select

from app.db.models import ReviewLog, Term

ZARF = {"word": "zarf", "sense": {"pos": "noun", "definition": "a holder for a hot cup"}}


def search(client, **params):
    response = client.get("/api/terms", params=params)
    assert response.status_code == 200
    return response.json()


def find(client, word):
    return client.get("/api/terms/lookup", params={"word": word}).json()["term"]


def test_health_reports_the_word_count(client):
    assert client.get("/api/health").json() == {
        "status": "ok",
        "words": 1773,
        "claude": False,
    }


def test_decks_are_listed_in_order_with_counts(client):
    decks = client.get("/api/decks").json()
    assert len(decks) == 36
    assert sum(deck["words"] for deck in decks) == 1793
    assert [d["name"] for d in decks[:2]] == ["New Words I", "New Words II"]


# --- Search ---------------------------------------------------------------


def test_pages_cover_every_word_once(client):
    seen = []
    for offset in range(0, 1800, 200):
        page = search(client, limit=200, offset=offset)
        assert page["total"] == 1773
        seen += [term["id"] for term in page["items"]]
    assert len(seen) == len(set(seen)) == 1773


def test_search_puts_word_matches_first(client):
    words = [term["word"] for term in search(client, q="Libel")["items"]]
    assert words[0] == "libel"


def test_search_covers_definitions_and_synonyms(client):
    assert "libel" in [t["word"] for t in search(client, q="calumny")["items"]]
    assert "libel" in [t["word"] for t in search(client, q="published false statement")["items"]]


@pytest.mark.parametrize("q", ["%", "_", "\\", "100%_"])
def test_search_treats_wildcards_as_text(client, q):
    for term in search(client, q=q)["items"]:
        text = " ".join(
            [
                term["word"],
                *(s["definition"] for s in term["senses"]),
                *(y for s in term["senses"] for y in s["synonyms"]),
            ]
        )
        assert q in text


def test_filters(client):
    deck = client.get("/api/decks").json()[0]
    assert search(client, deck=deck["id"])["total"] == 50
    assert search(client, show="no_example")["total"] == 0
    assert search(client, show="added")["total"] == 0
    assert search(client, show="suspended")["total"] == 0
    adverbs = search(client, pos="adverb", limit=200)
    assert 0 < adverbs["total"] <= 13
    assert all("adverb" in [s["pos"] for s in t["senses"]] for t in adverbs["items"])


# --- Adding ---------------------------------------------------------------


def test_add_a_word(client):
    response = client.post(
        "/api/terms",
        json={
            "word": "  zarf ",
            "sense": {
                "pos": "noun",
                "definition": "a holder for a hot cup",
                "synonyms": ["cup holder", " ", "cup holder"],
                "examples": ["She slid the glass into its brass zarf."],
            },
        },
    )
    assert response.status_code == 201
    term = response.json()
    assert (term["word"], term["origin"], term["strength"]) == ("zarf", "added", "new")
    assert [d["name"] for d in term["decks"]] == ["My words"]
    sense = term["senses"][0]
    assert sense["synonyms"] == ["cup holder"]
    assert sense["examples"] == [
        {"text": "She slid the glass into its brass zarf.", "origin": "added"}
    ]
    assert search(client)["total"] == 1774
    assert search(client, sort="newest")["items"][0]["word"] == "zarf"
    assert client.get("/api/decks").json()[-1]["name"] == "My words"


@pytest.mark.parametrize("word", ["libel", "LIBEL", "  Líbel "])
def test_adding_an_existing_word_is_refused(client, word):
    response = client.post("/api/terms", json={**ZARF, "word": word})
    assert response.status_code == 409
    assert response.json()["detail"]["term"]["word"] == "libel"
    assert search(client)["total"] == 1773
    # A refused word must not leave an empty "My words" deck behind.
    assert len(client.get("/api/decks").json()) == 36


@pytest.mark.parametrize(
    "body",
    [
        {**ZARF, "word": "   "},
        {"word": "zarf", "sense": {"pos": "noun", "definition": " "}},
        {"word": "zarf", "sense": {"pos": "nown", "definition": "x"}},
        {"word": "zarf", "definition": "in the wrong place"},
    ],
)
def test_incomplete_words_are_refused(client, body):
    assert client.post("/api/terms", json=body).status_code == 422
    assert search(client)["total"] == 1773


# --- Editing --------------------------------------------------------------


def test_add_a_meaning_to_an_existing_word(client):
    libel = find(client, "libel")
    new = {"pos": "verb", "definition": "to defame in print"}
    term = client.patch(f"/api/terms/{libel['id']}", json={"senses": [new]}).json()
    assert [s["origin"] for s in term["senses"]] == ["seed", "added"]
    assert term["senses"][0] == libel["senses"][0]
    assert term["edited_at"]
    assert [t["word"] for t in search(client, show="added")["items"]] == ["libel"]


def test_editing_a_sentence_relabels_only_that_sentence(client):
    modicum = find(client, "modicum")
    sense = modicum["senses"][0]
    original = next(e["text"] for e in sense["examples"] if e["origin"] == "original")
    body = {"id": sense["id"], "pos": "noun", "definition": sense["definition"]}
    term = client.patch(
        f"/api/terms/{modicum['id']}",
        json={"senses": [{**body, "examples": [original, "A modicum of calm."]}]},
    ).json()
    edited = next(s for s in term["senses"] if s["id"] == sense["id"])
    assert [e["origin"] for e in edited["examples"]] == ["original", "added"]


def test_saving_without_changes_is_not_an_edit(client):
    libel = find(client, "libel")
    sense = libel["senses"][0]
    same = {k: sense[k] for k in ("id", "pos", "definition", "synonyms", "antonyms")}
    same["examples"] = [e["text"] for e in sense["examples"]]
    url = f"/api/terms/{libel['id']}"
    assert client.patch(url, json={"word": "libel", "senses": [same]}).json()["edited_at"] is None
    suspended = client.patch(url, json={"suspended": True}).json()
    assert (suspended["suspended"], suspended["edited_at"]) == (True, None)


def test_renaming_to_a_word_that_exists_is_refused(client):
    libel = find(client, "libel")
    response = client.patch(f"/api/terms/{libel['id']}", json={"word": "Slander"})
    assert response.status_code == 409
    assert find(client, "libel")["word"] == "libel"


def test_only_added_meanings_can_be_removed(client, db):
    libel = find(client, "libel")
    url = f"/api/terms/{libel['id']}"
    seeded = libel["senses"][0]["id"]
    assert client.patch(url, json={"remove_sense_ids": [seeded]}).status_code == 400

    new = {"pos": "verb", "definition": "to defame in print"}
    added = client.patch(url, json={"senses": [new]}).json()["senses"][1]["id"]
    assert len(client.patch(url, json={"remove_sense_ids": [added]}).json()["senses"]) == 1


def test_a_meaning_with_answers_cannot_be_removed(client, db):
    libel = find(client, "libel")
    url = f"/api/terms/{libel['id']}"
    new = {"pos": "verb", "definition": "to defame in print"}
    added = client.patch(url, json={"senses": [new]}).json()["senses"][1]["id"]
    db.add(
        ReviewLog(
            term_id=libel["id"], sense_id=added, mode="type_word", prompt="p", answer="a",
            correct=True, changed_schedule=True,
        )
    )  # fmt: skip
    db.commit()
    assert client.patch(url, json={"remove_sense_ids": [added]}).status_code == 400


def test_a_word_keeps_at_least_one_meaning(client):
    zarf = client.post("/api/terms", json=ZARF).json()
    body = {"remove_sense_ids": [zarf["senses"][0]["id"]]}
    assert client.patch(f"/api/terms/{zarf['id']}", json=body).status_code == 400


def test_a_refused_edit_changes_nothing(client):
    libel = find(client, "libel")
    body = {"word": "changed", "remove_sense_ids": [999999]}
    assert client.patch(f"/api/terms/{libel['id']}", json=body).status_code == 404
    assert find(client, "libel") == libel


# --- Export ---------------------------------------------------------------


def test_export_has_every_word(client, db):
    client.post("/api/terms", json={**ZARF, "word": "café zarf"})
    response = client.get("/api/export.csv")
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert "stet-words-" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(rows) == 1774
    assert {r["term"] for r in rows} == set(db.scalars(select(Term.word)))
    by_word = {r["term"]: r for r in rows}
    assert by_word["café zarf"]["decks"] == "My words"
    modicum = by_word["modicum"]
    assert modicum["decks"] == "New Words I; Magoosh GRE Flashcards Advanced VII"
    assert modicum["definition"].startswith("a small but worthwhile amount")
    assert by_word["sow"]["definition"].startswith("1. to plant a feeling or idea")
    assert modicum["strength"] == "new"
