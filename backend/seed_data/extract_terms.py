"""Extract Quizlet "Table" print PDFs into one lossless CSV.

usage: python extract_terms.py <pdf_dir> <out.csv>

Layout: card number at x~20, term at x~50, definition at x~185. Lines inside a
paragraph are ~22pt apart; a new paragraph starts after ~39pt.
"""
import csv
import os
import re
import sys

import pdfplumber

src, out = sys.argv[1:3]

ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII', 'XIII', 'XIV', 'XV', 'XVI']
# Card counts shown on the Quizlet library page; used as the completeness check.
EXPECTED = {f'New Words {r}': 50 for r in ROMAN}
EXPECTED.update({'New Words XIV': 49, 'New Words XVI': 34})
for k in ('Basic', 'Advanced'):
    EXPECTED.update({f'Magoosh GRE Flashcards {k} {r}': 50 for r in ROMAN[:7]})
EXPECTED.update({'Magoosh GRE Flashcards Basic II': 51, 'Magoosh GRE Flashcards Basic IV': 51,
                 'Magoosh GRE Flashcards Advanced V': 51})
EXPECTED.update({'Magoosh Common Words List 1 of 6': 51, 'Magoosh Common Words List 2 of 6': 51,
                 'Magoosh Common Words List 3 of 6': 53, 'Magoosh Common Words List 4 of 6': 51,
                 'Magoosh Common Words List 5 of 6': 51, 'Magoosh Common Words 6 of 6': 50})

decks = {}
for deck in EXPECTED:
    cards = []
    with pdfplumber.open(os.path.join(src, deck + '.pdf')) as pdf:
        m = re.search(r'https?://\S+', pdf.pages[0].extract_text() or '')
        url = m.group(0) if m else ''
        for page in pdf.pages:
            words = [w for w in page.extract_words(x_tolerance=1.5) if 60 < w['top'] < 757]
            lines = []
            for w in sorted(words, key=lambda w: (w['top'], w['x0'])):
                if lines and abs(lines[-1][0] - w['top']) < 6:
                    lines[-1][1].append(w)
                else:
                    lines.append([w['top'], [w]])
            prev = None  # previous definition line on this page
            for top, ws in lines:
                ws.sort(key=lambda w: w['x0'])
                num = [w for w in ws if w['x0'] < 45 and re.fullmatch(r'\d+\.', w['text'])]
                term = ' '.join(w['text'] for w in ws if w not in num and w['x0'] < 180)
                text = ' '.join(w['text'] for w in ws if w['x0'] >= 180)
                if num:
                    cards.append({'n': int(num[0]['text'][:-1]), 'term': [], 'lines': [], 'url': url})
                    prev = None
                if term:
                    cards[-1]['term'].append(term)
                if text:
                    cards[-1]['lines'].append((text, None if prev is None else top - prev))
                    prev = top
    decks[deck] = cards

# Words seen unbroken anywhere, used to decide whether a line-end hyphen is real.
vocab = set()
for cards in decks.values():
    for c in cards:
        for text, _ in c['lines']:
            vocab.update(w.lower() for w in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*", re.sub(r'\S+-$', '', text)))

joins = []


def join(a, b):
    x, y = re.search(r"([A-Za-z]+)-$", a), re.match(r"([A-Za-z]+)", b)
    if not (x and y):
        return a + ' ' + b
    x, y = x.group(1), y.group(1)
    keep = f'{x}-{y}'.lower() in vocab and (x + y).lower() not in vocab
    joins.append(f'{x}|{y}' + ('  KEPT-HYPHEN' if keep else ''))
    return a + b if keep else a[:-1] + b


rows, page_joins = [], []
for deck, cards in decks.items():
    assert [c['n'] for c in cards] == list(range(1, len(cards) + 1)), deck
    if len(cards) != EXPECTED[deck]:
        print('COUNT MISMATCH', deck, len(cards), EXPECTED[deck])
    for c in cards:
        paras = []
        for i, (text, gap) in enumerate(c['lines']):
            if not paras:
                paras.append(text)
            elif gap is not None and gap < 30:
                paras[-1] = join(paras[-1], text)
            elif gap is None and paras[-1].endswith(',') and not re.match(r'Syn', paras[-1]):
                paras[-1] = join(paras[-1], text)
            elif gap is None and re.match(r"[a-z(\"']", text) and not re.match(r'(n|v|a|adj|adv|noun|verb|adjective|adverb)\s*[.:]', text) \
                    and not re.search(r'[.?!]["\']?$', paras[-1]):
                page_joins.append((c['term'], paras[-1][-30:], text[:30]))
                paras[-1] = join(paras[-1], text)
            else:
                if gap is None:
                    page_joins.append((c['term'], 'NEWPARA ' + paras[-1][-30:], text[:30]))
                paras.append(text)
        rows.append([deck, c['n'], re.sub(r'(\w)- (\w)', r'\1\2', ' '.join(c['term'])), '\n'.join(paras), c['url']])

with open(out, 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerow(['deck', 'card_no', 'term', 'definition', 'deck_url'])
    w.writerows(rows)

print('cards', len(rows), 'expected', sum(EXPECTED.values()))
print('hyphen joins', len(joins), sorted(set(joins)))
if '-v' in sys.argv:
    for p in page_joins:
        print(p)
print('blank terms', [r[:2] for r in rows if not r[2]], 'blank definitions', [r[:3] for r in rows if not r[3]])
