# -*- coding: utf-8 -*-
"""Independent final validator for S01 deliverables (reads the JSONL files only)."""
import json, os, re, sys, collections
sys.stdout.reconfigure(encoding='utf-8')

OUT = r'D:\毕设\代码\ml\data\类校园语料10000\_shards'
FILES = [os.path.join(OUT, 'S01.part1.jsonl'), os.path.join(OUT, 'S01.part2.jsonl')]
KEYS = ['text', 'category', 'sentiment', 'emergency']
errors = []
all_objs = []

for path in FILES:
    raw = open(path, 'rb').read()
    if raw.startswith(b'\xef\xbb\xbf'):
        errors.append((path, 'BOM present'))
    if b'\r' in raw:
        errors.append((path, 'CR present'))
    if not raw.endswith(b'\n'):
        errors.append((path, 'missing final newline'))
    try:
        content = raw.decode('utf-8')
    except UnicodeDecodeError as e:
        errors.append((path, 'utf8 decode: %s' % e))
        continue
    lines = content.split('\n')
    if lines and lines[-1] == '':
        lines = lines[:-1]
    blank = [i + 1 for i, l in enumerate(lines) if not l.strip()]
    if blank:
        errors.append((path, 'blank lines at %s' % blank[:5]))
    objs = []
    for i, line in enumerate(lines, 1):
        if line != line.strip():
            errors.append((path, i, 'leading/trailing whitespace'))
        try:
            o = json.loads(line)
        except Exception as e:
            errors.append((path, i, 'json error: %s' % e))
            continue
        if not isinstance(o, dict):
            errors.append((path, i, 'not object'))
            continue
        if list(o.keys()) != KEYS:
            errors.append((path, i, 'keys=%r' % list(o.keys())))
        if set(o.keys()) != set(KEYS):
            continue
        for k in KEYS:
            if not isinstance(o[k], str):
                errors.append((path, i, 'non-string %s' % k))
        if o.get('category') != '学业':
            errors.append((path, i, 'category=%r' % o.get('category')))
        if o.get('sentiment') not in ('negative', 'neutral', 'positive'):
            errors.append((path, i, 'sentiment=%r' % o.get('sentiment')))
        if o.get('emergency') not in ('normal', 'attention', 'urgent'):
            errors.append((path, i, 'emergency=%r' % o.get('emergency')))
        t = o.get('text', '')
        if not t or t != t.strip():
            errors.append((path, i, 'empty/outer-space text'))
        if len(t) > 180:
            errors.append((path, i, 'text too long %d' % len(t)))
        if '\n' in t or '\r' in t or '\t' in t:
            errors.append((path, i, 'control char in text'))
        if re.search(r'1[3-9]\d{9}', t):
            errors.append((path, i, 'phone-like digit run'))
        if re.search(r'\d{17}[\dXx]', t):
            errors.append((path, i, 'id-like digit run'))
        objs.append(o)
    all_objs.extend(objs)
    print(f'{os.path.basename(path)}: lines={len(lines)}, parsed={len(objs)}')

print('\nTOTAL =', len(all_objs))
sc = collections.Counter(o['sentiment'] for o in all_objs)
ec = collections.Counter(o['emergency'] for o in all_objs)
cc = collections.Counter(o['category'] for o in all_objs)
print('sentiment:', dict(sc), '=> expected negative=143 neutral=78 positive=39')
print('emergency:', dict(ec), '=> confirmed quota normal=223 attention=33 urgent=4')
print('category :', dict(cc))
for name, counter, expected in [('sentiment', sc, {'negative': 143, 'neutral': 78, 'positive': 39}),
                                 ('emergency', ec, {'normal': 223, 'attention': 33, 'urgent': 4})]:
    if dict(counter) != expected:
        errors.append((name, dict(counter), 'quota mismatch'))
if cc != {'学业': len(all_objs)}:
    errors.append(('category', dict(cc)))

# per-part quota balance
for path in FILES:
    pass

# length buckets
def bucket(n):
    if n <= 15: return '<=15'
    if n <= 35: return '16-35'
    if n <= 70: return '36-70'
    return '>70'
bc = collections.Counter(bucket(len(o['text'])) for o in all_objs)
print('length buckets:', {k: bc[k] for k in ['<=15', '16-35', '36-70', '>70']})
lens = [len(o['text']) for o in all_objs]
print('length min/max/avg: %d / %d / %.1f' % (min(lens), max(lens), sum(lens) / len(lens)))
if bc != {'<=15': 39, '16-35': 104, '36-70': 78, '>70': 39}:
    errors.append(('length buckets', dict(bc)))

# prefix sliding-window rule (4-char opening, <=1 per any 10 consecutive)
bad = []
for i in range(len(all_objs) - 9):
    win = all_objs[i:i+10]
    c = collections.Counter(o['text'][:4] for o in win)
    for k, v in c.items():
        if v > 1:
            bad.append((i + 1, k, v))
print('4-char opening collisions in any 10-window:', len(bad), bad[:10])
if bad:
    errors.append(('prefix', bad[:5]))

# exact / near duplicates
texts = [o['text'] for o in all_objs]
print('exact duplicate texts:', len(texts) - len(set(texts)))
if len(texts) != len(set(texts)):
    errors.append(('duplicates', 'exact'))
def sig(t):
    return set(re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', t))
mx = 0
for i in range(len(texts)):
    for j in range(i + 1, len(texts)):
        A, B = sig(texts[i]), sig(texts[j])
        jac = len(A & B) / max(1, len(A | B))
        mx = max(mx, jac)
print('max char-set jaccard between any two entries: %.3f' % mx)
if mx >= 0.5:
    errors.append(('similarity', mx))

# label sanity
bad_em = [(i + 1, o['sentiment'], o['emergency']) for i, o in enumerate(all_objs) if o['emergency'] in ('attention', 'urgent') and o['sentiment'] != 'negative']
print('attention/urgent with non-negative sentiment:', bad_em)
if bad_em:
    errors.append(('label', bad_em))
risky = ['不想活', '想死', '轻生', '自伤', '结束生命', '结束这一切', '撑不下去', '想结束', '伤害自己']
nonurgent_risky = [(i + 1, w, o['text'][:20]) for i, o in enumerate(all_objs) if o['emergency'] != 'urgent' for w in risky if w in o['text']]
print('risky wording outside urgent:', nonurgent_risky)
if nonurgent_risky:
    errors.append(('risky outside urgent', nonurgent_risky))
urgents = [(i + 1, o['text']) for i, o in enumerate(all_objs) if o['emergency'] == 'urgent']
print('urgent entries (count=%d):' % len(urgents))
for i, t in urgents:
    print('  #%d %s' % (i, t))

# attention list sanity
atts = [(i + 1, o['text'][:24]) for i, o in enumerate(all_objs) if o['emergency'] == 'attention']
print('attention count:', len(atts))

# emoji/slang presence
emoji_entries = [i + 1 for i, t in enumerate(texts) if any(ord(ch) > 0x1F000 or ch in '☕✅' for ch in t) or '≧▽≦' in t or 'ヽ(' in t or '๑•' in t or '￣▽￣' in t]
print('entries with emoji/kaomoji:', len(emoji_entries), emoji_entries)

# structural: one object per line, show samples
print('\nsample lines:')
for path in FILES:
    with open(path, encoding='utf-8') as f:
        for _ in range(2):
            print(' ', f.readline().rstrip('\n'))
print('\nERRORS:', len(errors))
for e in errors:
    print('  !!', e)
print('\nRESULT:', 'PASS' if not errors else 'FAIL')
