# -*- coding: utf-8 -*-
import sys, json, re, collections, os

BASE = os.path.dirname(os.path.abspath(__file__))

def load(name):
    rows = []
    with open(os.path.join(BASE, name), 'r', encoding='utf-8') as f:
        for line in f:
            line = line.rstrip('\n')
            if not line.strip():
                continue
            parts = line.split('|', 3)
            assert len(parts) == 4, (name, line)
            idx, sent, em, text = parts
            rows.append((idx, sent, em, text))
    return rows

def bucket(n):
    if n <= 15: return 'A(<=15)'
    if n <= 35: return 'B(16-35)'
    if n <= 70: return 'C(36-70)'
    return 'D(>70)'

def report(rows, label):
    print('=' * 20, label, 'n =', len(rows))
    s = collections.Counter(r[1] for r in rows)
    e = collections.Counter(r[2] for r in rows)
    print('sentiment:', dict(s))
    print('emergency:', dict(e))
    b = collections.Counter(bucket(len(r[3])) for r in rows)
    print('length buckets:', {k: b[k] for k in ['A(<=15)', 'B(16-35)', 'C(36-70)', 'D(>70)']})
    lens = [len(r[3]) for r in rows]
    print('len min/max/avg:', min(lens), max(lens), round(sum(lens)/len(lens), 1))
    # prefix sliding window 10
    bad4 = []
    for i in range(len(rows) - 9):
        win = rows[i:i+10]
        c = collections.Counter(r[3][:4] for r in win)
        for k, v in c.items():
            if v > 1:
                bad4.append((i+1, k, [r[0] for r in win if r[3][:4] == k]))
    print('4-char prefix collisions in 10-window:', len(bad4))
    for x in bad4[:40]:
        print('  ', x)
    # 3-char prefix collisions count
    bad3 = []
    for i in range(len(rows) - 9):
        win = rows[i:i+10]
        c = collections.Counter(r[3][:3] for r in win)
        for k, v in c.items():
            if v > 2:
                bad3.append((i+1, k, [r[0] for r in win if r[3][:3] == k]))
    print('3-char prefix >2 in 10-window:', len(bad3))
    for x in bad3[:20]:
        print('  ', x)
    # short first-2 distribution
    c2 = collections.Counter(r[3][:2] for r in rows)
    print('top 2-char prefixes:', c2.most_common(12))
    # exact duplicate / near duplicates
    texts = [r[3] for r in rows]
    print('exact duplicate count:', len(texts) - len(set(texts)))
    def sim(a, b):
        A = set(re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', a))
        B = set(re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', b))
        return len(A & B) / max(1, len(A | B))
    near = []
    for i in range(len(rows)):
        for j in range(i+1, len(rows)):
            x = sim(texts[i], texts[j])
            if x >= 0.5:
                near.append((round(x, 2), rows[i][0], rows[j][0]))
    near.sort(reverse=True)
    print('near duplicates (char-set jaccard>=0.5):', len(near), near[:10])
    # urgent/attention sentiment check
    print('attention/urgent non-negative:', [(r[0], r[1], r[2]) for r in rows if r[2] in 'au' and r[1] != 'NEG'])
    # non-urgent with risky words
    risky = [r[0] for r in rows if r[2] != 'u' and any(w in r[3] for w in ['不想活', '想死', '轻生', '自伤', '结束这一', '结束生命', '撑不下去'])]
    print('risky words outside urgent:', risky)
    # sample text lengths per bucket
    for bk in ['A(<=15)', 'B(16-35)', 'C(36-70)', 'D(>70)']:
        print(bk, [r[0] for r in rows if bucket(len(r[3])) == bk])
    return s, e, b

if __name__ == '__main__':
    files = sys.argv[1:] or ['part1.src']
    allrows = []
    for fn in files:
        rows = load(fn)
        report(rows, fn)
        allrows += rows
    if len(files) > 1:
        report(allrows, 'TOTAL')
