# -*- coding: utf-8 -*-
import json, os

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(BASE)
SENT = {'NEG': 'negative', 'NEU': 'neutral', 'POS': 'positive'}
EM = {'n': 'normal', 'a': 'attention', 'u': 'urgent'}

for part in ('part1', 'part2'):
    rows = []
    with open(os.path.join(BASE, part + '.src'), 'r', encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line.strip():
                continue
            idx, sent, em, text = line.split('|', 3)
            assert sent in SENT and em in EM, line
            assert '|' not in text and '\n' not in text and '\r' not in text
            obj = {'text': text, 'category': '学业', 'sentiment': SENT[sent], 'emergency': EM[em]}
            rows.append(obj)
    outpath = os.path.join(OUT, 'S01.' + part + '.jsonl')
    with open(outpath, 'w', encoding='utf-8', newline='\n') as f:
        for obj in rows:
            f.write(json.dumps(obj, ensure_ascii=False, separators=(', ', ': ')) + '\n')
    print('wrote', outpath, len(rows), 'rows')
