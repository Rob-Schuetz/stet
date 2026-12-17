"""Parse the raw cards into study fields.

usage: python build_seed.py all_terms_raw.csv <cards.csv> <terms.json>
cards.csv  = one row per original Quizlet card (nothing dropped)
terms.json = one entry per unique word, duplicate cards merged, senses split out
"""
import collections, csv, json, re, sys
raw, out_csv, out_json = sys.argv[1:4]
POS = {'n': 'noun', 'noun': 'noun', 'v': 'verb', 'verb': 'verb', 'a': 'adjective', 'adj': 'adjective',
       'adjective': 'adjective', 'adv': 'adverb', 'adverb': 'adverb', 'preposition': 'preposition', 'prep': 'preposition'}
POS_RE = re.compile(r'^(noun|verb|adjective|adverb|preposition|adj|adv|prep|n|v|a)\s*(?:[.:,]\s*|\s+(?=\())(.*)$', re.I | re.S)
NOTE_RE = re.compile(r'^\**\s*(this word has|note\b|\*)', re.I)


# Hand corrections for cards whose source text is garbled or unlabelled. The untouched
# text stays in cards.csv -> original_text. Keyed by lowercase term.
FIXES = {
    'prescience': "noun: the power to foresee the future\nSynonyms : prevision\nBaxter's warnings about investing in technology stocks seemed like an act of prescience after the whole market declined significantly.",
    'specious': "adjective: based on pretense; deceptively pleasing\nSynonyms : gilded , meretricious\nAlmost every image on TV is specious and not to be trusted.\nadjective: plausible but false\nSynonyms : spurious\nHe made a career out of specious arguments and fictional lab results, but lost his job and reputation when his lies were exposed by an article in The New York Times.",
    'capacity': "noun: the amount or volume something can hold\nThe hotel is full to maximum capacity; there are no empty rooms.\nnoun: ability (especially mental)\nFew birds have the capacity to recognize themselves when looking in a mirror; most act as though there is a second bird behind the glass.",
    'frivolous': "adjective: not serious in content or attitude or behavior\nCompared to Juliet's passionate concern for human rights, Jake's non-stop concern about football seems somewhat frivolous.",
    'conspicuous': "adjective: without any attempt at concealment; completely obvious\nSynonyms : blatant , blazing\nAmerican basketball players are always conspicuous when they go abroad-not only are they American, but some are over seven feet tall.",
    'fortuitous': "adjective: occurring by happy chance; having no cause or apparent cause\nSynonyms : causeless, uncaused\nWhile the real objects are vastly different sizes in space, the sun and the moon seem to have the same fortuitous size in the sky.",
    'reconcile': "verb: make (one thing) compatible with (another)\nSynonyms : accommodate , conciliate\nPeggy was unable to reconcile her kind friend Jane with the cruel and merciless character Jane played on television.",
    'ostentatious': "adjective: intended to attract notice and impress others; tawdry or vulgar\nSynonyms : pretentious\nMatt wanted to buy stone lions for front of the house, but Cynthia convinced him that such a display would be too ostentatious for a modest house in an unassuming neighborhood.",
    'mendacity': "noun: the tendency to be untruthful\nI can forgive her for her mendacity but only because she is a child and is seeing what she can get away with.",
    'maladroit': "adjective: clumsy\nSyn: bumbling, gauche, unskillful\nAs a child she was quite maladroit, but as an adult, she has become an adept dancer.\nThis word has other definitions but this is the most important one to study",
    'truncate': "verb: reduce the length of something\nSynonyms: abridge\nThe soccer game was truncated when the monsoon rain began to fall.",
    'jovial': "adjective: full of or showing high-spirited merriment, i.e. happiness\nSynonyms : gay , jocund , jolly , merry , mirthful\nThe political candidate and his supporters were jovial once it was clear that she had won.",
}
PREFIX = {'ancillary': ('a providing', 'a. providing'), 'astride': ('p. with', 'prep. with')}
POS_FIX = {'luddite': 'noun', 'pertinacious': 'adjective', 'indolent': 'adjective', 'exigent': 'adjective'}


def split_list(s):
    return [x.strip(' .') for x in re.split(r'[,;]', s) if x.strip(' .')]


def parse(text):
    senses, notes = [], []
    for p in text.split('\n'):
        p = p.strip()
        syn = re.match(r'^(Syn(?:onyms?)?|Ant(?:onyms?)?)\s*[:.]\s*(.*)$', p, re.I | re.S)
        pos = POS_RE.match(p)
        if syn and senses:
            senses[-1]['antonyms' if syn[1].lower().startswith('ant') else 'synonyms'] += split_list(syn[2])
        elif NOTE_RE.match(p) and senses:
            notes.append(p)
        elif pos:
            senses.append(dict(pos=POS[pos[1].lower()], definition=pos[2].strip(), synonyms=[], antonyms=[], examples=[]))
        elif not senses:
            senses.append(dict(pos='', definition=p, synonyms=[], antonyms=[], examples=[]))
        else:
            senses[-1]['examples'].append(p)
    return senses, notes


cards = list(csv.DictReader(open(raw, encoding='utf-8')))
merged = collections.OrderedDict()
with open(out_csv, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['term', 'part_of_speech', 'definition', 'synonyms', 'antonyms', 'example', 'note', 'deck', 'card_no', 'original_text', 'deck_url'])
    for c in cards:
        key = c['term'].lower()
        text = FIXES.get(key, c['definition'])
        if key in PREFIX:
            text = text.replace(*PREFIX[key], 1)
        # a few cards run "Synonyms :" onto the definition line
        text = re.sub(r'(?<!\n)(?<!^)\s+(Synonyms\s*:)', r'\n\1', text)
        text = re.sub(r'^\(adj\)', 'adjective:', text.replace('*', ''), flags=re.M)
        senses, notes = parse(text)
        if key in POS_FIX and not senses[0]['pos']:
            senses[0]['pos'] = POS_FIX[key]
        multi = len(senses) > 1
        num = lambda i, s: f'{i}. {s}' if multi and s else s
        j = lambda fn: '\n'.join(x for x in (num(i, fn(s)) for i, s in enumerate(senses, 1)) if x)
        w.writerow([c['term'], '; '.join(dict.fromkeys(s['pos'] for s in senses if s['pos'])), j(lambda s: s['definition']),
                    j(lambda s: ', '.join(s['synonyms'])), j(lambda s: ', '.join(s['antonyms'])),
                    j(lambda s: ' '.join(s['examples'])), ' '.join(notes), c['deck'], c['card_no'], c['definition'], c['deck_url']])
        t = merged.setdefault(c['term'].lower(), dict(term=c['term'], senses=[], notes=[], sources=[]))
        for s in senses:
            t['senses'].append({**s, 'deck': c['deck']})
        t['notes'] += notes
        t['sources'].append(dict(deck=c['deck'], card_no=int(c['card_no'])))
json.dump(list(merged.values()), open(out_json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
