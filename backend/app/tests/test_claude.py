"""Claude fills in added words. A stand-in program plays the part of Claude Code."""

import json
import stat

import pytest

from app import claude
from app.config import get_settings

ENTRY = {
    "recognized": True,
    "did_you_mean": "",
    "senses": [
        {
            "pos": "noun",
            "definition": "an ornamental holder for a handleless coffee cup",
            "synonyms": ["cup holder"],
            "antonyms": [],
            "example": "He lifted the scalding cup by its brass zarf and breathed in the cardamom.",
            "example_form": "zarf",
        }
    ],
}


@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    """Install the stand-in. Returns a function that sets what it replies."""
    program = tmp_path / "claude"
    program.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, pathlib, sys\n"
        "here = pathlib.Path(__file__).parent\n"
        "call = {'args': sys.argv[1:], 'env': dict(os.environ), 'prompt': sys.stdin.read()}\n"
        "(here / 'call.json').write_text(json.dumps(call))\n"
        "sys.stdout.write((here / 'reply.json').read_text())\n"
    )
    program.chmod(program.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setattr(get_settings(), "claude_token", "test-token")
    monkeypatch.setattr(get_settings(), "claude_bin", str(program))

    def reply(entry=None, **fields):
        body = {"is_error": False, "structured_output": entry, **fields}
        (tmp_path / "reply.json").write_text(json.dumps(body))

    reply(ENTRY)
    reply.call = lambda: json.loads((tmp_path / "call.json").read_text())
    return reply


def total(client):
    return client.get("/api/terms").json()["total"]


def test_a_word_alone_becomes_a_full_entry(client, fake_claude):
    response = client.post("/api/terms", json={"word": "zarf"})
    assert response.status_code == 201
    term = response.json()
    assert (term["origin"], term["decks"][0]["name"]) == ("added", "My words")
    (sense,) = term["senses"]
    assert (sense["origin"], sense["pos"]) == ("generated", "noun")
    assert sense["synonyms"] == ["cup holder"]
    assert [e["origin"] for e in sense["examples"]] == ["generated"]


def test_claude_gets_only_the_word_and_never_an_api_key(client, fake_claude, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "would-be-billed")
    client.post("/api/terms", json={"word": "zarf"})
    call = fake_claude.call()
    assert json.loads(call["prompt"]) == {"word": "zarf"}
    assert "ANTHROPIC_API_KEY" not in call["env"]
    assert "STET_DATABASE_URL" not in call["env"]
    assert call["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "test-token"
    assert call["args"][call["args"].index("--model") + 1] == "opus"
    assert call["args"][call["args"].index("--tools") + 1] == ""


def test_a_word_you_already_have_does_not_reach_claude(client, fake_claude, tmp_path):
    assert client.post("/api/terms", json={"word": "Libel"}).status_code == 409
    assert not (tmp_path / "call.json").exists()


def test_a_misspelling_is_not_saved(client, fake_claude):
    fake_claude({"recognized": False, "did_you_mean": "zarf", "senses": []})
    response = client.post("/api/terms", json={"word": "zarrf"})
    assert response.status_code == 422
    assert response.json()["detail"]["did_you_mean"] == "zarf"
    assert total(client) == 1773


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"api_error_status": 401, "result": "invalid"}, "sign-in token"),
        ({"api_error": "no_credential", "result": "Not logged in"}, "sign-in token"),
        ({"api_error_status": 429, "result": "Resets at 3pm"}, "Resets at 3pm"),
        ({"api_error_status": 529, "result": "Overloaded"}, "Overloaded"),
    ],
)
def test_failures_are_explained_and_save_nothing(client, fake_claude, fields, expected):
    fake_claude(is_error=True, **fields)
    response = client.post("/api/terms", json={"word": "zarf"})
    assert response.status_code == 503
    assert expected in response.json()["detail"]["message"]
    assert total(client) == 1773


@pytest.mark.parametrize("entry", [None, {}, {**ENTRY, "senses": []}, {**ENTRY, "senses": [{}]}])
def test_an_unusable_answer_saves_nothing(client, fake_claude, entry):
    fake_claude(entry)
    assert client.post("/api/terms", json={"word": "zarf"}).status_code == 503
    assert total(client) == 1773


def test_a_slow_answer_gives_up(client, fake_claude, tmp_path, monkeypatch):
    (tmp_path / "claude").write_text("#!/bin/sh\nexec sleep 30\n")
    monkeypatch.setattr(claude, "TIMEOUT_SECONDS", 0.2)
    response = client.post("/api/terms", json={"word": "zarf"})
    assert response.status_code == 503
    assert "too long" in response.json()["detail"]["message"]


def test_without_a_token_you_fill_it_in_yourself(client):
    response = client.post("/api/terms", json={"word": "zarf"})
    assert response.status_code == 503
    assert "README" in response.json()["detail"]["message"]
    body = {"word": "zarf", "sense": {"pos": "noun", "definition": "a cup holder"}}
    assert client.post("/api/terms", json=body).status_code == 201


@pytest.mark.parametrize(
    "example", ["This sentence never uses it.", "One zarf beside another zarf.", "Two zarfs."]
)
def test_a_sentence_that_misuses_the_word_is_dropped(client, fake_claude, example):
    fake_claude({**ENTRY, "senses": [{**ENTRY["senses"][0], "example": example}]})
    term = client.post("/api/terms", json={"word": "zarf"}).json()
    assert term["senses"][0]["examples"] == []


def test_adding_a_word_again_moves_it_up_and_fills_in_meanings(client, fake_claude):
    libel = client.get("/api/terms/lookup", params={"word": "libel"}).json()["term"]
    url = f"/api/terms/{libel['id']}/add-again"
    result = client.post(url).json()
    assert (result["moved_to_front"], result["meanings_added"]) == (True, 1)
    assert [s["origin"] for s in result["term"]["senses"]] == ["seed", "generated"]
    assert [d["name"] for d in result["term"]["decks"]] == ["New Words I", "My words"]
    assert (
        "published false statement" in json.loads(fake_claude.call()["prompt"])["known_meanings"][0]
    )

    fake_claude({**ENTRY, "senses": []})
    again = client.post(url).json()
    assert (again["meanings_added"], again["problem"]) == (0, None)
    assert again["term"]["senses"] == result["term"]["senses"]


def test_adding_a_word_again_works_without_claude(client):
    libel = client.get("/api/terms/lookup", params={"word": "libel"}).json()["term"]
    result = client.post(f"/api/terms/{libel['id']}/add-again").json()
    assert result["moved_to_front"]
    assert "README" in result["problem"]


def test_rewriting_a_generated_definition_makes_it_yours(client, fake_claude):
    term = client.post("/api/terms", json={"word": "zarf"}).json()
    sense = term["senses"][0]
    body = {
        "id": sense["id"],
        "pos": "noun",
        "definition": sense["definition"],
        "examples": [e["text"] for e in sense["examples"]],
    }
    url = f"/api/terms/{term['id']}"
    same = client.patch(url, json={"senses": [body]}).json()["senses"][0]
    assert (same["origin"], same["examples"][0]["origin"]) == ("generated", "generated")
    mine = client.patch(url, json={"senses": [{**body, "definition": "my words"}]}).json()
    assert mine["senses"][0]["origin"] == "added"
