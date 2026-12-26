#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MUSEさんに渡す「これから集める系統と便の一覧」を作る（バス停ごとの時刻・第2段階と第3段階）。
  使い方：cd shukkin-search/master && python3 stops-todo.py [書き出す先.md]
  ・アプリの便（全ダイヤの trips）を、系統・曜日・始発・発車時刻で重ならないように集める
  ・stops/src/ にもうある系統と曜日は「済」にして、便の一覧からは外す
  ・学園前Ａで走る系統を先に（第2段階）、ほかを後に（第3段階）。どちらも便の多い順
  ・何回かに分ける（1回およそ PER 本まで。大きい系統は1つで1回）
系統が増えたり、ダイヤ改正があったりした時は、作り直せばよい。
"""
import json, os, sys, glob, collections, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
TOP  = os.path.dirname(os.path.dirname(HERE))
SRC  = os.path.join(TOP, 'shukkin-search', 'stops', 'src')
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
OUT  = ARGS[0] if ARGS else os.path.join(HERE, 'stops-todo.md')
START = int(next((a.split('=')[1] for a in sys.argv[1:] if a.startswith('--start=')), '1'))   # 最初の回の番号（済んだ回の続きから数える時）
# 第3段階はダイヤの順に進める（2026-12-26 つとむーんTさん：生駒から。予備の残りは全部生駒の系統）
DIA_ORDER = ['生駒', '北大和Ｃ', '北大和Ｂ', '予備']
TRIPS = {'学園前Ａ':'shukkin-search/trips-a.json', '北大和Ｂ':'shukkin-search-ba/trips-ba.json', '北大和Ｃ':'shukkin-search-c/trips-c.json',
         '生駒':'shukkin-search-ikoma/trips-ikoma.json', '予備':'shukkin-search-yobi/trips-yobi.json'}
DAYS = ('平', '土', '日祝')
DAYNAME = {'平': '平日', '土': '土曜', '日祝': '日曜・祝日'}
PER = 330            # 1回分の目安（便の数）
def mins(s): h, m = s.split(':'); return int(h)*60 + int(m)
def vkey(v): return (len(v), v)

# --- アプリの便を集める -------------------------------------
trips = {}                                   # (系統, 曜日, 始発, 発) → [終点, 着, ダイヤの集まり]
rev = collections.defaultdict(set)          # 系統 → 改正日
for dn, rel in TRIPS.items():
    d = json.load(open(os.path.join(TOP, rel), encoding='utf-8')); P = d['places']
    r = d.get('meta', {}).get('revision', '')
    nm = lambda c: P[c]['name'] if isinstance(P.get(c), dict) and P[c].get('name') else c
    for no, x in d['dials'].items():
        for dk in DAYS:
            e = x.get(dk)
            if not isinstance(e, dict): continue
            lists = [e.get('list', [])] + [z.get('list', []) for z in (e.get('vars') or [])] + ([e['alt'].get('list', [])] if e.get('alt') else [])
            for L in lists:
                for t in L:
                    v = str(t.get('v'))
                    if t.get('k') or not t.get('d') or v in ('None', '文', ''): continue   # 回送・休憩・スクール便・系統なしは入れない
                    k = (v, dk, nm(t['f']), t['d'])
                    trips.setdefault(k, [nm(t['t']), t.get('a'), set()])[2].add(dn)
                    rev[v].add(r)

# --- もうある分（stops/src） --------------------------------
done = set()                                 # (系統, 曜日)
for path in glob.glob(os.path.join(SRC, 'stops-*.json')):
    S = json.load(open(path, encoding='utf-8'))
    for tr in S['trips']:
        for dk in tr['day']: done.add((str(S['系統']), dk))

# --- 系統ごとにまとめる -------------------------------------
by_v = collections.defaultdict(lambda: collections.defaultdict(list))   # 系統 → 曜日 → 便
in_a = collections.Counter()
for (v, dk, f, dep), (to, arr, dset) in trips.items():
    by_v[v][dk].append((f, dep, to, arr))
    if '学園前Ａ' in dset: in_a[v] += 1
dias_of = collections.defaultdict(set)
for (v, dk, f, dep), (to, arr, dset) in trips.items(): dias_of[v] |= dset

def todo_count(v): return sum(len(by_v[v][dk]) for dk in DAYS if (v, dk) not in done)
def all_count(v):  return sum(len(by_v[v][dk]) for dk in DAYS)
stage2 = sorted([v for v in by_v if in_a[v]], key=lambda v: (-in_a[v], vkey(v)))
def dia_of(v): return next((dn for dn in DIA_ORDER if dn in dias_of[v]), '予備')
stage3 = sorted([v for v in by_v if not in_a[v]], key=lambda v: (DIA_ORDER.index(dia_of(v)), -all_count(v), vkey(v)))

# 回に分ける（済の系統は外す）
def batches(vs):
    out, cur, n = [], [], 0
    for v in vs:
        c = todo_count(v)
        if c == 0: continue
        if cur and n + c > PER:
            out.append(cur); cur, n = [], 0
        cur.append(v); n += c
    if cur: out.append(cur)
    return out
b2 = batches(stage2)
b3, b3dia = [], []
for dn in DIA_ORDER:
    for b in batches([v for v in stage3 if dia_of(v) == dn]):
        b3.append(b); b3dia.append(dn)
# 小さすぎる回（60本未満）は、1つ前の回にまとめる
k = 1
while k < len(b3):
    if sum(todo_count(v) for v in b3[k]) < 60:
        b3[k-1] += b3[k]; del b3[k]; del b3dia[k]
    else:
        k += 1
b3dia = ['・'.join(dict.fromkeys(dia_of(v) for v in b)) for b in b3]
def bname(i):        # i は 0 から
    return f'回{START + i}'
def bstage(i, long=False):
    if i < len(b2): return '第2段階：学園前Ａで走る系統' if long else '第2段階'
    dn = b3dia[i - len(b2)]
    return f'第3段階：{dn}ダイヤ' if long else f'第3段階・{dn}'

def section_name(v):
    pairs = collections.Counter()
    for dk in DAYS:
        for f, dep, to, arr in by_v[v][dk]: pairs[(f, to)] += 1
    seen, names = set(), []
    for (f, to), _ in pairs.most_common():
        if (to, f) in seen or (f, to) in seen: continue
        seen.add((f, to))
        names.append(f'{f}（循環）' if f == to else (f'{f} ⇔ {to}' if (to, f) in pairs else f'{f} → {to}'))
    return '／'.join(names[:4]) + ('　ほか' if len(names) > 4 else '')

# --- 書き出す ------------------------------------------------
L = []
w = L.append
today = datetime.date.today().isoformat()
total_todo = sum(todo_count(v) for v in by_v)
w('# バス停ごとの時刻 — これから集める系統と便の一覧（MUSEさんへ）')
w('')
w(f'作った日：{today}（Claude が `master/stops-todo.py` でアプリのデータから作成）')
w('決まり・データの形は「仕様書_バス停ごとの時刻データ」のとおりです。この一覧は、その第2段階・第3段階の作業表です。')
if START > 1:
    w(f'**{today} 作り直し**：回{START - 1}までは済み（または作業中）です。この表は回{START}からの続きです。'
      '第3段階は**ダイヤの順（' + '→'.join(DIA_ORDER[:3]) + '）**に並べ直しました（予備の残りの系統は生駒の系統なので、生駒が済むと予備もそろいます）。')
w('')
w('## 進め方')
w('')
w(f'1. **回{START}から順に**集めて、GitHub の `shukkin-search` の **`stops/src/` だけ**に置いてください（ほかのファイルは触らない）。置いたら、つとむーんTさん経由で「回◯入れたで」と Claude に知らせてください。')
w('2. Claude が機械で確かめ（仕様書7章）、合格した系統からダイヤ内容に出します。引っかかった所は一覧にして返します。')
w('2-2. 時刻表を日付で見る時は、**12/30〜1/3（年末年始ダイヤ）を避けて**ください。NAVITIME との照らし合わせは、10便に1便ほどで十分です。')
w('3. **1つの系統につき1ファイル**（`stops-<系統>.json`）。**平日・土曜・日祝をまとめて1ファイル**にしてください（同じ時刻表のページに載っているので）。')
w('4. 下の便は「アプリに入っている便」＝**最低限そろっていてほしい便**です。時刻表にあるほかの便（よその営業所の便など）も入れてかまいません。')
w('5. 始発の発車時刻と終点の到着時刻が、下の時刻と**1分でも違ったら**、公式のとおりに書いて、`_わからない` にその便を書いてください（アプリの側が間違っているかもしれないので、こちらで確かめます）。')
w('6. 「文」のスクール便、系統のない便は入っていません（入れなくてよい）。')
w('7. `_ダイヤ` には、見た時刻表の改正日を書いてください。参考：アプリのデータは 学園前Ａ・生駒・予備＝2026-03-14改正、北大和Ｂ・Ｃ＝2026-10-01改正。')
full_done = sorted({v for (v, dk) in done if todo_count(v) == 0}, key=vkey)
part_done = sorted({v for (v, dk) in done if todo_count(v) > 0}, key=vkey)
if full_done:
    w('8. 済んだ系統：' + '・'.join(f'**{v}系統**' for v in full_done) + '（アプリにある便は全部そろっています。下の一覧には出していません）。')
if part_done:
    w('9. 一部の曜日だけ済んでいる系統：' + '・'.join(f'**{v}系統**' for v in part_done)
      + '。今のファイルの便を**消さずに**、残りの曜日を足した完全版を作ってください（同じ系統のファイルは丸ごと入れ替えるため）。')
w('')
w(f'これから集める便：**{total_todo}本**（曜日ごとに数えた数。同じ時刻で `["平","土"]` にまとめられる便はもっと少なくなります）。')
w('')
w('## 一覧（回ごと）')
w('')
w('| 回 | 系統 | 本数 |')
w('|---|---|---|')
for i, b in enumerate(b2 + b3):
    w(f'| {bname(i)}（{bstage(i)}） | ' + '・'.join(b) + f' | {sum(todo_count(v) for v in b)} |')
dn_done = sorted({v for (v, dk) in done}, key=vkey)
if dn_done:
    w('| 済 | ' + '・'.join(dn_done) + ' | |')
w('')

for i, b in enumerate(b2 + b3):
    w('---')
    w('')
    w(f'## {bname(i)}（{bstage(i, True)}）')
    w('')
    for v in b:
        cnt = '・'.join(f'{DAYNAME[dk]}{len(by_v[v][dk])}本' + ('（済）' if (v, dk) in done else '') for dk in DAYS if by_v[v][dk])
        w(f'### {v}系統　{section_name(v)}')
        w('')
        w(f'{cnt}　／　走るダイヤ：' + '・'.join(x for x in TRIPS if x in dias_of[v]))
        w('')
        for dk in DAYS:
            if not by_v[v][dk] or (v, dk) in done: continue
            w(f'**{DAYNAME[dk]}**')
            w('')
            grp = collections.defaultdict(list)
            for f, dep, to, arr in by_v[v][dk]: grp[(f, to)].append((dep, arr))
            for (f, to), lst in sorted(grp.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                lst.sort(key=lambda x: mins(x[0]))
                w(f'- {f} → {to}（{len(lst)}本）：' + '、'.join(f'{a}→{b}' for a, b in lst))
            w('')

open(OUT, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
print('書いた：', OUT, os.path.getsize(OUT), 'バイト')
print('第2段階', len(b2), '回 ／ 第3段階', len(b3), '回 ／ これから', total_todo, '本')
for i, b in enumerate(b2 + b3):
    print(f'  {bname(i)}', '・'.join(b), sum(todo_count(v) for v in b))
