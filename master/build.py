# -*- coding: utf-8 -*-
# ==========================================================
#  出退勤検索くん — 5アプリの配布ファイルを作る
#
#  作るもの（1アプリにつき4つ）
#    index.html     ← master.html
#    manifest.json  ← master-manifest.json
#    sw.js          ← master-sw.js
#    share.html     ← master-share.html
#
#  使い方
#    python3 build.py         版番号はそのまま作り直す
#    python3 build.py bump    版番号を1つ繰り上げてから作る（更新を配るとき）
#    配布先の index.html に master.html に無い変更があると止まる（分かった上なら force を足す）
#
#  版番号（sw.js の v112 など）は各リポジトリの sw.js から自動で読みます。
#  bump を付ければこの中で繰り上げるので、
#  「sw.js を先に手で上げてから生成する」という手順はもう要りません。
# ==========================================================
import io, json, re, sys, os

HERE = os.path.dirname(os.path.abspath(__file__))
# 5つのリポジトリが並んでいる場所。
# このファイルは <どこか>/shukkin-search/master/build.py にあるので、
# 2つ上へ戻れば <どこか>/ = 各リポジトリが並ぶ場所になる。
WORK = os.path.abspath(os.path.join(HERE, "..", ".."))

# 生成するファイル（雛形 → 出来上がりの名前）
TEMPLATES = [
    ("master.html",          "index.html"),
    ("master-manifest.json", "manifest.json"),
    ("master-sw.js",         "sw.js"),
    ("master-share.html",    "share.html"),
    ("master-qr.js",         "qr.js"),
    ("master-robots.txt",    "robots.txt"),
    ("master-lp.html",       "lp.html"),
]

BUMP = len(sys.argv) > 1 and sys.argv[1] == "bump"

apps = json.load(io.open(os.path.join(HERE, "apps.json"), encoding="utf-8"))

# 画面に出す版番号。ここ1か所だけで持つ。
# 以前は master.html の中の文字列を手で書き換えていたが、
# 書き換えに失敗しても気づけず、2.71 のまま何十版も進んでしまった。
VER_PATH = os.path.join(HERE, "version.txt")
APP_LABEL = "バージョン " + io.open(VER_PATH, encoding="utf-8").read().strip()
print("画面に出す版:", APP_LABEL)

# 雛形をまとめて読み込む
src = {}
for tpl, out in TEMPLATES:
    path = os.path.join(HERE, tpl)
    if not os.path.exists(path):
        print("!! 雛形が見つかりません:", tpl)
        sys.exit(1)
    src[tpl] = io.open(path, encoding="utf-8").read()

# 文字の大きさの設定が効かない書き方を探す。
# 2026-10-03 から、文字の大きさは calc(14px * var(--fs, 1)) の形で書く決まり。
# ふつうに 14px と書くと、その文字だけ「文字の大きさ」で変わらなくなる。
# ただし次は、わざと固定にしているので見逃す。
#   入力欄 … iPhoneは16px未満の入力欄を押すと画面を勝手に拡大するため
#   右上の「表示の設定」の小窓 … 文字を大きくしすぎても操作できるように
#   カレンダーのマス … var(--u) で別に合わせている
def check_font_px(text):
    px = re.compile(r"font-size:\s*[0-9.]+px")
    ok_sel = re.compile(r"(^|[\s,>+~(])(input|textarea|select)\b|#\w*Input|-input\b|disp-pop|dsp-|rescal-grid", re.I)
    bad = []
    def line_of(pos):
        return text.count("\n", 0, pos) + 1
    # CSS の中
    for sm in re.finditer(r"<style>(.*?)</style>", text, re.S):
        css = re.sub(r"\{\{[A-Z0-9_]+\}\}", "XX", sm.group(1))
        base = sm.start(1)
        for rm in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
            if ok_sel.search(rm.group(1).strip()):
                continue
            for fm in px.finditer(rm.group(2)):
                bad.append(line_of(base + rm.start(2) + fm.start()))
    # style属性やJSの中。入力欄のタグは見逃す
    rest = re.sub(r"<style>.*?</style>", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    rest = re.sub(r"<(input|textarea|select)\b[^>]*>", lambda m: "\n" * m.group(0).count("\n"), rest)
    for fm in px.finditer(rest):
        bad.append(line_of(fm.start()))
    return sorted(set(bad))

bad = check_font_px(src["master.html"])
if bad:
    print("!! 文字の大きさに倍率が付いていません。master.html の行:", bad)
    print("   font-size: 14px ではなく font-size: calc(14px * var(--fs, 1)) と書いてください")
    sys.exit(1)

# --- 他のダイヤの改正 ---------------------------------------
# 代走で他のダイヤを選んだときも、改正日を過ぎていれば新しいデータを読むため。
# apps.json の NEXT_REV / NEXT_JSON から作り、全アプリに同じものを入れる。
# 以前は master.html に古いファイル（dia-ba.json）を決め打ちしていて、
# 学園前で北大和Ｂ9番の代走を入れると3月改正の時刻が出ていた（2026-11-01 修正）
def calc_other_revs(apps):
    other_revs = {}
    for _repo, _c in apps.items():
        if _c.get("NEXT_REV") and _c.get("NEXT_JSON") and _c.get("ID") != "all":
            other_revs[_c["ID"]] = {"rev": _c["NEXT_REV"],
                                    "url": "../" + _repo + "/" + re.sub(r"^\./", "", _c["NEXT_JSON"])}
    return json.dumps(other_revs, ensure_ascii=False, separators=(",", ":"))
OTHER_REVS_JS = calc_other_revs(apps)

# スペシャル検索くんで、ダイヤを切り替えたらそのダイヤのアプリの色にする（2026-11-09 乗務員さんより）。
# apps.json の色をダイヤごとにまとめて、全アプリに同じものを入れる（使うのはスペシャルだけ）
def calc_dia_themes(apps):
    dia_themes = {}
    for _repo, _c in apps.items():
        if _c.get("ID") and _c.get("ID") != "all":
            dia_themes[_c["ID"]] = {
                "d": {"cyan": _c["COLOR_DARK"], "green": _c["GREEN_D"], "orange": _c["ORANGE_D"],
                      "text": _c["TEXT_D"], "border": _c["BORDER_D"]},
                "l": {"cyan": _c["COLOR_LIGHT"], "green": _c["GREEN_L"], "orange": _c["ORANGE_L"],
                      "text": _c["TEXT_L"], "border": _c["BORDER_L"]},
                "x": {"on-cyan": _c["ON_CYAN"], "band-bg": _c["BAND_BG"], "band-tx": _c["BAND_TX"],
                      "soon-a": _c["SOON_A"], "soon-b": _c["SOON_B"], "soon-tx": _c["SOON_TX"],
                      "soon-shadow": _c["SOON_SHADOW"]},
            }
    return json.dumps(dia_themes, ensure_ascii=False, separators=(",", ":"))
DIA_THEMES_JS = calc_dia_themes(apps)

# --- 配布先の index.html が直接直されていないか調べる ----------------
# 2026-12-25：12/23 に系統番号クイズが各アプリの index.html だけに入っていて
# master.html に無かったため、次の配布でクイズが全アプリから消えた（すぐ戻した）。
# そこで、今の index.html が「前回コミットした master.html から作った物」と同じか確かめる。
# 違えば、master.html に無い行を見せて止める（分かった上で上書きする時は force を付ける）。
#   python3 build.py bump force
# 先に各リポジトリで git pull しておくこと（後から pull すると、ここで気づけない）。
import subprocess
def git_head(path):
    try:
        return subprocess.run(["git", "-C", os.path.join(WORK, "shukkin-search"), "show", "HEAD:master/" + path],
                              capture_output=True, check=True).stdout.decode("utf-8")
    except Exception:
        return None

def fill(text, cfg):
    for key, val in cfg.items():
        text = text.replace("{{" + key + "}}", val)
    return text

FORCE = "force" in sys.argv[1:]
_h_master, _h_apps, _h_ver = git_head("master.html"), git_head("apps.json"), git_head("version.txt")
if _h_master and _h_apps and _h_ver:
    _h_apps = json.loads(_h_apps)
    drift = []
    for repo, _c in _h_apps.items():
        live = os.path.join(WORK, repo, "index.html")
        sw = os.path.join(WORK, repo, "sw.js")
        if not (os.path.exists(live) and os.path.exists(sw)):
            continue
        m = re.search(r"shukkin-v(\d+)", io.open(sw, encoding="utf-8").read())
        cfg = dict(_c, REPO=repo, OTHER_REVS=calc_other_revs(_h_apps), DIA_THEMES=calc_dia_themes(_h_apps),
                   SWVER="v" + (m.group(1) if m else "0"), APP_LABEL="バージョン " + _h_ver.strip())
        now = io.open(live, encoding="utf-8").read()
        if now == fill(_h_master, cfg):
            continue
        # 前回作った物をコピーしただけ（まだコミット前）なら、直接直したのではない
        last = os.path.join(HERE, "out-" + repo, "index.html")
        if os.path.exists(last) and io.open(last, encoding="utf-8").read() == now:
            continue
        exp_lines = set(fill(_h_master, cfg).split("\n"))
        drift.append((repo, [l for l in now.split("\n") if l not in exp_lines]))
    if drift:
        print("!! master.html に無い変更が、配布先の index.html にあります。")
        print("   このまま上書きすると、その変更が消えます。先に master.html へ入れてください。")
        for repo, extra in drift:
            print("   ", repo, ":", len(extra), "行")
            for l in extra[:8]:
                print("       ", l.strip()[:90])
        if not FORCE:
            print("   分かった上で上書きする時は： python3 build.py bump force")
            sys.exit(1)
        print("   force が付いているので、そのまま作ります。")
else:
    print("※ git から前回の master.html を読めないので、直接の変更の検査はしていません。")

for repo, cfg in apps.items():
    cfg = dict(cfg)
    cfg["REPO"] = repo
    cfg["OTHER_REVS"] = OTHER_REVS_JS
    cfg["DIA_THEMES"] = DIA_THEMES_JS

    # --- 版番号を決める -------------------------------------
    # 既存の sw.js から 'a-shukkin-v112' の v112 を取り出す
    swpath = os.path.join(WORK, repo, "sw.js")
    num = 0
    if os.path.exists(swpath):
        m = re.search(r"shukkin-v(\d+)", io.open(swpath, encoding="utf-8").read())
        if m:
            num = int(m.group(1))
    if BUMP:
        num += 1
    if num == 0:
        num = 1
    cfg["SWVER"] = "v" + str(num)
    cfg["APP_LABEL"] = APP_LABEL

    # --- 雛形に値を差し込む ---------------------------------
    outdir = os.path.join(HERE, "out-" + repo)
    if not os.path.isdir(outdir):
        os.makedirs(outdir)

    for tpl, out in TEMPLATES:
        text = src[tpl]
        for key, val in cfg.items():
            text = text.replace("{{" + key + "}}", val)

        left = set(re.findall(r"\{\{[A-Z_]+\}\}", text))
        if left:
            print(repo, tpl, "!! 未置換:", left)
            sys.exit(1)

        # 全角の括弧がコードに混ざっていないか調べる。
        # 日本語で書いていると（）を打ってしまい、画面が真っ白になる。
        # 文字列とコメントを除いてから探す。
        if out.endswith((".html", ".js")):
            code = "\n".join(re.findall(r"<script>(.*?)</script>", text, re.S)) \
                   if out.endswith(".html") else text
            # 文字列・コメントを1文字ずつたどって取り除く。
            # 正規表現だと、テンプレート文字列の入れ子で取りこぼす。
            buf, i, n = [], 0, len(code)
            while i < n:
                c = code[i]
                if c in "'\"":                      # ふつうの文字列
                    q = c; i += 1
                    while i < n and code[i] != q:
                        i += 2 if code[i] == "\\" else 1
                    i += 1; continue
                if c == "`":                        # テンプレート文字列（入れ子あり）
                    i += 1; depth = 0
                    while i < n:
                        if code[i] == "\\": i += 2; continue
                        if code[i] == "$" and i+1 < n and code[i+1] == "{": depth += 1; i += 2; continue
                        if code[i] == "}" and depth > 0: depth -= 1; i += 1; continue
                        if code[i] == "`" and depth == 0: break
                        i += 1
                    i += 1; continue
                if c == "/" and i+1 < n and code[i+1] == "*":
                    j = code.find("*/", i+2); i = (j+2) if j >= 0 else n; continue
                if c == "/" and i+1 < n and code[i+1] == "/":
                    j = code.find("\n", i); i = j if j >= 0 else n; continue
                buf.append(c); i += 1
            ng = [c for c in "（）［］｛｝“”‘’" if c in "".join(buf)]
            if ng:
                print(repo, tpl, "!! コードに全角記号:", ng)
                sys.exit(1)

        io.open(os.path.join(outdir, out), "w", encoding="utf-8").write(text)

    print(repo, "生成OK  版=" + cfg["SWVER"], "→ out-" + repo + "/")

print("")
print("できたフォルダの中身を、そのまま各リポジトリの直下に上書きしてください。")
if not BUMP:
    print("※ 版番号は据え置きです。更新を配るときは python3 build.py bump を使ってください。")
