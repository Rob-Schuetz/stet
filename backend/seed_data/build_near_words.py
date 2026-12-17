"""Find pairs of words that are too close in meaning to appear together in a quiz.

usage: python build_near_words.py <wordnet dict folder> terms.json definitions.json near_words.json

Uses the original meanings and the standardized ones.

Two words are near when, in the same part of speech, either word or one of its
listed synonyms shares a WordNet meaning with the other, or their own meanings
are directly linked (a broader word, a similar adjective and so on).

The WordNet 3 files are in the npm package `wordnet-db`, under `dict`.
"""

import collections
import itertools
import json
import re
import sys
from pathlib import Path

FILES = {"noun": "noun", "verb": "verb", "adjective": "adj", "adverb": "adv"}
LINKS = {"&", "@", "~", "$", "^"}  # similar, broader, narrower, verb group, also see


def read_wordnet(path: Path) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """(word -> its meanings, meaning -> itself and the meanings linked to it)"""
    meanings = collections.defaultdict(set)
    linked = {}
    for line in path.read_text(encoding="latin-1").splitlines():
        if line.startswith(" "):  # the license text at the top
            continue
        fields = line.split("|")[0].split()
        offset, n_words = fields[0], int(fields[3], 16)
        for raw in fields[4 : 4 + 2 * n_words : 2]:
            meanings[re.sub(r"\(.*", "", raw).lower().replace("_", " ")].add(offset)
        start = 4 + 2 * n_words
        pointers = fields[start + 1 : start + 1 + 4 * int(fields[start])]
        targets = zip(pointers[0::4], pointers[1::4], pointers[2::4], strict=True)
        same_file = {"noun": "n", "verb": "v", "adj": "as", "adv": "r"}[path.suffix[1:]]
        linked[offset] = {offset} | {
            o for kind, o, p in targets if kind in LINKS and p in same_file
        }
    return meanings, linked


def main(wordnet_dir: str, terms_path: str, definitions_path: str, out_path: str) -> None:
    terms = json.loads(Path(terms_path).read_text(encoding="utf-8"))
    definitions = json.loads(Path(definitions_path).read_text(encoding="utf-8"))
    for term in terms:
        term["senses"] += [new for new in definitions[term["term"]] if "same_as" not in new]
    near = collections.defaultdict(set)
    for pos, name in FILES.items():
        meanings, linked = read_wordnet(Path(wordnet_dir) / f"data.{name}")
        own, reach, wide = {}, {}, {}
        for term in terms:
            senses = [s for s in term["senses"] if s["pos"] == pos]
            if not senses:
                continue
            word = term["term"]
            own[word] = meanings.get(word.lower(), set())
            reach[word] = set().union(*(linked[o] for o in own[word]))
            synonyms = {x.lower() for s in senses for x in s["synonyms"]}
            wide[word] = own[word].union(*(meanings.get(x, set()) for x in synonyms))
        for a, b in itertools.combinations(own, 2):
            if wide[a] & wide[b] or own[a] & reach[b] or own[b] & reach[a]:
                near[a].add(b)
                near[b].add(a)
    rows = [f"{json.dumps(w)}: {json.dumps(sorted(near[w]))}" for w in sorted(near)]
    Path(out_path).write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
    print(f"{sum(map(len, near.values())) // 2} pairs for {len(near)} words")


if __name__ == "__main__":
    main(*sys.argv[1:])
