"""発表（スライドショー）。ビューアとエディタで同じ内容を使う。

- スライドは、文書の水平線（---）で区切る。区切りの扱いと、HTML の組み立ては、画面側（deck_ui.js）が受け持つ。
  組み立てた HTML は、1つで完結する（deck.js・deck.css・テーマ・文書の中身が全部入る）ので、そのまま、
  アプリの別ウィンドウ（全画面）でも、保存してブラウザーでも使える。
- ここでは、(1) テーマ（見た目の CSS）、(2) モニターの一覧、(3) 発表用のウィンドウ（聴衆の画面と、手元の発表者ビュー）を扱う。
- ウィンドウは、聴衆の画面（選んだモニターで全画面）と、発表者ビュー（手元の画面）の 2 つ。2 つの間は、Python を経由して、
  スライドの位置・暗転・タイマーを合わせる。
- テーマは、組み込みのほか、利用者が CSS で作れる。置き場所は、文書のあるフォルダー（と、その上のフォルダー）の
  `.markdown-editor\\themes\\*.css` と、アプリの設定フォルダーの `themes\\*.css`（近いものが先）。
  CSS の中の相対パスの画像（url(...)）は、1つで完結させるため、データとして埋め込む。
"""
import base64
import json
import mimetypes
import os
import re
import shutil
import tempfile
import threading
import time

import webview

SETTINGS_DIR = ".markdown-editor"        # 文書フォルダー用の設定の置き場所（エディタの定型文・テンプレートと同じ）
MAX_ASSET = 3 * 1024 * 1024              # テーマの CSS から埋め込む画像 1 つの上限
MAX_CSS = 512 * 1024

BUILTIN = {
    "light": ("標準（明るい）", """
.slide { --slide-bg: #ffffff; --slide-fg: #1f2328; --slide-accent: #0969da; border-top: 12px solid var(--slide-accent); }
.slide .md-body h1, .slide .md-body h2 { color: var(--slide-accent); }
"""),
    "dark": ("ダーク", """
.slide { --slide-bg: #0d1117; --slide-fg: #e6edf3; --slide-accent: #58a6ff; --code: #161b22; --border: #30363d; --muted: #9da7b3; border-top: 12px solid var(--slide-accent); }
.slide .md-body h1, .slide .md-body h2 { color: var(--slide-accent); }
.slide .md-body a { color: #79c0ff; }
.slide .md-body th { background: #161b22; }
"""),
    "mono": ("白黒（印刷向き）", """
.slide { --slide-bg: #ffffff; --slide-fg: #000000; --slide-accent: #000000; --code: #f2f2f2; border-top: 6px solid #000; }
.slide .md-body h1, .slide .md-body h2 { color: #000; }
"""),
    "blue": ("ブルー（見出しの帯）", """
.slide { --slide-bg: #ffffff; --slide-fg: #1f2328; --slide-accent: #1f4e9c; padding-top: 0; }
.slide .md-body > h1:first-child, .slide .md-body > h2:first-child { background: var(--slide-accent); color: #fff; margin: 0 -80px .7em; padding: .55em 80px; }
.slide.sd-lead, .slide.sd-title { --slide-bg: #1f4e9c; --slide-fg: #fff; --slide-accent: #fff; }
.slide.sd-lead .md-body > h1:first-child, .slide.sd-title .md-body > h1:first-child { background: transparent; color: #fff; margin: 0 0 .5em; padding: 0; }
"""),
}
SAMPLE_THEME = """/* 発表のテーマ（自分用）。このファイルを編集すると、「発表」のテーマの一覧に、ファイル名で出ます。
   .slide がスライド 1 枚です。色は変数で決めます（--slide-bg 背景、--slide-fg 文字、--slide-accent 見出しなどの強調色）。
   スライドごとの種類は、文書に <!-- _class: lead --> と書くと、.slide.sd-lead として指定できます（lead・title・center は標準で用意）。
   画像は、このファイルからの相対パスで書けます（発表のときに、データとして埋め込まれます）。 */
.slide {
  --slide-bg: #fffdf5;
  --slide-fg: #2b2b2b;
  --slide-accent: #b4541a;
  /* background-image: url("背景.png"); background-size: cover; */
  border-left: 18px solid var(--slide-accent);
}
.slide .md-body h1, .slide .md-body h2 { color: var(--slide-accent); }
/* 表紙: 背景の色は、色そのものを書く（--slide-bg: var(--slide-accent) と書くと、同じ規則の中で --slide-accent を書き換えているため、背景が白くなる） */
.slide.sd-lead { --slide-bg: #b4541a; --slide-fg: #fff; --slide-accent: #fff; }
/* 全スライドのフッター（左下）: */
.slide::before { content: "資料の名前"; position: absolute; left: 80px; bottom: 16px; font-size: 18px; opacity: .55; }
"""


# 試験用ビルドの見本テーマにあった、表紙の背景の指定の誤り（--slide-bg: var(--slide-accent) と書き、同じ規則の中で --slide-accent も
# 書き換えていたため、背景が白、文字も白で、表紙が空白に見えた）。そのとき作られたファイルは、読み込むときに直す（ファイルは書き換えない）
_OLD_SAMPLE_LEAD = ".slide.sd-lead { --slide-bg: var(--slide-accent); --slide-fg: #fff; --slide-accent: #fff; }"
_NEW_SAMPLE_LEAD = ".slide.sd-lead { --slide-bg: #b4541a; --slide-fg: #fff; --slide-accent: #fff; }"


def screens():
    """接続されているモニターの一覧。[{index, width, height, x, y, primary}]。"""
    out = []
    try:
        for i, s in enumerate(webview.screens):
            out.append({"index": i, "width": int(s.width), "height": int(s.height), "x": int(s.x), "y": int(s.y)})
    except Exception:
        return []
    primary = next((s["index"] for s in out if s["x"] == 0 and s["y"] == 0), 0 if out else -1)
    for s in out:
        s["primary"] = s["index"] == primary
    return out


def default_screens(infos=None):
    """発表を出すモニター（聴衆）と、発表者ビューを出すモニター（手元）の、既定の選び方。

    2 枚以上あれば、主モニター以外の最初のものを聴衆に、主モニターを手元にする（ノートパソコン + プロジェクター）。
    1 枚なら、どちらもそれ。モニターが分からなければ、どちらも -1。
    """
    infos = screens() if infos is None else infos
    if not infos:
        return {"audience": -1, "presenter": -1}
    primary = next((s["index"] for s in infos if s["primary"]), infos[0]["index"])
    others = [s["index"] for s in infos if s["index"] != primary]
    return {"audience": others[0] if others else primary, "presenter": primary}


def theme_dirs(doc_path, user_dir=None):
    """テーマの置き場所を、近い順に返す: 文書のあるフォルダーとその上の `.markdown-editor\\themes`、アプリの設定フォルダーの `themes`。"""
    out = []
    if doc_path:
        d = os.path.dirname(os.path.abspath(doc_path)) if not os.path.isdir(doc_path) else os.path.abspath(doc_path)
        for _ in range(16):
            cand = os.path.join(d, SETTINGS_DIR, "themes")
            if os.path.isdir(cand):
                out.append(("文書フォルダー", cand))
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
    if user_dir:
        cand = os.path.join(user_dir, "themes")
        if os.path.isdir(cand):
            out.append(("ユーザー", cand))
    return out


def list_themes(doc_path=None, user_dir=None):
    """選べるテーマ: 組み込み + 利用者の CSS。[{id, name, source}]。同じ名前は、近いほうが勝つ。"""
    items = [{"id": k, "name": v[0], "source": "組み込み"} for k, v in BUILTIN.items()]
    seen = set()
    for label, folder in theme_dirs(doc_path, user_dir):
        try:
            names = sorted(n for n in os.listdir(folder) if n.lower().endswith(".css"))
        except OSError:
            continue
        for n in names:
            stem = n[:-4]
            if stem in seen:
                continue
            seen.add(stem)
            items.append({"id": "user:" + os.path.join(folder, n), "name": stem, "source": label})
    return items


_URL = re.compile(r"""url\(\s*(['"]?)([^'")]+)\1\s*\)""", re.I)


def inline_urls(css, base_dir):
    """CSS の url(...) のうち、相対パスのファイルを、データ（data:）にして埋め込む。見つからない・大きすぎるものは、そのまま。"""
    def sub(m):
        ref = m.group(2).strip()
        if re.match(r"^(data:|https?:|#|//)", ref, re.I):
            return m.group(0)
        path = os.path.normpath(os.path.join(base_dir, ref.replace("/", os.sep)))
        try:
            if os.path.getsize(path) > MAX_ASSET:
                return m.group(0)
            with open(path, "rb") as f:
                raw = f.read()
        except OSError:
            return m.group(0)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        return 'url("data:%s;base64,%s")' % (mime, base64.b64encode(raw).decode("ascii"))
    return _URL.sub(sub, css)


def theme_css(theme_id, doc_path=None, user_dir=None):
    """テーマの CSS。組み込みの id、または list_themes が返した利用者のテーマ。知らなければ、標準。"""
    if theme_id in BUILTIN:
        return BUILTIN[theme_id][1]
    if isinstance(theme_id, str) and theme_id.startswith("user:"):
        path = theme_id[5:]
        allowed = {os.path.normcase(os.path.abspath(t["id"][5:])) for t in list_themes(doc_path, user_dir) if t["id"].startswith("user:")}
        if os.path.normcase(os.path.abspath(path)) in allowed:       # 一覧にあるものだけ（任意のファイルを読ませない）
            try:
                if os.path.getsize(path) <= MAX_CSS:
                    with open(path, encoding="utf-8-sig") as f:
                        return inline_urls(f.read().replace(_OLD_SAMPLE_LEAD, _NEW_SAMPLE_LEAD), os.path.dirname(path))
            except (OSError, UnicodeDecodeError):
                pass
    return BUILTIN["light"][1]


def make_sample_theme(doc_path=None, user_dir=None):
    """自分用のテーマの見本を作る。文書のあるフォルダー（無ければ設定フォルダー）の themes に書く。{error, path}。"""
    if doc_path:
        base = os.path.dirname(os.path.abspath(doc_path)) if not os.path.isdir(doc_path) else os.path.abspath(doc_path)
        folder = os.path.join(base, SETTINGS_DIR, "themes")
    elif user_dir:
        folder = os.path.join(user_dir, "themes")
    else:
        return {"error": "置き場所が決まりません（先に、文書かフォルダーを開いてください）", "path": None}
    try:
        os.makedirs(folder, exist_ok=True)
        n, path = 0, os.path.join(folder, "マイテーマ.css")
        while os.path.exists(path):
            n += 1
            path = os.path.join(folder, "マイテーマ%d.css" % (n + 1))
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(SAMPLE_THEME)
    except OSError as e:
        return {"error": "作れませんでした: " + str(e), "path": None}
    return {"error": None, "path": path}


_MARK_TOOLS = ("pen", "marker", "line", "arrow")
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_MARK_ID = re.compile(r"^[ap][0-9]{1,6}$")
_NOTE_ID = re.compile(r"^[ap]n[0-9]{1,6}$")
NOTE_MAX_CHARS = 2000


def _num(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi


def clean_mark(m):
    """書き込み（線）の操作を検査して、安全な形にして返す。正しくなければ None。
    o: b（線を始める: s スライド・id・t 種類・c 色・w 太さ・p 点）、a（点を足す）、u（1 本戻す）、c（スライドを消す）、C（すべて消す）。
    点は、スライド上の 0〜1 の位置（少しはみ出してもよい）。"""
    if not isinstance(m, dict):
        return None
    o = m.get("o")
    if o == "C":
        return {"o": "C"}
    if o in ("u", "c"):
        return {"o": o, "s": int(m["s"])} if _num(m.get("s"), 0, 9999) else None
    if o not in ("b", "a") or not isinstance(m.get("id"), str) or not _MARK_ID.match(m["id"]):
        return None
    pts = m.get("p")
    if not isinstance(pts, list) or not 1 <= len(pts) <= 80:
        return None
    clean = []
    for q in pts:
        if not (isinstance(q, list) and len(q) == 2 and _num(q[0], -0.5, 1.5) and _num(q[1], -0.5, 1.5)):
            return None
        clean.append([float(q[0]), float(q[1])])
    if o == "a":
        return {"o": "a", "id": m["id"], "p": clean}
    if not (_num(m.get("s"), 0, 9999) and m.get("t") in _MARK_TOOLS and isinstance(m.get("c"), str) and _COLOR.match(m["c"]) and _num(m.get("w"), 0.5, 200)):
        return None
    return {"o": "b", "s": int(m["s"]), "id": m["id"], "t": m["t"], "c": m["c"], "w": float(m["w"]), "p": clean}


def clean_note(m):
    """メモ書き（吹き出し）の操作を検査して、安全な形にして返す。正しくなければ None。
    o: n（作る: s スライド・id・x y w h 位置と大きさ・c ペンの色の番号・d 吹き出し口の早見の辺・q 吹き出し口の先端・f 文字の大きさ・t 本文）、m（変える: id と、変えた項目だけ）、d（消す: id）。
    位置と大きさは、スライド上の 0〜1 の比率。本文は NOTE_MAX_CHARS 字まで（超えた分は切る）。"""
    if not isinstance(m, dict):
        return None
    o = m.get("o")
    if o not in ("n", "m", "d") or not isinstance(m.get("id"), str) or not _NOTE_ID.match(m["id"]):
        return None
    if o == "d":
        return {"o": "d", "id": m["id"]}
    out = {"o": o, "id": m["id"]}
    ranges = {"x": (-0.5, 1.5), "y": (-0.5, 1.5), "w": (0.02, 1.5), "h": (0.02, 1.5)}
    for key, (lo, hi) in ranges.items():
        if key in m:
            if not _num(m[key], lo, hi):
                return None
            out[key] = float(m[key])
    if "d" in m:                                                       # 吹き出し口を出す辺（t 上・b 下・l 左・r 右）
        if m["d"] not in ("t", "b", "l", "r"):
            return None
        out["d"] = m["d"]
    if "q" in m:                                                       # 吹き出し口の先端（吹き出しの左上からの差。スライドの幅・高さに対する比率）
        q = m["q"]
        if not (isinstance(q, list) and len(q) == 2 and all(_num(v, -3.0, 4.0) for v in q)):
            return None
        out["q"] = [float(q[0]), float(q[1])]
    if "f" in m:                                                       # 文字の大きさ（スライドの座標での px）
        if not _num(m["f"], 8, 200):
            return None
        out["f"] = float(m["f"])
    if "c" in m:
        if not (isinstance(m["c"], int) and not isinstance(m["c"], bool) and 0 <= m["c"] <= 9):
            return None
        out["c"] = m["c"]
    if "t" in m:
        if not isinstance(m["t"], str):
            return None
        out["t"] = m["t"][:NOTE_MAX_CHARS]
    if o == "n":
        if not (_num(m.get("s"), 0, 9999) and all(k in out for k in ("x", "y", "w", "h", "c"))):
            return None
        out["s"] = int(m["s"])
        out.setdefault("t", "")
        out.setdefault("d", "b")
        out.setdefault("f", 26.0)
    return out


SNAP_MAX_STROKES, SNAP_MAX_POINTS, SNAP_MAX_NOTES = 3000, 20000, 500          # 自動保存の上限（壊れたファイル・巨大なファイルで固まらないように）
RESTORE_MAX_AGE_CRASH = 7 * 86400                                              # 異常終了のあと、復元を持ちかける期間（秒）
RESTORE_MAX_AGE_CLEAN = 30 * 60                                                # 正常に終えたあと（うっかり Esc で閉じた場合）に、持ちかける期間


def clean_snapshot(obj):
    """自動保存の内容（線と吹き出しの全体）を検査して、安全な形にして返す。正しくなければ None。
    {"strokes": [{s スライド・id・t・c・w・p}], "notes": [clean_note の 'n' の形]}。1 件ずつ検査し、おかしなものだけを捨てる
    （色などは、そのまま画面の属性に入るので、形式を確かめる）。"""
    if not isinstance(obj, dict):
        return None
    strokes, notes = [], []
    for st in (obj.get("strokes") if isinstance(obj.get("strokes"), list) else [])[:SNAP_MAX_STROKES]:
        if not (isinstance(st, dict) and _num(st.get("s"), 0, 9999) and isinstance(st.get("id"), str) and _MARK_ID.match(st["id"])
                and st.get("t") in _MARK_TOOLS and isinstance(st.get("c"), str) and _COLOR.match(st["c"]) and _num(st.get("w"), 0.5, 200)):
            continue
        pts = st.get("p")
        if not (isinstance(pts, list) and 1 <= len(pts) <= SNAP_MAX_POINTS
                and all(isinstance(q, list) and len(q) == 2 and _num(q[0], -0.5, 1.5) and _num(q[1], -0.5, 1.5) for q in pts)):
            continue
        strokes.append({"s": int(st["s"]), "id": st["id"], "t": st["t"], "c": st["c"], "w": float(st["w"]), "p": [[float(q[0]), float(q[1])] for q in pts]})
    for nt in (obj.get("notes") if isinstance(obj.get("notes"), list) else [])[:SNAP_MAX_NOTES]:
        c = clean_note(dict(nt, o="n")) if isinstance(nt, dict) else None
        if c is not None and "q" in c and "f" in c:
            notes.append(c)
    return {"v": 1, "strokes": strokes, "notes": notes}


class _Bridge:
    """発表用のウィンドウの JavaScript から呼ぶもの。ウィンドウごとに 1 つ（役割: audience / presenter）。

    属性は、先頭に _ を付ける（pywebview は、公開された属性の中のメソッドまで、JavaScript へ出してしまうため）。
    """

    def __init__(self, host, role):
        self._host = host
        self._role = role

    def sync(self, state_json):
        self._host._relay(self._role, state_json)

    def capture_pdf(self, info):
        return self._host.capture_pdf(info)

    def autosave(self, state_json):
        return self._host.autosave(state_json)

    def has_presenter(self):
        """発表者ビューが開いているか（聴衆の画面が、1 画面か 2 画面かを知るため。1 画面なら、拡大の地図を、聴衆の画面に出す）。"""
        return "presenter" in self._host._windows

    def toggle_fullscreen(self):
        w = self._host._windows.get(self._role)
        if w is not None:
            w.toggle_fullscreen()

    def close_all(self):
        self._host.close()

    def open_presenter(self):
        self._host.open_presenter()

    def capture_screen(self, info):
        """聴衆の画面を、書き込みごと PNG に保存する（どちらの画面のキー S からも呼ぶ）。{path} か {error} を返す。"""
        return self._host.capture_screen(info)


LOAD_TIMEOUT = 25                 # 発表の画面が動き出すまでに待つ秒数。これを超えたら、閉じて知らせる


class DeckHost:
    def __init__(self, resource_path, user_dir_func=None, save_prefs=None):
        self._save_prefs = save_prefs                     # 発表中に変えた設定（レーザーの大きさ）を覚える関数（patch を受け取る）
        self._resource_path = resource_path
        self._user_dir = user_dir_func or (lambda: None)
        self._windows = {}
        self._html = None
        self._opts = {}
        self._t0 = 0
        self._tmpdir = None                               # 発表の画面を、ファイルとして置く一時フォルダー
        self._error = None                                # 画面が読み込めなかったときの知らせ（1 度だけ渡す）
        self._lock = threading.RLock()
        self._autosave_lock = threading.Lock()             # 自動保存の書き込みが、重ならないように
        self._restore = None                               # 発表を始めるときに復元する、前回の書き込み（検査済み）
        self._shot_lock = threading.Lock()                 # 聴衆の画面の保存（S キー）が、重ならないように

    # ---- 部品
    def assets(self):
        out = {}
        for key, name in (("js", "deck.js"), ("css", "deck.css")):
            with open(self._resource_path(name), encoding="utf-8") as f:
                out[key] = f.read()
        return out

    def prepare(self, doc_path=None):
        """発表の画面を組み立てるのに要るもの: 部品・テーマの一覧・モニターの一覧・既定のモニター。"""
        infos = screens()
        return {"assets": self.assets(), "themes": list_themes(doc_path, self._user_dir()), "screens": infos,
                "defaults": default_screens(infos), "error": None}

    def theme_css(self, theme_id, doc_path=None):
        return theme_css(theme_id, doc_path, self._user_dir())

    def make_sample_theme(self, doc_path=None):
        return make_sample_theme(doc_path, self._user_dir())

    # ---- ウィンドウ
    def _screen(self, index):
        try:
            infos = list(webview.screens)
        except Exception:
            return None
        return infos[index] if isinstance(index, int) and 0 <= index < len(infos) else None

    # ---- 画面の置き場。HTML を文字列のまま渡すと、WebView2 の上限（約 2MB）を超えたとき、ページが読み込まれず、
    # 真っ黒なまま（Esc も効かない）になる。貼り付けた画像（base64）が大きいと、すぐ超える。そのため、一時フォルダーに
    # ファイルとして書き、そのファイルを読み込ませる。
    def _write_page(self, name, html):
        if self._tmpdir is None:
            self._tmpdir = tempfile.mkdtemp(prefix="handy_deck_")
        path = os.path.join(self._tmpdir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(html)
        return path

    def _cleanup(self):
        self._finish_autosave()                           # 正常に終わった印を付ける（異常終了のときは、ここへ来ない）
        with self._lock:
            d, self._tmpdir = self._tmpdir, None
        if d:
            shutil.rmtree(d, ignore_errors=True)

    def take_error(self):
        """画面が読み込めなかったという知らせ。あれば、1 度だけ返す。"""
        with self._lock:
            e, self._error = self._error, None
        return e

    def _watch_loaded(self, w, role):
        """読み込みが終わらない（ページが動き出さない）画面は、閉じられなくなる。時間内に動かなければ、全部閉じて知らせる。"""
        def run():
            deadline = time.time() + LOAD_TIMEOUT
            while time.time() < deadline:
                if self._windows.get(role) is not w:
                    return                                   # すでに閉じた
                try:
                    if w.evaluate_js("!!(window.Deck && window.Deck.state)"):
                        return
                except Exception:
                    pass
                time.sleep(0.5)
            if self._windows.get(role) is w:
                with self._lock:
                    self._error = "発表の画面が、時間内に読み込めませんでした。発表を閉じました。画像が大きすぎる場合は、小さくしてから、もう一度お試しください"
                self.close()
        threading.Thread(target=run, name="deck-watch-" + role, daemon=True).start()

    def _make(self, role, title, screen, fullscreen):
        html = self._html.replace('"__DECK_ROLE__"', json.dumps(role)).replace('"__DECK_T0__"', str(self._t0))       # 経過時間の起点は、2 つのウィンドウで同じ
        kw = dict(url=self._write_page(role + ".html", html), js_api=_Bridge(self, role), background_color="#000000", text_select=False, zoomable=False)
        if screen is not None:
            kw["screen"] = screen
        if fullscreen:
            kw["fullscreen"] = True
        else:
            kw.update(width=1180, height=760, min_size=(720, 480))
        w = webview.create_window(title, **kw)
        try:
            w.events.closed += lambda: self._on_closed(role, w)
        except Exception:
            pass
        self._windows[role] = w
        self._watch_loaded(w, role)
        return w

    def open(self, html, opts):
        """発表を始める。opts: {screen（聴衆のモニターの番号）, presenter（発表者ビューも開く）, presenter_screen, title}。"""
        if not (isinstance(html, str) and '"__DECK_ROLE__"' in html and isinstance(opts, dict)):
            return {"error": "発表の内容が正しくありません"}
        with self._lock:
            if self.running(True):       # 発表中は、もう 1 つ開かない（聴衆の画面が複数になり、閉じられなくなる）。いまの窓を前に出す
                return {"error": "発表は、すでに始まっています。終えてから（Esc で閉じてから）、もう一度押してください"}
            self._html = html
            self._opts = dict(opts)
            self._sweep_autosave()
            snap = self._load_autosave(self._opts) if opts.get("restore") is True else None
            if snap is None:                                       # 復元しないとき（断った・無かった）は、前回の自動保存を捨てて、新しく始める
                p = self.autosave_path()
                if p and os.path.exists(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            self._t0 = int(time.time() * 1000)
            title = str(opts.get("title") or "発表")[:120]
            d = default_screens()
            aud = opts.get("screen")
            aud = aud if isinstance(aud, int) else d["audience"]
            pres_screen = opts.get("presenter_screen")
            pres_screen = pres_screen if isinstance(pres_screen, int) else d["presenter"]
            self._make("audience", title, self._screen(aud), opts.get("fullscreen", True) is not False)       # 試験では、全画面にしない
            if opts.get("presenter"):
                self._make("presenter", title + "（発表者ビュー）", self._screen(pres_screen), False)
        if snap is not None:
            self._restore_when_ready(snap)
        return {"error": None, "windows": sorted(self._windows)}

    # ---- 聴衆の画面の保存（S キー）。書き込み・拡大を含めて、聴衆に見えているままを PNG にする
    def shot_dir(self):
        """保存先のフォルダー。文書の隣の「<文書名>-スライドの画面」。文書が無ければ、ピクチャの「発表の画面」。"""
        base = self._opts.get("shot_dir")
        if isinstance(base, str) and base and os.path.isdir(base):
            name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", str(self._opts.get("shot_base") or "無題")).strip(" .") or "無題"
            return os.path.join(base, name + "-スライドの画面")
        return os.path.join(os.path.expanduser("~"), "Pictures", "発表の画面")

    @staticmethod
    def shot_name(folder, n, now=None):
        """「スライド03_20261213-101530.png」。同じ秒に 2 枚撮ったときは、_2、_3 を付ける（上書きしない）。"""
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
        head = "スライド%02d_%s" % (n, stamp)
        path = os.path.join(folder, head + ".png")
        k = 2
        while os.path.exists(path):
            path = os.path.join(folder, "%s_%d.png" % (head, k))
            k += 1
        return path

    @staticmethod
    def pdf_name(folder, now=None):
        """「書き込みつき_20261213-101530.pdf」。同じ秒に 2 回保存したときは、_2、_3 を付ける（上書きしない）。"""
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now))
        path = os.path.join(folder, "書き込みつき_%s.pdf" % stamp)
        k = 2
        while os.path.exists(path):
            path = os.path.join(folder, "書き込みつき_%s_%d.pdf" % (stamp, k))
            k += 1
        return path

    # ---- 自動保存と復元。発表中の書き込み・吹き出しを、変えるたびに（まとめて）一時ファイルへ書き、フリーズや異常終了のあと、次に始めるときに復元できるようにする
    def autosave_path(self, opts=None):
        """自動保存のファイル。文書ごと（文書のフォルダーと名前）に 1 つ。文書が無いときは、1 つだけ。"""
        opts = self._opts if opts is None else opts
        d = self._user_dir()
        if not d:
            return None
        import hashlib
        key = hashlib.sha1(("%s\\%s" % (opts.get("shot_dir") or "", opts.get("shot_base") or "")).encode("utf-8", "replace")).hexdigest()[:16]
        return os.path.join(d, "deck_autosave", key + ".json")

    def autosave(self, state_json):
        """発表の画面から届いた、線と吹き出しの全体を書く。空になったら、ファイルを消す。"""
        path = self.autosave_path()
        if path is None or not self._windows or not isinstance(state_json, str) or len(state_json) > 12_000_000:
            return {"ok": False}
        try:
            snap = clean_snapshot(json.loads(state_json))
        except ValueError:
            return {"ok": False}
        if snap is None:
            return {"ok": False}
        with self._autosave_lock:
            try:
                if not snap["strokes"] and not snap["notes"]:
                    if os.path.exists(path):
                        os.remove(path)
                    return {"ok": True}
                snap.update(saved=time.time(), clean=False, slides=int(self._opts.get("slides") or 0))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(snap, f, ensure_ascii=False)
                os.replace(tmp, path)
            except OSError:
                return {"ok": False}
        return {"ok": True}

    def _sweep_autosave(self):
        """30 日より古い自動保存（もう開かれない文書のもの）を、片づける。"""
        d = self._user_dir()
        folder = os.path.join(d, "deck_autosave") if d else None
        if not folder or not os.path.isdir(folder):
            return
        now = time.time()
        for name in os.listdir(folder):
            p = os.path.join(folder, name)
            try:
                if name.endswith((".json", ".tmp")) and now - os.path.getmtime(p) > 30 * 86400:
                    os.remove(p)
            except OSError:
                pass

    def _finish_autosave(self):
        """発表を終えたとき、自動保存に「正常に終わった」印を付ける（うっかり閉じたときに、すぐ戻せるように、少しの間は残す）。"""
        path = self.autosave_path()
        if path is None or not os.path.exists(path):
            return
        with self._autosave_lock:
            try:
                with open(path, encoding="utf-8") as f:
                    snap = json.load(f)
                snap["clean"], snap["saved"] = True, time.time()
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(snap, f, ensure_ascii=False)
                os.replace(path + ".tmp", path)
            except (OSError, ValueError):
                pass

    def _load_autosave(self, opts):
        """自動保存を読む。古すぎる・壊れている・空のものは、消して None。"""
        path = self.autosave_path(opts)
        if path is None or not os.path.exists(path):
            return None
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            snap = clean_snapshot(raw)
            age = time.time() - float(raw.get("saved") or 0)
            clean = bool(raw.get("clean"))
            if snap is None or not (snap["strokes"] or snap["notes"]) or age > (RESTORE_MAX_AGE_CLEAN if clean else RESTORE_MAX_AGE_CRASH):
                os.remove(path)
                return None
            snap.update(saved=float(raw.get("saved") or 0), clean=clean, slides=int(raw.get("slides") or 0))
            return snap
        except (OSError, ValueError, TypeError):
            try:
                os.remove(path)
            except OSError:
                pass
            return None

    def autosave_check(self, opts):
        """前回の書き込みが残っているか。{found, saved（日時の文字）, strokes, notes, clean（正常に終えたか）, slides_changed}。"""
        if not isinstance(opts, dict):
            return {"found": False}
        snap = self._load_autosave(opts)
        if snap is None:
            return {"found": False}
        n = opts.get("n")
        return {"found": True, "saved": time.strftime("%m/%d %H:%M", time.localtime(snap["saved"])), "strokes": len(snap["strokes"]),
                "notes": len(snap["notes"]), "clean": snap["clean"],
                "slides_changed": isinstance(n, int) and not isinstance(n, bool) and snap["slides"] > 0 and snap["slides"] != n}

    def _restore_when_ready(self, snap):
        """画面が動き出したら、前回の書き込みを、開いている窓のすべてへ入れる。"""
        def run():
            text = json.dumps({"strokes": snap["strokes"], "notes": snap["notes"]})
            done = set()
            deadline = time.time() + 40
            while time.time() < deadline:
                with self._lock:
                    ws = dict(self._windows)
                if not ws:
                    return
                for role, w in ws.items():
                    if role in done:
                        continue
                    try:
                        if w.evaluate_js("!!(window.Deck && window.Deck.restoreState)"):
                            w.evaluate_js("Deck.restoreState(%s)" % text)
                            done.add(role)
                    except Exception:
                        pass
                if done >= set(ws):
                    return
                time.sleep(0.3)
        threading.Thread(target=run, daemon=True).start()

    def capture_pdf(self, info):
        """いまの書き込み・吹き出しを載せた、全スライドの PDF を、画像と同じフォルダーへ保存する。聴衆の画面の印刷用ページを組んで、WebView2 の PDF 出力で書く。"""
        w = self._windows.get("audience")
        if w is None:
            return {"error": "聴衆の画面が開いていません"}
        if not self._shot_lock.acquire(blocking=False):
            return {"error": "保存中です"}
        try:
            import printing
            folder = self.shot_dir()
            os.makedirs(folder, exist_ok=True)
            path = self.pdf_name(folder)
            try:
                meta = json.loads(w.evaluate_js("JSON.stringify(Deck.preparePrint(false, true))"))
                time.sleep(0.4)                                               # 組んだページの描画を待つ
                printing.save_pdf_sized(w, path, meta["w"], meta["h"], 0)
            finally:
                try:
                    w.evaluate_js("window.Deck && window.Deck.endPrint()")
                except Exception:
                    pass
            with open(path, "rb") as f:
                pages = printing.count_pdf_pages(f.read())
            return {"path": path, "pages": pages}
        except printing.PrintError as e:
            return {"error": str(e)}
        except OSError as e:
            return {"error": "保存できませんでした: %s" % e}
        except Exception as e:           # noqa: BLE001
            return {"error": "PDF を保存できませんでした: %s" % e}
        finally:
            self._shot_lock.release()

    def capture_screen(self, info):
        w = self._windows.get("audience")
        if w is None:
            return {"error": "聴衆の画面が開いていません"}
        n = info.get("n") if isinstance(info, dict) else None
        n = n if isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 9999 else 0
        if not self._shot_lock.acquire(blocking=False):
            return {"error": "保存中です"}
        try:
            import printing
            folder = self.shot_dir()
            os.makedirs(folder, exist_ok=True)
            try:
                w.evaluate_js("window.Deck && window.Deck.beginShot()")       # レーザー・案内・地図を隠す
                time.sleep(0.25)                                              # 隠したあとの描き直しを待つ
                data = printing.capture_png(w)
            finally:
                try:
                    w.evaluate_js("window.Deck && window.Deck.endShot()")
                except Exception:
                    pass
            path = self.shot_name(folder, n)
            with open(path, "wb") as f:
                f.write(data)
            return {"path": path, "bytes": len(data)}
        except OSError as e:
            return {"error": "保存できませんでした: %s" % e}
        except Exception as e:           # noqa: BLE001  WebView2 の失敗も、利用者に分かる形で返す
            return {"error": "画面を保存できませんでした: %s" % e}
        finally:
            self._shot_lock.release()

    def open_presenter(self):
        with self._lock:
            if self._html is None or "presenter" in self._windows:
                return
            d = default_screens()
            ps = self._opts.get("presenter_screen")
            self._make("presenter", str(self._opts.get("title") or "発表")[:120] + "（発表者ビュー）", self._screen(ps if isinstance(ps, int) else d["presenter"]), False)

    def export_pdf(self, html, mode, path):
        """スライドを PDF にする。mode: "slides"（1 スライド 1 ページ。ページの大きさ = スライドの大きさ）、
        "handout"（A4 縦に、スライドとノート）。画面の外に置いたウィンドウで組み、WebView2 の PDF 出力を使う。"""
        if not (isinstance(html, str) and '"__DECK_ROLE__"' in html and mode in ("slides", "handout") and isinstance(path, str) and path):
            return {"error": "PDF にする内容が正しくありません"}
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        import printing
        w = None
        tmpdir = tempfile.mkdtemp(prefix="handy_deck_pdf_")
        page = os.path.join(tmpdir, "deck.html")
        try:
            with open(page, "w", encoding="utf-8") as f:
                f.write(html.replace('"__DECK_ROLE__"', '"standalone"'))       # 大きな画像でも読み込めるよう、ファイルとして渡す
            w = webview.create_window("PDF", url=page, x=-32000, y=-32000, width=1280, height=720, focus=False, background_color="#ffffff")       # 画面の外に出す（hidden にすると、ページが読み込まれない）
            deadline = time.time() + 30
            ready = False
            while time.time() < deadline and not ready:
                try:
                    ready = bool(w.evaluate_js("!!(window.Deck && window.Deck.preparePrint)"))
                except Exception:
                    ready = False
                if not ready:
                    time.sleep(0.2)
            if not ready:
                return {"error": "PDF にするための準備が、時間内に終わりませんでした"}
            time.sleep(0.4)                                # 縮小・図の配置が終わるのを待つ
            info = json.loads(w.evaluate_js("JSON.stringify(Deck.preparePrint(%s))" % ("true" if mode == "handout" else "false")))
            time.sleep(0.3)
            printing.save_pdf_sized(w, path, info["w"], info["h"], 12 if mode == "handout" else 0)
            with open(path, "rb") as f:
                pages = printing.count_pdf_pages(f.read())
        except printing.PrintError as e:
            return {"error": str(e)}
        except Exception as e:
            return {"error": "PDF にできませんでした: " + str(e)}
        finally:
            if w is not None:
                try:
                    w.destroy()
                except Exception:
                    pass
            shutil.rmtree(tmpdir, ignore_errors=True)
        return {"error": None, "path": path, "pages": pages}

    def _relay(self, sender, state_json):
        """片方のウィンドウの状態（スライドの位置・暗転・タイマー）を、もう片方へ渡す。"""
        try:
            state = json.loads(state_json)
        except (TypeError, ValueError):
            return
        if not isinstance(state, dict):
            return
        safe = {}
        if isinstance(state.get("i"), int):
            safe["i"] = state["i"]
        if state.get("black") in ("", "black", "white"):
            safe["black"] = state["black"]
        if state.get("ratio") in ("16:9", "16:10", "4:3", "auto"):
            safe["ratio"] = state["ratio"]
        for key in ("laser", "zoom"):
            if isinstance(state.get(key), bool):
                safe[key] = state[key]
        zk = state.get("zk")
        if isinstance(zk, (int, float)) and not isinstance(zk, bool):
            safe["zk"] = min(5.0, max(1.0, float(zk)))
        va = state.get("va")                                           # 聴衆の画面の窓の縦横比（発表者ビューの枠の大きさに使う）
        if isinstance(va, (int, float)) and not isinstance(va, bool) and 0.2 < va < 8:
            safe["va"] = float(va)
        zc = state.get("zc")                                           # 拡大の枠の中心（スライド上の 0〜1）
        if isinstance(zc, list) and len(zc) == 2 and all(isinstance(q, (int, float)) and not isinstance(q, bool) and -0.5 <= q <= 1.5 for q in zc):
            safe["zc"] = [min(1.0, max(0.0, float(q))) for q in zc]
        for key in ("u", "v"):                                         # レーザー・拡大の位置（スライド上の 0〜1。スライドの外は null）
            if key in state:
                val = state[key]
                if val is None:
                    safe[key] = None
                elif isinstance(val, (int, float)) and not isinstance(val, bool) and -0.5 <= val <= 1.5:
                    safe[key] = float(val)
        mk = clean_mark(state.get("mk")) if "mk" in state else None
        if mk is not None:
            safe["mk"] = mk
        nt = clean_note(state.get("nt")) if "nt" in state else None
        if nt is not None:
            safe["nt"] = nt
        for key, hi in (("pc", 9), ("pt", 3)):
            val = state.get(key)
            if isinstance(val, int) and not isinstance(val, bool) and 0 <= val <= hi:
                safe[key] = val
        lz = state.get("lz")
        if isinstance(lz, (int, float)) and not isinstance(lz, bool):
            safe["lz"] = min(160.0, max(10.0, float(lz)))
            if self._save_prefs is not None:
                try:
                    self._save_prefs({"deck": {"laser": int(round(safe["lz"]))}})
                except Exception:
                    pass
        if isinstance(state.get("t"), (int, float)):
            safe["t"] = state["t"]
        for role, w in list(self._windows.items()):
            if role != sender:
                try:
                    w.evaluate_js("window.Deck && window.Deck.apply(%s)" % json.dumps(safe))
                except Exception:
                    pass

    def running(self, front=False):
        """発表中か。front=True なら、開いている画面を前に出す。"""
        with self._lock:
            ws = list(self._windows.values())
        for w in (ws if front else []):
            try:
                w.restore()
                w.show()
            except Exception:
                pass
        return bool(ws)

    def _on_closed(self, role, win=None):
        with self._lock:
            if win is not None and self._windows.get(role) is not win:
                return                   # すでに片づけた窓の、遅れて届いた通知。いまの窓を巻き込まない
            self._windows.pop(role, None)
            others = list(self._windows.values())
            self._windows.clear()
        for w in others:                 # 片方を閉じたら、もう片方も閉じる
            try:
                w.destroy()
            except Exception:
                pass
        if not self._windows:
            self._cleanup()

    def close(self):
        with self._lock:
            ws = list(self._windows.values())
            self._windows.clear()
        for w in ws:
            try:
                w.destroy()
            except Exception:
                pass
        self._cleanup()
