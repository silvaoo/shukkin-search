#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
バス停ごとの時刻（MUSEさんが作る stops-<系統>.json）を確かめて、アプリが読む1つのファイルにまとめる。
  入れる所：shukkin-search/stops/src/stops-<系統>.json（MUSEさんのファイルをそのまま置く）
  できる物：shukkin-search/stops/index.json（系統の一覧と版）と stops/v/<系統>.json（系統ごと。アプリはそのダイヤで使う系統だけ読む）
            2026-12-25 から系統ごとに分けた（全部そろうと1.5MBほどになり、スマホの保存の枠を圧迫するため）。
            時刻は「発車からの分」で持つ（-1 は通過）。注意書き（note）は src にだけ残し、アプリ用には入れない。
  使い方  ：cd shukkin-search/master && python3 stops-merge.py
確かめること（仕様書 7章）：
  1 アプリの便（全ダイヤの trips）が表に全部あるか（系統・曜日・始発・発車時刻）
  2 始発の発車時刻と終点の到着時刻が、アプリと1分も違わないか
  3 時刻が後戻りしていないか、t の数が stops と同じか
  4 同じ道の便で、バス停ごとの所要時間が大きく外れていないか
引っかかったら、まとめずに止める（-f を付けると止めずにまとめる）。
"""
import json, os, sys, glob, collections, datetime, hashlib, re

HERE = os.path.dirname(os.path.abspath(__file__))
TOP  = os.path.dirname(os.path.dirname(HERE))          # リポジトリが並ぶ所
SRC  = os.path.join(TOP, 'shukkin-search', 'stops', 'src')
STOPS_DIR = os.path.join(TOP, 'shukkin-search', 'stops')
OLD_OUT = os.path.join(STOPS_DIR, 'stops.json')          # 前の1つにまとめた形（作ったら消す）
TRIPS = {'学園前Ａ':'shukkin-search/trips-a.json', '北大和Ｂ':'shukkin-search-ba/trips-ba.json', '北大和Ｃ':'shukkin-search-c/trips-c.json',
         '生駒':'shukkin-search-ikoma/trips-ikoma.json', '予備':'shukkin-search-yobi/trips-yobi.json'}
# 公式の書き方 → アプリの場所の名前（始発・終点の突き合わせと表示に使う）
ALIAS = {'学園前駅（北）':'学園前駅（北口）', '学園前駅[北]':'学園前駅（北口）', '学園前駅［北］':'学園前駅（北口）',
         '学園前駅（南）':'学園前駅（南口）', '学園前駅[南]':'学園前駅（南口）', '学園前駅［南］':'学園前駅（南口）'}
def mins(s): h, m = s.split(':'); return int(h)*60 + int(m)
# 「ヶ」と「ケ」の書き分けだけが違う名前は、アプリの場所の名前（勤務系統表の書き方）にそろえる（2026-12-25 26系統の 西千代ヶ丘二丁目）
def _norm(s):
    # 「ヶ／ケ」の書き分けと、かっこの有る無し（公式「生駒駅南口」・アプリ「生駒駅（南口）」。2026-12-26 回12〜）は同じ名前とみる
    for a in '（）()[]［］ 　': s = s.replace(a, '')
    return s.replace('ヶ', 'ケ').replace('ヵ', 'カ')
APP_NAMES = {}
for _rel in TRIPS.values():
    for _c, _p in json.load(open(os.path.join(TOP, _rel), encoding='utf-8'))['places'].items():
        if isinstance(_p, dict) and _p.get('name'): APP_NAMES.setdefault(_norm(_p['name']), _p['name'])
def name(s): return ALIAS.get(s, s)                      # 表示はこれ（公式の書き方のまま）
# 公式とアプリ（勤務系統表）で名前そのものが違う所（表示は公式のまま。便の見つけ方だけアプリの名前に読み替える）
KEY_ALIAS = {'奈良帝塚山ヒルズ': '帝塚山ヒルズ',     # 2026-12-26 回10 の44系統
             'ひかりが丘': 'ひかりが丘住宅',        # 2026-12-26 回15 の168系統（時刻はぴったり同じ）
             'あすか野センター': 'あすかのセンター',  # 2026-12-26 回16 の64系統
             '学園緑ヶ丘一丁目': '緑ヶ丘',          # 2026-12-26 回20 の33系統（北大和Ｂのアプリは「緑ヶ丘」。時刻はぴったり同じ）
             'ふれあいセンター前': 'ふれあいセンター',  # 2026-12-26 ふれあい（生駒市の時刻表）
             '青葉公園': '青葉公園前',              # 2026-12-26 回21 の31系統（北大和Ｂのアプリは「青葉公園前」）
             '高山学校前': '高山学校',              # 2026-12-26 回21 の141系統（北大和Ｂのアプリは「高山学校」）
             '轉輪王教会': '轉輪王',                # 2026-12-26 回21 の31・32系統（アプリは「轉輪王」）
             '光台七丁目': '光台7丁目',             # 2026-12-26 京都けいはんな線（予備18番）
             '京都駅八条口': '京都駅',
             '学研けいはんなプラザ': 'けいはんなプラザ'}
# アプリの中で、ダイヤによって同じ場所の書き方が違う所（2026-12-26 76系統：予備・Ｃ「さつき台休憩所」、生駒「さつき台住宅」）
APP_EQUIV = {'さつき台休憩所': 'さつき台住宅'}
def eqname(s): return APP_EQUIV.get(s, s)
def keyname(s):                                         # 便の見つけ方と終点の突き合わせ用（アプリの書き方）
    s = KEY_ALIAS.get(name(s), name(s))
    return APP_NAMES.get(_norm(s), s)

problems = []
# 公式と紙（勤務系統表）が食い違う所の直し（stops-fix.json）。乗務員は紙で走るので紙に合わせる
FIXP = os.path.join(HERE, 'stops-fix.json')
FIX = json.load(open(FIXP, encoding='utf-8')).get('fix', {}) if os.path.exists(FIXP) else {}
HOLD = json.load(open(FIXP, encoding='utf-8')).get('hold', {}) if os.path.exists(FIXP) else {}   # 出さずにおく系統
OKSEG = json.load(open(FIXP, encoding='utf-8')).get('ok_segment', {}) if os.path.exists(FIXP) else {}   # 確かめ済みの所要の外れ
OKEND = json.load(open(FIXP, encoding='utf-8')).get('ok_end', {}) if os.path.exists(FIXP) else {}       # 終点の時刻が紙と違っても公式のまま出す便
SETF = json.load(open(FIXP, encoding='utf-8')).get('set', {}) if os.path.exists(FIXP) else {}           # 紙（勤務系統表）のとおりに置く便（道筋ごと。2026-12-27）
routes, trips, srcinfo = {}, {}, []
have_v = set()
for path in sorted(glob.glob(os.path.join(SRC, 'stops-*.json'))):
    S = json.load(open(path, encoding='utf-8'))
    if str(S.get('系統')) in HOLD:
        print('保留（出さない）：', S.get('系統'), '系統 …', HOLD[str(S.get('系統'))][:40]); continue
    v = str(S['系統']); have_v.add(v)
    src_ = S.get('_出典', [])                       # 書き方がまちまちでも読む（文・文の並び・{url:…}の並び）
    src_ = [src_] if isinstance(src_, str) else src_
    srcinfo.append({'系統': v, 'ダイヤ': S.get('_ダイヤ', ''), '出典': [x.get('url', '') if isinstance(x, dict) else str(x)[:200] for x in src_]})
    # 紙のとおりに置く便（stops-fix.json の set）。同じ便（曜日・始発・発車）が公式の方にあれば、その曜日を外して置き換える
    _n = 0
    for skey, sv in SETF.items():
        sv_, sdk, sst, sdep = skey.split('|')
        if sv_ != v: continue
        Rm = {r['id']: r for r in S['routes']}
        for tr in S['trips']:
            if sdk in tr['day'] and tr['t'][0] == sdep and keyname(Rm[tr['route']]['stops'][0]) == sst:
                tr['day'] = [x for x in tr['day'] if x != sdk]
        S['trips'] = [tr for tr in S['trips'] if tr['day']]
        _n += 1; rid = f'{v}紙{_n}'
        S['routes'].append({'id': rid, 'stops': sv['停留所']})
        S['trips'].append({'route': rid, 'day': [sdk], 't': sv['時刻'], 'note': sv.get('出典', '紙')})
        print('紙のとおりに置いた：', skey, '（' + sv['停留所'][0] + '→' + sv['停留所'][-1] + ' ' + sv['時刻'][-1] + '着）')
    R = {r['id']: r for r in S['routes']}
    # 系統番号の無い便（「_」）はファイルが何枚もあり、道筋の名前（_a など）がぶつかるので、ファイル名を付けて分ける
    stem = os.path.basename(path)[len('stops-'):-len('.json')]
    RID = {r['id']: (stem + ':' + r['id'] if v == '_' else r['id']) for r in S['routes']}
    for r in S['routes']:
        if RID[r['id']] in routes:
            problems.append(f"{v} 道筋の名前 {r['id']} がほかのファイルとぶつかっている（{os.path.basename(path)}）")
        routes[RID[r['id']]] = [name(x) for x in r['stops']]
    pat = collections.defaultdict(collections.Counter)
    for tr in S['trips']:
        r = R[tr['route']]
        if len(tr['t']) != len(r['stops']):
            problems.append(f"{v} {tr['route']} {tr['t'][0]}発：時刻の数 {len(tr['t'])} とバス停の数 {len(r['stops'])} が違う"); continue
        ts = [mins(x) for x in tr['t'] if x != '-']
        if any(b < a for a, b in zip(ts, ts[1:])):
            problems.append(f"{v} {tr['route']} {tr['t'][0]}発：時刻が後戻りしている")
        pat[RID[tr['route']]][tuple(b - a for a, b in zip(ts, ts[1:]))] += 1
        for dk in tr['day']:
            key = '|'.join([v, dk, keyname(r['stops'][0]), tr['t'][0]])
            if key in trips: problems.append(f"同じ便が2回ある：{key}")
            tt = list(tr['t'])
            if key in FIX and FIX[key].get('時刻'):            # 紙に全部のバス停が載っている便は、時刻を丸ごと紙にする
                if len(FIX[key]['時刻']) == len(tt):
                    tt = list(FIX[key]['時刻']); print('紙に合わせて直した：', key, '全部のバス停')
                else:
                    problems.append(f"stops-fix.json の {key}：時刻の数 {len(FIX[key]['時刻'])} がバス停の数 {len(tt)} と違う")
            if key in FIX and FIX[key].get('終点'):
                tt[-1] = FIX[key]['終点']; print('紙に合わせて直した：', key, '終点', FIX[key]['終点'])
            trips[key] = [RID[tr['route']], tt]
    # 所要時間の外れ（区間ごとに、その道のいつもの所要より4分以上ずれていたら知らせる）
    for rid, c in pat.items():
        allp = list(c.elements())
        for p in set(allp):
            for i, gap in enumerate(p):
                usual = sorted(q[i] for q in allp)[len(allp)//2]
                if abs(gap - usual) >= 4:
                    if f"{v}|{routes[rid][i]}→{routes[rid][i+1]}" in OKSEG: continue   # 確かめ済み（stops-fix.json の ok_segment）
                    problems.append(f"{v} {rid}：{routes[rid][i]}→{routes[rid][i+1]} の所要 {gap}分（いつもは{usual}分）。写し間違いでないか確かめる")

# アプリの便と突き合わせ
autofix = []
okend = []
held = set()
sliced = []
def slice_find(v, dk, f, d, to, a):
    """同じ系統・曜日の便のうち、途中に「f を d に通る」所がある便を探し、そこから先（to に a で着く所まで）を切り出す"""
    for k2, (rid, tt) in list(trips.items()):
        v2, dk2 = k2.split('|')[:2]
        if v2 != v or dk2 != dk: continue
        names = routes[rid]
        for i in range(1, len(names)):
            if tt[i] != d or keyname(names[i]) != f: continue
            j = next((j for j in range(i + 1, len(names)) if keyname(names[j]) == to and tt[j] == a), len(names) - 1)
            nid = f'{rid}:{i}-{j}'
            routes[nid] = names[i:j + 1]
            return [nid, tt[i:j + 1]]
    return None
for dn, rel in TRIPS.items():
    d = json.load(open(os.path.join(TOP, rel), encoding='utf-8')); P = d['places']
    nm = lambda c: P[c]['name'] if isinstance(P.get(c), dict) and P[c].get('name') else c
    seen = set()
    for no, x in d['dials'].items():
        for dk in ('平', '土', '日祝'):
            e = x.get(dk)
            if not isinstance(e, dict): continue
            lists = [e.get('list', [])] + [z.get('list', []) for z in (e.get('vars') or [])] + ([e['alt'].get('list', [])] if e.get('alt') else [])
            for L in lists:
                for t in L:
                    # 系統番号の無い便は「_」の組で見る（ふれあい・京都けいはんな線など。アプリは系統の名前を出さず、バス停のボタンだけ出す）
                    tv = str(t['v']) if t.get('v') else '_'
                    if t.get('k') or not t.get('d') or tv not in have_v: continue
                    key = '|'.join([tv, dk, nm(t['f']), t['d']])
                    if key in seen: continue
                    seen.add(key)
                    if key not in trips and eqname(nm(t['f'])) != nm(t['f']):
                        k2 = '|'.join([tv, dk, eqname(nm(t['f'])), t['d']])
                        if k2 in trips: trips[key] = trips[k2]      # アプリのそのダイヤの書き方でも引けるようにする
                    if key not in trips:
                        # 途中のバス停から受け持つ便（交代など。2026-12-26 168系統 西白庭台二丁目7:13発＝ひかりが丘7:06発の途中）
                        hit = slice_find(tv, dk, nm(t['f']), t['d'], nm(t['t']), t.get('a'))
                        if hit:
                            trips[key] = hit; sliced.append(f"{dn}{no}番 {key} → {hit[0].split(':')[0]} の途中から")
                        else:
                            if tv != '_': problems.append(f"表に無い便：{dn}{no}番 {key}")   # 系統番号の無い便（競輪など）は、入れていない物が多いので知らせない
                            continue
                    rid, tt = trips[key][0], trips[key][1]
                    # 決まり（2026-12-26 つとむーんTさんと決めた）：終点の名前が同じで、着く時刻が1分だけ違う時は、
                    # 紙（勤務系統表＝アプリの時刻）に合わせて自動で直す。直した便は毎回知らせる。2分以上は止めて紙で確かめる
                    if eqname(keyname(routes[rid][-1])) == eqname(nm(t['t'])) and t.get('a') and tt[-1] != t['a'] and abs(mins(tt[-1]) - mins(t['a'])) == 1:
                        prev = [x for x in tt[:-1] if x != '-']
                        if not prev or mins(prev[-1]) <= mins(t['a']):
                            autofix.append(f"{dn}{no}番 {key}  終点 {routes[rid][-1]} 表 {tt[-1]} → 紙 {t['a']}")
                            tt[-1] = t['a']
                    if (eqname(keyname(routes[rid][-1])) != eqname(nm(t['t'])) or tt[-1] != t.get('a')) and key in OKEND:
                        okend.append(f"{dn}{no}番 {key}  アプリ {nm(t['t'])} {t.get('a')} ／ 表 {routes[rid][-1]} {tt[-1]}")
                    elif eqname(keyname(routes[rid][-1])) != eqname(nm(t['t'])) or tt[-1] != t.get('a'):
                        held.add(key)     # この便だけ出さずにおく（ほかの便は出す。2026-12-26）
                        problems.append(f"終点が違う：{dn}{no}番 {key}  アプリ {nm(t['t'])} {t.get('a')} ／ 表 {routes[rid][-1]} {tt[-1]}")

print(f"系統 {sorted(have_v, key=lambda s: (len(s), s))}  道 {len(routes)}  便 {len(trips)}")
if sliced:
    print('◇ 途中のバス停から受け持つ便（前の便の途中から切り出した） ' + str(len(sliced)) + '便'); [print('  ' + a) for a in sliced]
if autofix:
    print('☆ 終点が1分だけ違ったので紙（アプリ）に合わせた ' + str(len(autofix)) + '便'); [print('  ' + a) for a in autofix]
if okend:
    print('◎ 終点の時刻は紙と違うが、公式のまま出す（stops-fix.json の ok_end） ' + str(len(okend)) + '便'); [print('  ' + a) for a in okend]
# 終点が合わない便は、その便だけ出さない（紙で確かめて stops-fix.json に書けば出る）。
# それ以外の引っかかり（時刻の数・後戻り・所要の外れ・表に無い便など）は今まで通り止める（-f で無理に進める）
# 表に無い便も止めない（その便はバス停が出ないだけ。2026-12-26）
hold_only = [p for p in problems if p.startswith(('終点が違う：', '表に無い便：'))]
blocking  = [p for p in problems if not p.startswith(('終点が違う：', '表に無い便：'))]
if problems:
    print('★ 引っかかった所 ' + str(len(problems)) + '件'); [print('  ' + p) for p in problems]
    if held:
        print('  → 終点が合わない ' + str(len(held)) + '便は、その便だけ出さずにおく（ほかは出す）')
        if '-f' not in sys.argv:
            for k in held: trips.pop(k, None)
    if blocking and '-f' not in sys.argv: sys.exit(1)
else:
    print('確かめた所は全部合格')
# 系統ごとに書き出す
by_v = collections.defaultdict(lambda: {'routes': {}, 'trips': {}})
for key, (rid, tt) in trips.items():
    v, dk, frm, dep = key.split('|')
    d0 = mins(dep)
    by_v[v]['trips']['|'.join([dk, frm, dep])] = [rid, [(-1 if x == '-' else mins(x) - d0) for x in tt]]
    by_v[v]['routes'][rid] = routes[rid]
vdir = os.path.join(STOPS_DIR, 'v'); os.makedirs(vdir, exist_ok=True)
for f in glob.glob(os.path.join(vdir, '*.json')):
    if os.path.basename(f)[:-5] not in by_v: os.remove(f)          # src から消えた系統
index, total = {}, 0
for v, body in sorted(by_v.items(), key=lambda kv: (len(kv[0]), kv[0])):
    txt = json.dumps(dict(v=v, **body), ensure_ascii=False, separators=(',', ':'))
    open(os.path.join(vdir, v + '.json'), 'w', encoding='utf-8').write(txt)
    index[v] = hashlib.md5(txt.encode('utf-8')).hexdigest()[:8]
    total += len(txt.encode('utf-8'))
# 読みがな（逆引きでひらがなで打っても出るように）。読みの無いバス停は一覧で知らせる（止めはしない）
YOMI_F = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'stops-yomi.json')
yomi = json.load(open(YOMI_F, encoding='utf-8'))['yomi'] if os.path.exists(YOMI_F) else {}
def ynorm(s):
    s = re.sub(r'\uFF08(乗車|降車)のみ\uFF09', '', s)
    s = re.sub(r'[\uFF08\uFF09()\[\]\uFF3B\uFF3D\s\u3000]', '', s).replace('ヶ', 'ケ').replace('ヵ', 'カ')
    return ''.join(chr(ord(c) - 0x60) if '\u30A1' <= c <= '\u30F4' else chr(ord(c) - 0xFEE0) if ('\uFF10' <= c <= '\uFF19' or '\uFF21' <= c <= '\uFF3A' or '\uFF41' <= c <= '\uFF5A') else c for c in s).lower()
_yk = {ynorm(k) for k in yomi}
_noy = sorted({n for b in by_v.values() for r in b['routes'].values() for n in r if ynorm(n) not in _yk})
if _noy:
    print('★ 読みがなの無いバス停（stops-yomi.json に足してください。ひらがなで探すと出ません）：')
    for n in _noy: print('   ', n)
json.dump({'_説明': 'バス停ごとの時刻の系統の一覧（stops-merge.py が作る。直接直さない）。値は中身の版（変わったら読み直す）',
           '_まとめた日': datetime.date.today().isoformat(), '_出典': srcinfo, 'v': index, 'yomi': yomi},
          open(os.path.join(STOPS_DIR, 'index.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
if os.path.exists(OLD_OUT): os.remove(OLD_OUT)
print('書いた： stops/index.json と stops/v/ に', len(index), '系統、合わせて', total, 'バイト')
