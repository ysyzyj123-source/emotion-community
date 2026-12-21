# -*- coding: utf-8 -*-
import sys, re, collections, itertools
sys.stdout.reconfigure(encoding='utf-8')
BASE = r'D:\毕设\代码\ml\data\类校园语料10000\_shards\_S01_build'

def load(fn):
    return [l.rstrip('\n').split('|', 3) for l in open(BASE + '\\' + fn, encoding='utf-8') if l.strip()]

rows = load('part1.src') + load('part2.src')
texts = [r[3] for r in rows]

def clean(t):
    return re.sub(r'[^\u4e00-\u9fffA-Za-z0-9]', '', t)

def ngrams(t, n):
    t = clean(t)
    return set(t[i:i+n] for i in range(max(0, len(t)-n+1)))

def jac(a, b):
    A, B = ngrams(a, 2), ngrams(b, 2)
    return len(A & B) / max(1, len(A | B))

pairs = []
for i in range(len(texts)):
    for j in range(i+1, len(texts)):
        pairs.append((jac(texts[i], texts[j]), rows[i][0], rows[j][0]))
pairs.sort(reverse=True)
print('top bigram-jaccard pairs:')
for s, a, b in pairs[:15]:
    print(' ', round(s, 3), a, b)
print('pairs >=0.35:', [(round(s,2), a, b) for s, a, b in pairs if s >= 0.35])

# longest common substring length for top pairs
def lcs_len(a, b):
    a, b = clean(a), clean(b)
    dp = [[0]*(len(b)+1) for _ in range(len(a)+1)]
    best = 0
    for i in range(len(a)):
        for j in range(len(b)):
            if a[i] == b[j]:
                dp[i+1][j+1] = dp[i][j] + 1
                best = max(best, dp[i+1][j+1])
    return best
lcs_pairs = sorted(((lcs_len(texts[i], texts[j]), rows[i][0], rows[j][0]) for i in range(len(texts)) for j in range(i+1, len(texts))), reverse=True)
print('top longest-common-substring (raw cleaned):', lcs_pairs[:10])

# repeated 6-char fragments (cleaned) across entries
frag = collections.Counter()
for t in texts:
    c = clean(t)
    seen = set()
    for i in range(len(c)-5):
        g = c[i:i+6]
        if g not in seen:
            seen.add(g)
            frag[g] += 1
rep = [(g, n) for g, n in frag.most_common(30) if n > 1]
print('most repeated 6-char fragments:', rep[:20])

# opening patterns
for n in (1, 2, 3, 5, 6):
    c = collections.Counter(t[:n] for t in texts)
    print(f'top {n}-char prefixes:', c.most_common(8))

# endings
c = collections.Counter(t[-4:] for t in texts)
print('top 4-char endings:', c.most_common(10))

# slang / emoji counts
slang = ['麻了','绷不住','破防','社死','摆烂','emo','救命','封神','真的会谢','救命','笑死','寄','裂开','emo了']
for w in slang:
    ids = [r[0] for r in rows if w in r[3]]
    if ids:
        print('slang', w, len(ids), ids)
emoji = [r[0] for r in rows if any(ord(ch) > 0x1F000 or ch in '☕✅' for ch in r[3]) or '≧▽≦' in r[3] or 'ヽ(' in r[3] or '๑•' in r[3] or '￣▽￣' in r[3]]
print('emoji/kaomoji entries:', len(emoji), emoji)

# forbidden patterns
bad = []
for r in rows:
    t = r[3]
    if re.search(r'1[3-9]\d{9}', t): bad.append(('phone', r[0]))
    if re.search(r'\d{17}[\dXx]', t): bad.append(('id', r[0]))
    if '作为AI' in t or '作为一个AI' in t: bad.append(('ai', r[0]))
    if re.search(r'[（(]?\s*[1-3][、.．]\s*[^\d]', t): bad.append(('list', r[0], t[:20]))
    if '"' in t or '\\' in t or '\n' in t or '\r' in t or '|' in t: bad.append(('char', r[0]))
print('forbidden pattern hits:', bad)

# topic keyword coverage
topics = {
 '挂科补考重修': ['挂','补考','重修','缓考','清考'],
 '绩点排名': ['绩点','排名','专业排','名'],
 '奖学金综测': ['奖学金','综测','评优','助学金','国励'],
 '保研': ['保研','推免','夏令营','优营','候补'],
 '考研初试': ['考研','肖四','肖八','真题','国家线','研友'],
 '复试调剂': ['复试','调剂','一志愿','进面'],
 '四六级': ['四级','六级','听力','section'],
 '课程作业论文': ['论文','作业','查重','致谢','文献'],
 '小组作业': ['小组','组员','组长','分工','同组'],
 '实验报告': ['实验','助教','数据图','误差'],
 '课程设计': ['课设','答辩','CAD','代码'],
 '大创竞赛': ['大创','竞赛','挑战杯','数学建模','建模','互联网+','SRT','科研项目'],
 '开题答辩': ['开题','答辩','盲审','预答辩'],
 '选课': ['选课','公选','通识','抢课','补退选','课表'],
 '转专业分流': ['转专业','专业分流','分流','调剂到'],
 '教资考公': ['教资','考公','省考','行测','申论','普通话','计算机二级'],
 '期末周': ['期末','刷夜','考试周','咖啡'],
 '图书馆占座': ['图书馆','占座','自习室','清座'],
 '早八点名': ['早八','点名','迟到','出勤'],
 '辅修双学位': ['辅修','双学位'],
 '毕设': ['毕设','毕业','学位证','延毕'],
 '实践学分': ['实践学分','第二课堂','学分'],
 '交换': ['交换'],
}
low = []
for k, kws in topics.items():
    n = sum(1 for t in texts if any(w in t for w in kws))
    print(f'topic {k}: {n}')
