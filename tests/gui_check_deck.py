"""発表（スライドショー）を、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_deck.py

組み立てたスライドを別ウィンドウで開き、キー操作・拡大縮小・スライド一覧・暗転・縮小・印刷用の紙面・発表者ビューとの連動・PDF を確かめる。
設定の置き場所は一時フォルダーへ向ける（利用者の設定を書き換えない）。発表のウィンドウは、全画面にしない（試験用）。
"""
import json
import os
import re
import sys
import tempfile
import threading
import time

sys.path.insert(0, '.')
os.environ['APPDATA'] = tempfile.mkdtemp(prefix='md_appdata_')
import webview
import mdeditor
import gui_nodialog  # noqa: F401  OS のダイアログを出さない（キー入力を奪うため）

APP = 'editor'
OPEN = 'openPath'
tmp = tempfile.mkdtemp()
DOC = os.path.join(tmp, 'deck.md')
os.makedirs(os.path.join(tmp, '.markdown-editor', 'themes'))
open(os.path.join(tmp, '.markdown-editor', 'themes', '自分.css'), 'w', encoding='utf-8').write(
    '.slide { --slide-bg: #fff3cd; background-image: url("bg.png"); }\n')
open(os.path.join(tmp, '.markdown-editor', 'themes', 'bg.png'), 'wb').write(
    bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8ffff3f0005fe02fea75be1930000000049454e44ae426082'))
body_long = "\n".join("- 項目 %d：これは長い箇条書きの項目です" % i for i in range(1, 22))
body_over = "\n".join("- 項目 %d：これは、とても長い箇条書きの項目で、さらに文字を増やして、1 行をできるだけ長くします" % i for i in range(1, 70))
open(DOC, 'w', encoding='utf-8').write("""# 発表のテスト

<!-- _class: lead -->

マンション管理組合 理事会

<!-- note: 最初の挨拶をする。
時間は 5 分。 -->

---

## 議題

- 修繕計画について
- 会計報告（`Z` キーで拡大）
- [外部リンク](https://example.com)

<!-- note: 議題を読み上げる -->

---

## 費用の比較[^1]

| 項目 | 金額 |
| --- | ---: |
| 外壁 | 1,200万円 |

数式 $x^2 + y^2 = r^2$

---

## 長いスライド

""" + body_long + """

---

## 二段組み

::::columns
:::col
左の段
- A
:::
:::col
右の段
- B
:::
::::

---

## 収まらない

""" + body_over + """

[^1]: 脚注の本文です。
""")

api = mdeditor.Api(None)
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1400, height=900, x=20, y=20)
api._window = w
results = []
dwin = []


def js(code):
    return w.evaluate_js(code)


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)


def wait(code, timeout=20, win=None):
    t = time.time()
    win = win or w
    while time.time() - t < timeout:
        try:
            if win.evaluate_js(code):
                return True
        except Exception:
            pass
        time.sleep(.2)
    return False


def build(theme='light', ratio='16:9', from_cursor=False, zmap=False):
    js("window.__b = null; api.deck_prepare(null).then(a => deckBuild({theme: %s, ratio: %s, fromCursor: %s, zmap: %s, assets: a.assets, title: 't'})).then(b => { window.__b = b; });" % (
        json.dumps(theme), json.dumps(ratio), 'true' if from_cursor else 'false', 'true' if zmap else 'false'))
    wait("window.__b !== null", 40)
    return js("window.__b.html"), json.loads(js("JSON.stringify({count: window.__b.count, start: window.__b.start, warnings: window.__b.warnings})"))


def open_deck(html, name='deck', size=(1280, 720)):
    d = webview.create_window(name, html=html.replace('"__DECK_ROLE__"', '"standalone"'), width=size[0], height=size[1], x=40, y=40)
    dwin.append(d)
    ok = wait("!!(window.Deck && window.Deck.state)", 25, d)
    return d, ok


def key(d, k, **kw):
    d.evaluate_js("document.dispatchEvent(new KeyboardEvent('keydown', Object.assign({key: %s, bubbles: true}, %s)))" % (json.dumps(k), json.dumps(kw)))
    time.sleep(.25)


def st(d):
    return json.loads(d.evaluate_js("JSON.stringify(Deck.state())"))


def mouse(win, sel, kind, u, v, btn=0, buttons=0, **mods):
    win.evaluate_js("(() => { const el = document.querySelector(%s), r = el.getBoundingClientRect(); el.dispatchEvent(new MouseEvent(%s, Object.assign({clientX: r.left + r.width * %s, clientY: r.top + r.height * %s, button: %s, buttons: %s, bubbles: true, cancelable: true}, %s))); })()" % (
        json.dumps(sel), json.dumps(kind), u, v, btn, buttons, json.dumps(mods)))
    time.sleep(.15)


def drag(win, sel, u0, v0, u1, v1, click=False, **mods):
    # 押す → 動かす → 離す を、1 回の呼び出しで行う（click=True なら、離した直後に click も届ける。実際のブラウザーと同じ順序）
    win.evaluate_js("(() => { const el = document.querySelector(%s), r = el.getBoundingClientRect(); const P = (u, v) => [r.left + r.width * u, r.top + r.height * v]; const mods = %s;"
                    " const fire = (t, p, btn, bs) => el.dispatchEvent(new MouseEvent(t, Object.assign({clientX: p[0], clientY: p[1], button: btn, buttons: bs, bubbles: true, cancelable: true}, mods)));"
                    " const a = P(%s, %s), m = P(%s, %s), b = P(%s, %s);"
                    " fire('mousedown', a, 0, 1); fire('mousemove', m, 0, 1); fire('mousemove', b, 0, 1); fire('mouseup', b, 0, 0);"
                    " if (%s) fire('click', b, 0, 0); })()" % (
                        json.dumps(sel), json.dumps(mods), u0, v0, (u0 + u1) / 2, (v0 + v1) / 2, u1, v1, 'true' if click else 'false'))
    time.sleep(.5)


def svg_count(win, tag):
    return win.evaluate_js("(document.getElementById('ink') ? document.getElementById('ink') : document.querySelector('svg.ink')).querySelectorAll(%s).length" % json.dumps(tag))


def last_attr(win, name):
    return win.evaluate_js("document.querySelector('#ink, svg.ink').lastElementChild.getAttribute(%s)" % json.dumps(name))


def wait_files(d, ext, n, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        if os.path.isdir(d) and len([f for f in os.listdir(d) if f.endswith(ext)]) >= n:
            return True
        time.sleep(.3)
    return False


def read_autosave(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def wait_autosave(path, strokes_min, notes, timeout=15):
    t = time.time()
    while time.time() - t < timeout:
        d = read_autosave(path)
        if d and len(d.get('strokes', [])) >= strokes_min and len(d.get('notes', [])) == notes:
            return d
        time.sleep(.4)
    return None


def pngs(d):
    return sorted(f for f in os.listdir(d) if f.endswith('.png')) if os.path.isdir(d) else []


def wait_pngs(d, n, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        if len(pngs(d)) >= n:
            time.sleep(.3)
            return True
        time.sleep(.2)
    return False


def read_png(path):
    """8 ビットの PNG（RGB / RGBA・インターレースなし）を読む。戻り値: (幅, 高さ, 1 画素のバイト数, 行のリスト)"""
    import struct
    import zlib
    b = open(path, 'rb').read()
    assert b[:8] == b'\x89PNG\r\n\x1a\n', 'PNG ではない'
    pos, idat = 8, b''
    while pos < len(b):
        ln, typ = struct.unpack('>I4s', b[pos:pos + 8])
        data = b[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b'IHDR':
            w, h, depth, ctype, _, _, inter = struct.unpack('>IIBBBBB', data)
        elif typ == b'IDAT':
            idat += data
    assert depth == 8 and inter == 0 and ctype in (2, 6), (depth, ctype, inter)
    bpp = 3 if ctype == 2 else 4
    raw, stride, rows, prev, i = zlib.decompress(idat), w * bpp, [], bytearray(w * bpp), 0
    for _ in range(h):
        f, line = raw[i], bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        if f:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                up = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                if f == 1:
                    line[x] = (line[x] + a) & 255
                elif f == 2:
                    line[x] = (line[x] + up) & 255
                elif f == 3:
                    line[x] = (line[x] + (a + up) // 2) & 255
                else:
                    p = a + up - c
                    pa, pb, pc = abs(p - a), abs(p - up), abs(p - c)
                    line[x] = (line[x] + (a if pa <= pb and pa <= pc else (up if pb <= pc else c))) & 255
        rows.append(line)
        prev = line
    return w, h, bpp, rows


def count_reddish(img):
    """赤っぽい画素の数（赤が強く、緑・青が弱い）。画面の色の出方（表示の色設定）で、ぴったりの色は変わるので、色相で数える。"""
    w, h, bpp, rows = img
    n = 0
    for line in rows:
        for x in range(0, w * bpp, bpp):
            if line[x] > 150 and line[x + 1] < 110 and line[x + 2] < 110:
                n += 1
    return n


def memos(win):
    return json.loads(win.evaluate_js("JSON.stringify([...document.querySelectorAll('.memo')].map(m => ({id: m.dataset.id, l: m.style.left, t: m.style.top, w: m.style.width, h: m.style.height,"
                                      " text: m.querySelector('.mtext').textContent, ed: m.classList.contains('editing'), sel: m.classList.contains('sel')})))"))


def type_memo(win, text):
    win.evaluate_js("(() => { const ta = document.querySelector('.memo .medit'); ta.value = %s; ta.dispatchEvent(new Event('input', {bubbles: true})); })()" % json.dumps(text))
    time.sleep(.8)


def count_fill(img):
    """メモの地の色（#fffdf2）の画素の数。"""
    w, h, bpp, rows = img
    return sum(1 for line in rows for x in range(0, w * bpp, bpp) if abs(line[x] - 255) <= 3 and abs(line[x + 1] - 253) <= 3 and abs(line[x + 2] - 242) <= 3)


def drive():
    try:
        _drive()
    except BaseException:                       # 例外で止まると、窓だけが残って固まって見える。落ちた理由を出して、必ず終わる
        import traceback
        traceback.print_exc()
        print('RESULT', sum(results), '/', len(results), '(例外で中断)', flush=True)
        os._exit(1)


def _drive():
    time.sleep(8)
    js("%s(%s)" % (OPEN, json.dumps(DOC)))
    check("文書が開いて、描かれる", wait("document.querySelector('#preview .deck-columns') !== null && document.querySelector('#preview .katex') !== null"), True)
    time.sleep(.8)

    # --- 組み立て
    html, info = build()
    check("スライドに分かれる（水平線で区切り、脚注は最後の 1 枚）", info['count'], 7)
    check("1つで完結する HTML（役割の印・実行部分・テーマ・数式の CSS が入る）",
          [html.startswith('<!doctype html>'), '"__DECK_ROLE__"' in html, 'window.Deck' in html, '.slide-num' in html, '.katex' in html, '--slide-accent' in html], [True] * 6)
    check("外部への読み込みがない（1つで完結）", re.findall(r'(?:src|href)="https?://', html.replace('href="https://example.com"', '')), [])
    js("window.__m = null; deckMeasure(window.__b.html).then(m => { window.__m = m; }); null")
    wait("window.__m !== null", 20)
    check("収まらないスライドの警告は、実行前の測定で出る", json.loads(js("JSON.stringify(window.__m)")), {"over": [6], "shrunk": [4]})
    check("測定の文言", js("deckMeasureText(window.__m)"), ["収まらないスライド: 6（内容を減らすか、分けてください）", "縮小して収めるスライド: 4"])

    d, ok = open_deck(html)
    check("別ウィンドウで、スライドが動き出す", ok, True)
    time.sleep(1.5)
    s = st(d)
    check("最初のスライド・7 枚・単独", [s['i'], s['n'], s['role']], [0, 7, 'standalone'])
    check("画面に合わせて拡大縮小される（1280×720 の窓で、倍率はほぼ 1 以下）", 0.4 < s['scale'] <= 1.0, True)
    check("スライドの種類（lead）が付く", d.evaluate_js("document.querySelectorAll('.slide')[0].classList.contains('sd-lead')"), True)
    check("スライドの中のインラインコードは、まわりの文字に近い大きさで出る（13px 固定で小さくならない）",
          d.evaluate_js("(() => { const c = document.querySelectorAll('.slide')[1].querySelector('li code'); return Math.round(parseFloat(getComputedStyle(c).fontSize) / parseFloat(getComputedStyle(c.closest('li')).fontSize) * 10) / 10; })()"), 0.9)
    check("発表者ノートは、スライドに付き、画面には出ない",
          d.evaluate_js("[document.querySelectorAll('.slide')[0].querySelector('.slide-note').textContent.includes('時間は 5 分'), getComputedStyle(document.querySelector('.slide-note')).display]"), [True, 'none'])
    d.evaluate_js("Deck.goto(4)"); time.sleep(.4)
    check("段組みが横に並ぶ", d.evaluate_js("(() => { const c = document.querySelectorAll('.slide')[4].querySelectorAll('.deck-col'); return Math.abs(c[0].getBoundingClientRect().top - c[1].getBoundingClientRect().top) < 2 && c[1].getBoundingClientRect().left > c[0].getBoundingClientRect().left; })()"), True)
    d.evaluate_js("Deck.goto(0)")
    check("収まらないスライドは縮小される（4 枚目）、それでも収まらないものは印が付く（6 枚目）", d.evaluate_js("JSON.stringify([Deck.shrunk(), Deck.overflow()])"), '[[4],[6]]')
    check("最後のスライドは、脚注", d.evaluate_js("document.querySelectorAll('.slide')[6].textContent.includes('脚注の本文です')"), True)

    # --- 操作
    key(d, 'ArrowRight'); check("→ で次へ", st(d)['i'], 1)
    key(d, ' '); check("Space で次へ", st(d)['i'], 2)
    key(d, 'ArrowLeft'); check("← で前へ", st(d)['i'], 1)
    key(d, 'End'); check("End で最後へ", st(d)['i'], 6)
    key(d, 'ArrowRight'); check("最後で → を押しても、はみ出さない", st(d)['i'], 6)
    key(d, 'Home'); check("Home で最初へ", st(d)['i'], 0)
    key(d, 'ArrowLeft'); check("最初で ← を押しても、はみ出さない", st(d)['i'], 0)
    key(d, '4'); key(d, 'Enter'); check("数字 + Enter で、そのスライドへ（4 → 4 枚目）", st(d)['i'], 3)
    key(d, 'b'); check("B で暗転", st(d)['black'], 'black')
    check("暗転は、画面全体を覆う", d.evaluate_js("getComputedStyle(document.getElementById('screen')).display"), 'block')
    key(d, 'b'); check("もう一度 B で戻る", st(d)['black'], '')
    key(d, 'b'); d.evaluate_js("document.getElementById('screen').click()"); time.sleep(.3)
    check("暗転は、クリックでも戻る", st(d)['black'], '')
    key(d, 'w'); check("W で白画面", st(d)['black'], 'white'); key(d, 'w')
    key(d, 'l'); check("L でレーザーポインター", [st(d)['laser'], d.evaluate_js("document.body.classList.contains('laser')")], [True, True]); key(d, 'l')
    key(d, 'z'); check("Z で部分拡大", st(d)['zoom'], True)
    check("部分拡大では、拡大の倍率が掛かる", d.evaluate_js("document.getElementById('scaler').style.transform.includes('scale(')"), True)
    # 1 画面: 範囲を囲んで拡大 → 右下の地図の枠をつかんで動かす
    drag1 = "(() => { const t = document.getElementById('stage'), f = (n, x, y) => (n === 'mousemove' || n === 'mouseup' ? document : t).dispatchEvent(new MouseEvent(n, {clientX: innerWidth * x, clientY: innerHeight * y, button: 0, buttons: n === 'mouseup' ? 0 : 1, bubbles: true})); f('mousedown', %s, %s); f('mousemove', %s, %s); f('mouseup', %s, %s); })()"
    d.evaluate_js(drag1 % (0.1, 0.1, 0.35, 0.35, 0.35, 0.35)); time.sleep(.5)
    z0 = d.evaluate_js("Deck.state()")
    check("1 画面で、範囲を囲むと、その範囲が拡大される（倍率が上がり、枠の中心がその範囲の中心になる）", [z0['zk'] > 2, abs(z0['zc'][0] - 0.225) < 0.03, abs(z0['zc'][1] - 0.225) < 0.03], [True, True, True])
    d.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: innerWidth / 2, clientY: innerHeight / 2, bubbles: true}))"); time.sleep(.6)
    check("1 画面で、拡大中は、右下に地図が出る（スライド全体と、映っている範囲の枠）", d.evaluate_js("[getComputedStyle(document.getElementById('zmap')).display, document.getElementById('zmapf').offsetWidth > 0]"), ['block', True])
    mapg = "(() => { const m = document.getElementById('zmap').getBoundingClientRect(), s = Deck.state(), f = (n, x, y) => document.dispatchEvent(new MouseEvent(n, {clientX: m.left + m.width * x, clientY: m.top + m.height * y, button: 0, buttons: n === 'mouseup' ? 0 : 1, bubbles: true})); f('mousedown', %s, %s); f('mousemove', %s, %s); f('mouseup', %s, %s); })()"
    tr0 = d.evaluate_js("document.getElementById('scaler').style.transform")
    d.evaluate_js(mapg % (z0['zc'][0], z0['zc'][1], 0.6, 0.5, 0.6, 0.5)); time.sleep(.5)
    z1 = d.evaluate_js("Deck.state()")
    check("1 画面で、地図の枠をつかんで動かすと、拡大の位置が動く（枠の中心が、つかんだ位置に付いてくる）", [abs(z1['zc'][0] - 0.6) < 0.03, abs(z1['zc'][1] - 0.5) < 0.03, d.evaluate_js("document.getElementById('scaler').style.transform") != tr0], [True, True, True])
    d.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: 5, clientY: 5, bubbles: true}))"); time.sleep(.4)
    check("つかんで動かしたあと、マウスを動かしても、拡大の位置は動かない", d.evaluate_js("Deck.state().zc"), z1['zc'])
    d.evaluate_js(mapg % (z1['zc'][0], z1['zc'][1], -0.5, -0.5, -0.5, -0.5)); time.sleep(.5)
    ex = d.evaluate_js("(() => { const r = document.getElementById('scaler').getBoundingClientRect(), sc = Math.min(innerWidth / 1280, innerHeight / 720); const tx = (innerWidth - 1280 * sc) / 2, ty = (innerHeight - 720 * sc) / 2; return [Math.min(Math.abs(r.left), Math.abs(r.left - tx)) < 2, Math.min(Math.abs(r.top), Math.abs(r.top - ty)) < 2]; })()")
    check("地図の枠を、左上の外まで動かすと、スライドの左上の縁と角が、ちょうど画面に映る", ex, [True, True])
    key(d, 'z')
    d.evaluate_js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'D', ctrlKey: true, shiftKey: true, bubbles: true}))"); time.sleep(.3)
    d.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: 300, clientY: 200, bubbles: true}))"); time.sleep(.3)
    dg = d.evaluate_js("[getComputedStyle(document.getElementById('diag')).display, document.getElementById('diag').textContent.includes('devicePixelRatio'), document.getElementById('diagdot').style.left, document.getElementById('diagdot').style.top]")
    check("Ctrl+Shift+D で、診断（倍率・窓の大きさ・マウスの位置）が出て、赤い輪が、ページが認識しているマウスの位置に付く", dg, ['block', True, '300px', '200px'])
    d.evaluate_js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'D', ctrlKey: true, shiftKey: true, bubbles: true}))"); time.sleep(.2)
    check("もう一度 Ctrl+Shift+D で閉じる", d.evaluate_js("getComputedStyle(document.getElementById('diag')).display"), 'none')
    key(d, '?'); check("? で操作の一覧", d.evaluate_js("document.getElementById('help').classList.contains('on')"), True); key(d, 'Escape')
    check("Esc で操作の一覧が閉じる", d.evaluate_js("document.getElementById('help').classList.contains('on')"), False)

    # --- スライド一覧
    key(d, 'g'); check("G でスライド一覧が開く（7 枚）", [st(d)['overview'], d.evaluate_js("document.querySelectorAll('#overview .thumb').length")], [True, 7])
    check("一覧のサムネイルでも、表紙は中央寄せのまま", d.evaluate_js("getComputedStyle(document.querySelector('#overview .thumb .slide')).display"), "flex")
    fit = d.evaluate_js("Math.round(parseFloat(document.querySelectorAll('.slide')[3].dataset.fit) * 100)")
    check("一覧に、縮小と収まらない印が付く", d.evaluate_js("[...document.querySelectorAll('#overview .thumb .warn')].map(e => e.textContent)"), ["縮小 %d%%" % fit, "収まらない"])
    key(d, 'ArrowRight'); key(d, 'Enter'); check("一覧で → と Enter を押すと、そのスライドへ（4 → 5 枚目）", [st(d)['overview'], st(d)['i']], [False, 4])
    key(d, 'g'); d.evaluate_js("document.querySelectorAll('#overview .thumb')[1].click()"); time.sleep(.3)
    check("一覧のサムネイルを押すと、そのスライドへ", [st(d)['overview'], st(d)['i']], [False, 1])

    # --- 画面の比率
    key(d, 'r'); check("R で比率が変わる（16:10 → 幅 1152）", [st(d)['ratio'], st(d)['W']], ['16:10', 1152])
    key(d, 'r'); check("4:3 → 幅 960", [st(d)['ratio'], st(d)['W']], ['4:3', 960])
    key(d, 'r'); check("画面に合わせる → 窓の比率", [st(d)['ratio'], abs(st(d)['W'] / 720 - d.evaluate_js("innerWidth / innerHeight")) < 0.02], ['auto', True])
    key(d, 'r'); check("もう一度で、16:9 に戻る", [st(d)['ratio'], st(d)['W']], ['16:9', 1280])

    # --- リンクは開かない
    d.evaluate_js("goto = Deck.goto; Deck.goto(2)"); time.sleep(.3)
    check("発表中は、リンクを押しても、ウィンドウが別のページに変わらない",
          d.evaluate_js("(() => { const a = document.querySelector('.slide.cur a'); const e = new MouseEvent('click', {bubbles: true, cancelable: true}); a.dispatchEvent(e); return e.defaultPrevented; })()"), True)

    # --- 印刷用の紙面
    pp = json.loads(d.evaluate_js("JSON.stringify(Deck.preparePrint(false))"))
    check("印刷（スライド）: 1 スライド 1 ページ、ページの大きさはスライド", [pp['pages'], pp['w'], pp['h'], d.evaluate_js("document.querySelectorAll('#printroot .page').length")], [7, 1280, 720, 7])
    check("印刷（スライド）: 用紙の指定がスライドの大きさ", d.evaluate_js("document.getElementById('pagestyle').textContent.includes('1280px 720px')"), True)
    check("印刷（スライド）: 表紙は、中央寄せのまま（画面と同じ配置）", d.evaluate_js("getComputedStyle(document.querySelector('#printroot .page .slide')).display"), "flex")
    d.evaluate_js("Deck.endPrint()")
    check("印刷の紙面は、片付けられる", d.evaluate_js("[document.querySelectorAll('#printroot .page').length, !!document.getElementById('pagestyle')]"), [0, False])
    pp = json.loads(d.evaluate_js("JSON.stringify(Deck.preparePrint(true))"))
    check("配布資料: A4 縦、ノートが付く", [pp['w'], pp['h'], d.evaluate_js("document.querySelectorAll('#printroot .page .note')[0].textContent.includes('時間は 5 分')")], [794, 1123, True])
    d.evaluate_js("Deck.endPrint()")
    d.destroy(); dwin.clear()

    # --- テーマ
    html, _ = build(theme='dark')
    d, ok = open_deck(html); time.sleep(1)
    check("ダークのテーマ: 背景が暗い", d.evaluate_js("getComputedStyle(document.querySelector('.slide.cur')).backgroundColor"), 'rgb(13, 17, 23)')
    d.destroy(); dwin.clear()
    js("window.__tids = null; api.deck_prepare(%s).then(a => { window.__tids = a.themes; });" % json.dumps(DOC))
    wait("window.__tids !== null")
    user_id = [t['id'] for t in json.loads(js("JSON.stringify(window.__tids)")) if t['name'] == '自分'][0]
    check("自分のテーマが一覧に出る（文書フォルダー）", user_id.startswith('user:'), True)
    html, _ = build(theme=user_id)
    d, ok = open_deck(html); time.sleep(1)
    check("自分のテーマ: 背景色と、埋め込まれた背景画像（データ）が効く",
          d.evaluate_js("[getComputedStyle(document.querySelector('.slide.cur')).backgroundColor, document.querySelector('style').textContent.includes('data:image/png;base64')]"), ['rgb(255, 243, 205)', True])
    d.destroy(); dwin.clear()
    # --- 見本のテーマ: 表紙が、見える（背景と文字が、同じ色にならない）
    mk = api.deck_make_theme(DOC)
    check("テーマの見本を作る", [mk["error"], os.path.isfile(mk["path"])], [None, True])
    js("window.__tids = null; api.deck_prepare(%s).then(a => { window.__tids = a.themes; });" % json.dumps(DOC))
    wait("window.__tids !== null")
    sample_id = [t["id"] for t in json.loads(js("JSON.stringify(window.__tids)")) if t["name"] == "マイテーマ"][0]
    html, _ = build(theme=sample_id)
    d, ok = open_deck(html); time.sleep(1)
    cover = json.loads(d.evaluate_js("JSON.stringify((() => { const s = document.querySelector('.slide.sd-lead'); return [getComputedStyle(s).backgroundColor, getComputedStyle(s.querySelector('.md-body')).color, getComputedStyle(s.querySelector('h1')).color]; })())"))
    check("見本のテーマ: 表紙の背景と、文字・見出しの色が違う（空白に見えない）", [cover[0] != cover[1], cover[0] != cover[2]], [True, True])
    check("見本のテーマ: 表紙の背景は、見出しの色（アクセント）そのものではなく、濃い色", cover[0], "rgb(180, 84, 26)")
    d.destroy(); dwin.clear()

    # --- 編集中の位置から始める
    js("cm.setCursor({line: 20, ch: 0})")
    html, info = build(from_cursor=True)
    check("編集中の位置のスライドから始める（20 行目は 3 枚目の途中）", info['start'], 2)
    d, ok = open_deck(html); time.sleep(1)
    check("その位置で開く", st(d)['i'], 2)
    d.destroy(); dwin.clear()

    # --- 書き込み（マーキング）
    html, _ = build()
    d, ok = open_deck(html); time.sleep(1)
    SC = '#scaler'
    drag(d, SC, 0.2, 0.2, 0.4, 0.4)
    check("レーザーポインターが切れていると、ドラッグしても書き込めない（書き込みは、L を入れているときだけ）", [st(d)['laser'], st(d)['ink']], [False, 0])
    key(d, 'l')
    check("L でレーザーポインターを入れると、書き込めるようになる", [st(d)['laser'], st(d)['draw']], [True, True])
    d.evaluate_js("document.getElementById('stage').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))"); time.sleep(.3)
    check("動かさないクリックは、これまでどおり次のスライドへ", st(d)['i'], 1)
    key(d, 'Home')
    drag(d, SC, 0.2, 0.3, 0.6, 0.5, click=True)
    check("左ボタンのドラッグで、線が引ける", [st(d)['ink'], st(d)['tool'], svg_count(d, 'polyline')], [1, 'pen', 1])
    check("ドラッグのあとのクリックでは、スライドは進まない", st(d)['i'], 0)
    first = d.evaluate_js("document.querySelector('#ink polyline').getAttribute('points').split(' ')[0].split(',').map(Number)")
    check("線の始まりは、押した位置（スライド上の 0.2・0.3）", [abs(first[0] - 0.2 * 1280) < 2, abs(first[1] - 0.3 * 720) < 2], [True, True])
    drag(d, SC, 0.1, 0.8, 0.5, 0.8, shiftKey=True)
    check("Shift+ドラッグで、直線", [st(d)['ink'], svg_count(d, 'line')], [2, 1])
    drag(d, SC, 0.1, 0.9, 0.4, 0.6, ctrlKey=True)
    check("Ctrl+ドラッグで、矢印（線と、矢じり）", [st(d)['ink'], svg_count(d, 'line'), svg_count(d, 'polyline')], [3, 2, 2])
    key(d, 'c')
    check("C キーで、ペンの色が変わる（赤 → 青）", st(d)['color'], 1)
    drag(d, SC, 0.7, 0.2, 0.9, 0.4)
    check("変えた色で、線が引ける", last_attr(d, 'stroke'), '#1f6feb')
    d.evaluate_js("Deck.goto(1)"); time.sleep(.3)
    mouse(d, SC, 'contextmenu', 0.5, 0.5, 2, 2); time.sleep(.3)
    check("右クリックは、書き込みが入っていても、これまでどおり前のスライドへ", st(d)['i'], 0)
    for _ in range(4):
        key(d, 'c')
    check("C キーを続けると、色が一巡する（青 → 緑 → 黄 → 黒 → 赤）", st(d)['color'], 0)
    lz0 = st(d)['lz']
    drag(d, SC, 0.7, 0.6, 0.9, 0.7)
    w_small = float(last_attr(d, 'stroke-width'))
    key(d, ']'); key(d, ']'); key(d, ']'); time.sleep(.4)
    drag(d, SC, 0.7, 0.7, 0.9, 0.8)
    w_big = float(last_attr(d, 'stroke-width'))
    check("] でペンの大きさが変わる（30 → 40 → 48 → 60）", [lz0, st(d)['lz']], [30, 60])
    check("大きさに応じて、ペンの太さも変わる", w_big > w_small, True)
    key(d, '['); key(d, '['); key(d, '['); time.sleep(.3)
    key(d, 'm')
    check("M でペンの種類が変わる（ペン → マーカー）", st(d)['tool'], 'marker')
    drag(d, SC, 0.1, 0.1, 0.4, 0.12)
    check("マーカーは、半透明の太い線", last_attr(d, 'stroke-opacity'), '0.38')
    n0 = st(d)['ink']
    d.evaluate_js("Deck.goto(1)"); time.sleep(.4)
    check("スライドを変えると、書き込みは見えなくなる（スライドごと）", [st(d)['ink'], svg_count(d, 'polyline')], [0, 0])
    d.evaluate_js("Deck.goto(0)"); time.sleep(.4)
    check("同じスライドに戻ると、書いたものが残っている", st(d)['ink'], n0)
    key(d, 'u'); check("U で 1 本戻る", st(d)['ink'], n0 - 1)
    key(d, 'e'); check("E で、このスライドの書き込みが消える", [st(d)['ink'], svg_count(d, 'polyline') + svg_count(d, 'line')], [0, 0])
    d.evaluate_js("Deck.goto(1)"); time.sleep(.3)
    drag(d, SC, 0.2, 0.2, 0.5, 0.5); d.evaluate_js("Deck.goto(2)"); time.sleep(.3); drag(d, SC, 0.2, 0.2, 0.5, 0.5)
    check("別のスライドにも書ける", st(d)['inkAll'], 2)
    key(d, 'E'); check("Shift+E で、すべてのスライドの書き込みが消える", [st(d)['inkAll'], st(d)['ink']], [0, 0])
    key(d, 'l'); check("L でレーザーポインターを切ると、書き込めなくなる", [st(d)['laser'], st(d)['draw']], [False, False])
    drag(d, SC, 0.2, 0.2, 0.5, 0.5)
    check("レーザーポインターが切れていると、ドラッグしても線は引けない", st(d)['inkAll'], 0)
    d.destroy(); dwin.clear()

    # --- レーザーの大きさを、発表の画面で選べる
    js("window.__b = null; api.deck_prepare(null).then(a => deckBuild({theme: 'light', ratio: '16:9', fromCursor: false, assets: a.assets, title: 't', laser: 48})).then(b => { window.__b = b; });")
    wait("window.__b !== null", 40)
    d, ok = open_deck(js("window.__b.html")); time.sleep(1)
    check("発表の画面で選んだ大きさ（48）で始まる（点の大きさは、48 × 拡大率）", [st(d)["lz"], abs(d.evaluate_js("Deck.state().lpx") - round(48 * d.evaluate_js('Math.min(innerWidth / 1280, innerHeight / 720)'))) <= 1], [48, True])
    d.destroy(); dwin.clear()

    # --- 聴衆の画面と発表者ビューの連動（全画面にしない）
    html, _ = build()
    r = api.deck_open(html, {'screen': 0, 'presenter': True, 'fullscreen': False, 'title': '試験', 'shot_dir': tmp, 'shot_base': 'deck'})
    check("発表を始める（聴衆と発表者ビューの 2 つ）", [r['error'], r['windows']], [None, ['audience', 'presenter']])
    ws = api._deck._windows
    ok1 = wait("!!(window.Deck && window.Deck.state)", 25, ws['audience']) and wait("!!(window.Deck && window.Deck.state)", 25, ws['presenter'])
    check("2 つとも動き出す", ok1, True)
    r2 = api.deck_open(html, {'screen': 0, 'presenter': True, 'fullscreen': False, 'title': '試験'})
    check("発表中にもう一度開こうとしても、断られ、画面は増えない（聴衆の画面が複数にならない）", [bool(r2['error']), api.deck_running(), list(api._deck._windows) == ['audience', 'presenter'], api._deck._windows['audience'] is ws['audience']], [True, True, True, True])
    aud, pres = ws['audience'], ws['presenter']
    aud.move(20, 20); aud.resize(900, 520); pres.move(960, 20); pres.resize(1000, 700); time.sleep(1)
    check("役割が分かれている", [st(aud)['role'], st(pres)['role']], ['audience', 'presenter'])
    check("発表者ビューでも、表紙は聴衆の画面と同じ配置（中央寄せ）", pres.evaluate_js("[getComputedStyle(document.querySelector('.cur-pane .slide')).display, getComputedStyle(document.querySelector('.cur-pane .slide .md-body')).textAlign]"), ["flex", "center"])
    hint = pres.evaluate_js("document.getElementById('phint').textContent")
    check("発表者ビューに、ポインターのボタンはない（キーで操作する）", pres.evaluate_js("[!!document.getElementById('plaserminus'), !!document.getElementById('plaserplus')]"), [False, False])
    check("発表者ビューに、キー操作のメモが出る（スライド一覧 G・画面の比率 R など）", all(t in hint for t in ("G", "スライド一覧", "R", "画面の比率", "B", "暗転", "?", "操作の一覧", "L", "Z")), True)
    check("メモは、L・大きさ・色・ペンの種類・ドラッグ・戻す・消す・Z の順に並ぶ", [hint.index("レーザー") < hint.index("大きさ") < hint.index("色") < hint.index("ペンの種類") < hint.index("書き込み") < hint.index("戻す") < hint.index("消す") < hint.index("部分拡大")], [True])
    ls = "(() => { const s = Deck.state(), sc = Math.min(innerWidth / 1280, innerHeight / 720); return [s.lz, s.lpx, sc]; })()"
    lsp = "(() => { const s = Deck.state(), p = document.querySelector('#presenter .cur-pane'), sc = Math.min(p.clientWidth / 1280, p.clientHeight / 720); return [s.lz, s.lpx, sc]; })()"
    a = aud.evaluate_js(ls); p = pres.evaluate_js(lsp)
    check("聴衆の画面: レーザーの点の大きさは、スライドの大きさに比例する（既定 30 × 拡大率）", [a[0], abs(a[1] - round(30 * a[2])) <= 1, a[1] >= 8], [30, True, True])
    check("発表者ビュー: 点の大きさも、「いまのスライド」の大きさに比例する", [p[0], abs(p[1] - round(30 * p[2])) <= 1], [30, True])
    aud.resize(600, 340); time.sleep(1.2)
    b = aud.evaluate_js(ls)
    check("窓の大きさを変えても、スライドに対する点の大きさは変わらない", abs(b[1] / b[2] - a[1] / a[2]) < 2, True)
    aud.resize(900, 520); time.sleep(1)
    key(aud, "]"); time.sleep(.8)
    check("] で点が大きくなり（30 → 40）、発表者ビューにも反映される", [aud.evaluate_js("Deck.state().lz"), pres.evaluate_js("Deck.state().lz")], [40, 40])
    key(pres, "["); key(pres, "["); time.sleep(.8)
    check("発表者ビューで [ を 2 回押すと、小さくなり（24）、聴衆の画面にも反映される", [aud.evaluate_js("Deck.state().lz"), pres.evaluate_js("Deck.state().lz")], [24, 24])
    key(pres, "]"); key(pres, "]"); time.sleep(.8)
    check("発表者ビューで ] を 2 回押すと、大きくなる（24 → 30 → 40）", [aud.evaluate_js("Deck.state().lz"), pres.evaluate_js("Deck.state().lz")], [40, 40])
    key(pres, "["); time.sleep(.8)
    check("使い終わったら、既定の 30 に戻しておく", [aud.evaluate_js("Deck.state().lz"), abs(aud.evaluate_js("Deck.state().lpx") - round(30 * aud.evaluate_js("Math.min(innerWidth / 1280, innerHeight / 720)"))) <= 1], [30, True])
    # --- 書き込み: 発表者ビューで書くと、聴衆の画面にも出る
    key(pres, 'l'); time.sleep(.7)
    check("発表者ビューで L を入れると、聴衆の画面でも入る（書き込みは、L を入れているとき）", [st(pres)['laser'], st(aud)['laser']], [True, True])
    drag(pres, '#presenter .cur-pane .inner', 0.3, 0.4, 0.7, 0.6)
    time.sleep(.8)
    check("発表者ビューのドラッグで、聴衆の画面にも線が出る", [st(pres)['ink'], st(aud)['ink']], [1, 1])
    fa = aud.evaluate_js("document.querySelector('#ink polyline').getAttribute('points').split(' ')[0].split(',').map(Number)")
    check("線の位置が、スライド上で同じ（0.3・0.4）", [abs(fa[0] - 0.3 * 1280) < 3, abs(fa[1] - 0.4 * 720) < 3], [True, True])
    key(pres, 'c'); time.sleep(.6)
    check("発表者ビューの C で、ペンの色が変わり、聴衆の画面にも合う", [st(pres)['color'], st(aud)['color']], [1, 1])
    drag(aud, '#scaler', 0.1, 0.1, 0.3, 0.2); time.sleep(.8)
    check("聴衆の画面で書いた線も、発表者ビューに出る（青）", [st(aud)['ink'], st(pres)['ink'], pres.evaluate_js("document.querySelector('#presenter svg.ink').lastElementChild.getAttribute('stroke')")], [2, 2, '#1f6feb'])
    # --- 聴衆の画面の保存（S）。書き込みごと PNG になり、補助表示（レーザー・案内）は写らない
    shotdir = os.path.join(tmp, 'deck-スライドの画面')
    key(pres, 's')
    check("発表者ビューの S で、聴衆の画面が PNG で保存される（文書の隣の「文書名-スライドの画面」）", wait_pngs(shotdir, 1), True)
    f1 = pngs(shotdir)[0] if pngs(shotdir) else ''
    check("名前は「スライド番号_日時」", bool(re.match(r'^スライド01_\d{8}-\d{6}\.png$', f1)), True)
    img = read_png(os.path.join(shotdir, f1))
    iw, ih = aud.evaluate_js("[innerWidth, innerHeight]")
    check("画像の大きさは、聴衆の窓の表示領域と同じ（窓の枠は含まない）", [abs(img[0] - iw) <= 2, abs(img[1] - ih) <= 2], [True, True])
    check("赤い書き込みが、画像に写っている", count_reddish(img) > 500, True)
    check("撮ったあとは、補助表示を隠す印が外れる（両方の画面）", [aud.evaluate_js("document.body.classList.contains('shot')"), pres.evaluate_js("document.body.classList.contains('shot')")], [False, False])
    check("発表者ビューに、保存した知らせが出る", "保存しました" in pres.evaluate_js("document.getElementById('toast').textContent"), True)
    key(pres, 'u'); time.sleep(.8)
    check("発表者ビューの U で、聴衆の画面の線も 1 本戻る", [st(pres)['ink'], st(aud)['ink']], [1, 1])
    key(aud, 'e'); time.sleep(.8)
    check("聴衆の画面の E で、発表者ビューの書き込みも消える", [st(pres)['ink'], st(aud)['ink']], [0, 0])
    key(aud, 's')
    check("聴衆の画面の S でも保存できる（2 枚目。名前が重ならない）", wait_pngs(shotdir, 2), True)
    img2 = read_png(os.path.join(shotdir, pngs(shotdir)[-1]))
    check("書き込みを消したあとの画像には、赤が写らない（レーザーの点も写らない）", count_reddish(img2) < 100, True)
    # --- メモ書き（吹き出し）: T で作り、打ち込み、動かし、大きさを変え、消す。両方の画面に出る
    i_memo = st(aud)['i']
    key(pres, 't')
    check("発表者ビューの T で、メモが作られ、打ち込める状態になる（聴衆の画面にも出る）", [len(memos(pres)), len(memos(aud)), memos(pres)[0]['ed']], [1, 1, True])
    check("打ち込み欄に、カーソルがある", pres.evaluate_js("document.activeElement && document.activeElement.className"), 'medit')
    pres.evaluate_js("document.querySelector('.memo .medit').dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowRight', bubbles: true}))"); time.sleep(.5)
    check("打ち込み中のキーは、スライド操作にならない（→ でスライドが進まない）", [st(pres)['i'], st(aud)['i']], [i_memo, i_memo])
    type_memo(pres, '次回の理事会で決めます。長い文を打ち込んで、枠の幅に合わせて折り返されることを確かめます。長い文を打ち込んで、枠の幅に合わせて折り返されることを確かめます。')
    check("打ち込んだ文字が、聴衆の画面に出る", memos(aud)[0]['text'].startswith('次回の理事会で決めます'), True)
    pres.evaluate_js("document.querySelector('.memo .medit').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))"); time.sleep(.6)
    check("Esc で打ち込みが終わる（スライドショーは終わらない）", [memos(pres)[0]['ed'], memos(aud)[0]['ed'], st(aud)['n']], [False, False, 7])
    check("文字は、枠の幅で折り返す（横にはみ出さない）", aud.evaluate_js("(() => { const t = document.querySelector('.memo .mtext'); return t.scrollWidth <= t.clientWidth + 1; })()"), True)
    check("枠は、文字が収まるまで高さが伸びる（隠れて読めなくならない）", aud.evaluate_js("(() => { const t = document.querySelector('.memo .mtext'); return t.scrollHeight <= t.clientHeight + 1; })()"), True)
    check("吹き出しは不透明（下のスライドを隠す）", aud.evaluate_js("getComputedStyle(document.querySelector('.memo')).backgroundColor"), 'rgb(255, 253, 242)')
    key(aud, 's')
    check("メモを付けて S で保存する（3 枚目）", wait_pngs(shotdir, 3), True)
    img3 = read_png(os.path.join(shotdir, pngs(shotdir)[-1]))
    check("保存した画像に、吹き出しの地の色が、広く写っている", count_fill(img3) > 6000, True)
    m0 = memos(aud)[0]
    drag(aud, '.memo', 0.5, 0.4, 0.8, 0.7, click=True); time.sleep(.8)
    ma, mp = memos(aud)[0], memos(pres)[0]
    check("ドラッグで、メモが動く（スライドは進まない）", [ma['l'] != m0['l'] and ma['t'] != m0['t'], st(aud)['i']], [True, i_memo])
    check("動かした位置が、発表者ビューにも同じに出る", [ma['l'], ma['t']], [mp['l'], mp['t']])
    check("選ばれている（大きさを変える角と、消すボタンが出る）", [ma['sel'], aud.evaluate_js("getComputedStyle(document.querySelector('.memo .mgrip')).display"), aud.evaluate_js("getComputedStyle(document.querySelector('.memo .mdel')).display")], [True, 'block', 'block'])
    key(aud, 's')
    check("選択の枠や角は、保存した画像には写らない（隠す印が、撮ったあとで外れる）", [wait_pngs(shotdir, 4), aud.evaluate_js("document.body.classList.contains('shot')")], [True, False])
    w0 = float(ma['w'][:-2])
    drag(aud, '.memo .mgrip', 0.5, 0.5, 0.5 + 0.2, 0.5 + 0.1, click=True); time.sleep(.8)
    ma, mp = memos(aud)[0], memos(pres)[0]
    check("右下の角のドラッグで、大きさが変わる（両方の画面で同じ）", [float(ma['w'][:-2]) > w0, ma['w'], ma['h']], [True, mp['w'], mp['h']])
    check("大きさを変えても、スライドは進まない", [st(aud)['i'], st(pres)['i']], [i_memo, i_memo])
    mouse(aud, '.memo', 'contextmenu', 0.5, 0.5, 2, 2); time.sleep(.6)
    check("メモの上の右クリックでは、前のスライドへ戻らない", [st(aud)['i'], len(memos(aud))], [i_memo, 1])
    aud.evaluate_js("document.querySelector('.memo').dispatchEvent(new MouseEvent('dblclick', {bubbles: true}))"); time.sleep(.5)
    check("ダブルクリックで、書き直せる（もとの文字が入っている）", [memos(aud)[0]['ed'], aud.evaluate_js("document.querySelector('.memo .medit').value.startsWith('次回の理事会')")], [True, True])
    type_memo(aud, '書き直しました')
    aud.evaluate_js("document.querySelector('.memo .medit').dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', ctrlKey: true, bubbles: true}))"); time.sleep(.8)
    check("書き直した文字が、発表者ビューにも出る（Ctrl+Enter で終わる）", [memos(pres)[0]['text'], memos(aud)[0]['ed']], ['書き直しました', False])
    mc = lambda win: win.evaluate_js("document.querySelector('.memo').style.getPropertyValue('--mc')")
    c_before, pen_before = mc(aud), st(aud)['color']
    key(aud, 'c'); time.sleep(.8)
    check("メモが選ばれているときの C は、そのメモの色を変える（発表者ビューにも。ペンの色は変えない）", [mc(aud) != c_before, mc(aud) == mc(pres), st(aud)['color']], [True, True, pen_before])
    d_i = st(aud)['i']; aud.evaluate_js("Deck.goto(%d)" % (d_i + 1)); time.sleep(.8)
    check("別のスライドには、メモは出ない（スライドごとに覚える）", [len(memos(aud)), len(memos(pres))], [0, 0])
    aud.evaluate_js("Deck.goto(%d)" % d_i); time.sleep(.8)
    check("戻ると、また出る（位置も同じ）", [len(memos(aud)), len(memos(pres)), memos(aud)[0]['l']], [1, 1, ma['l']])
    geo = lambda win: json.loads(win.evaluate_js("(() => { const m = document.querySelector('.memo'), r = m.getBoundingClientRect(), L = m.parentNode.getBoundingClientRect(), pl = m.querySelector('.mtail polyline');"
                                                 " const k = r.width / m.offsetWidth, tip = pl ? pl.getAttribute('points').split(' ')[1].split(',').map(Number) : null;"
                                                 " const cx = tip ? r.left + tip[0] * k : NaN, cy = tip ? r.top + tip[1] * k : NaN;"
                                                 " return JSON.stringify({d: m.querySelector('.mdir.on') && m.querySelector('.mdir.on').dataset.dir, tl: cx - r.left, tr: cx - r.right, tt: cy - r.top, tb: cy - r.bottom, hasTail: !!pl,"
                                                 " in: [cx >= L.left - 1, cx <= L.right + 1, cy >= L.top - 1, cy <= L.bottom + 1, r.left >= L.left - 1, r.right <= L.right + 1, r.top >= L.top - 1, r.bottom <= L.bottom + 1]}); })()"))
    mouse(aud, '.memo', 'mousedown', 0.5, 0.5, 0, 1); mouse(aud, '.memo', 'mouseup', 0.5, 0.5, 0, 0); time.sleep(.5)
    g = geo(aud)
    check("吹き出し口は、はじめ（どの辺でも）描かれている（先端が枠の外にあり、三角が描かれる）", [g['d'] in ('t', 'b', 'l', 'r'), g['hasTail']], [True, True])
    for side, cond in (('t', lambda g: g['tt'] < -5), ('l', lambda g: g['tl'] < -5), ('r', lambda g: g['tr'] > 5), ('b', lambda g: g['tb'] > 5)):
        aud.evaluate_js("document.querySelector('.memo .mdir-%s').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))" % side); time.sleep(.8)
        ga, gp = geo(aud), geo(pres)
        check("吹き出し口を%sへ変えると、その辺に出る（両方の画面で同じ。スライドの外へはみ出さない）" % {'t': '上', 'l': '左', 'r': '右', 'b': '下'}[side],
              [ga['d'], gp['d'], cond(ga), cond(gp), all(ga['in'])], [side, side, True, True, True])
    check("向きを変えても、スライドは進まない・メモは増えない", [st(aud)['i'], len(memos(aud))], [i_memo, 1])
    # 先端を、好きな位置へ動かす
    pt = lambda win: json.loads(win.evaluate_js("(() => { const m = document.querySelector('.memo'), r = m.getBoundingClientRect(), t = m.querySelector('.mtip').getBoundingClientRect(); return JSON.stringify([(t.left + t.right) / 2 - r.left, (t.top + t.bottom) / 2 - r.top, r.left, r.top]); })()"))
    p0 = pt(aud)
    drag(aud, '.memo .mtip', 0.5, 0.5, 0.5 + 0.5, 0.5 - 40.0, click=True); time.sleep(.9)
    pa, pp = pt(aud), pt(pres)
    check("先端のハンドルをドラッグすると、吹き出し口の先端が動く（枠は動かない・スライドは進まない）", [pa[0] != p0[0] or pa[1] != p0[1], pa[2], pa[3], st(aud)['i']], [True, p0[2], p0[3], i_memo])
    ga, gp = geo(aud), geo(pres)
    tailhtml = lambda win: win.evaluate_js("document.querySelector('.memo .mtail').innerHTML")
    check("先端は、両方の画面で同じ（吹き出し口の描画が同じ）。スライドの外へは出ない", [tailhtml(aud) == tailhtml(pres) and len(tailhtml(aud)) > 0, all(ga['in'])], [True, True])
    check("先端が上へ出ると、吹き出し口は上に描かれる（三角が描かれる）", [ga['tt'] < -5, ga['hasTail']], [True, True])
    mv0 = pt(aud)
    drag(aud, '.memo', 0.5, 0.5, 0.45, 0.6, click=True); time.sleep(.9)
    mv1 = pt(aud)
    check("吹き出しを動かすと、先端も一緒に動く（枠との位置関係は変わらない）", [abs((mv1[0]) - mv0[0]) < 2 and abs(mv1[1] - mv0[1]) < 2, mv1[2] != mv0[2] or mv1[3] != mv0[3]], [True, True])
    # 文字の大きさ
    fs = lambda win: win.evaluate_js("parseFloat(getComputedStyle(document.querySelector('.memo')).fontSize)")
    fit = lambda win: win.evaluate_js("(() => { const t = document.querySelector('.memo .mtext'); return t.scrollHeight <= t.clientHeight + 1 && t.scrollWidth <= t.clientWidth + 1; })()")
    f0, h0 = fs(aud), memos(aud)[0]['h']
    aud.evaluate_js("document.querySelector('.memo .mfs-p').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))"); time.sleep(.9)
    check("A＋で、文字が大きくなる（両方の画面で同じ。スライドは進まない）", [fs(aud) > f0, fs(aud) == fs(pres), st(aud)['i']], [True, True, i_memo])
    check("文字が大きくなっても、枠に収まる（高さが伸びる）。吹き出し口は描かれたまま", [fit(aud), fit(pres), geo(aud)['hasTail']], [True, True, True])
    f1 = fs(aud)
    key(aud, ']'); time.sleep(.9)
    check("吹き出しを選んでいるときの ] でも、1 段大きくなる（ポインターの大きさは変わらない）", [fs(aud) > f1, fs(pres) == fs(aud)], [True, True])
    key(aud, '['); key(aud, '['); key(aud, '['); time.sleep(.9)
    check("[ で小さくなる。枠は縮まない（文字が小さくなっても、高さはそのまま）", [fs(aud) < f1, fs(aud) == fs(pres), float(memos(aud)[0]['h'][:-2]) >= float(h0[:-2])], [True, True, True])
    aud.evaluate_js("for (let i = 0; i < 12; i++) document.querySelector('.memo .mfs-m').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))"); time.sleep(.9)
    check("いちばん小さい大きさで止まる（それより小さくならない）", fs(aud), 16.0)
    # 書き込みつきの PDF（Shift+S）: 線と吹き出しが、そのスライドのページに載る。操作用の部品は載らない
    drag(pres, '#presenter .cur-pane .inner', 0.1, 0.1, 0.4, 0.2); time.sleep(.8)
    meta = json.loads(aud.evaluate_js("JSON.stringify((() => { Deck.preparePrint(false, true); const pg = [...document.querySelectorAll('#printroot .page')], cur = pg[%d];"
                                      " const o = {pages: pg.length, ink: cur.querySelectorAll('svg.ink polyline, svg.ink line, svg.ink circle').length, memo: cur.querySelectorAll('.memo').length, others: pg.filter((p, i) => i !== %d).reduce((a, p) => a + p.querySelectorAll('.memo, svg.ink').length, 0),"
                                      " parts: document.querySelectorAll('#printroot .memo .mgrip, #printroot .memo .mdel, #printroot .memo .mtip, #printroot .memo .medit, #printroot .memo .mdir').length, text: cur.querySelector('.memo .mtext').textContent};"
                                      " Deck.endPrint(); o.after = document.getElementById('printroot').children.length; return o; })())" % (i_memo, i_memo)))
    check("印刷用のページに、全スライド分が並び、そのスライドに線と吹き出しが載る（他のスライドには載らない）", [meta['pages'], meta['ink'] >= 1, meta['memo'], meta['others'], meta['text']], [7, True, 1, 0, memos(aud)[0]['text']])
    check("吹き出しの操作用の部品（角・×・青い丸・打ち込み欄）は、ページに載らない。組んだページは、あとで片付く", [meta['parts'], meta['after']], [0, 0])
    key(aud, 'S')
    check("Shift+S で、書き込みつきの PDF が保存される（文書の隣の「文書名-スライドの画面」）", wait_files(shotdir, '.pdf', 1, 40), True)
    pdfs = [f for f in os.listdir(shotdir) if f.endswith('.pdf')]
    data = open(os.path.join(shotdir, pdfs[0]), 'rb').read()
    check("PDF は 7 ページ（全スライド）で、名前は「書き込みつき_日時.pdf」", [data[:5], len(re.findall(rb'/Type\s*/Page(?![a-z])', data)), bool(re.match(r'^書き込みつき_\d{8}-\d{6}\.pdf$', pdfs[0]))], [b'%PDF-', 7, True])
    time.sleep(.5)
    check("保存したあと、画面は元に戻っている（聴衆の画面の印刷用ページは空・メモは残る）", [aud.evaluate_js("document.getElementById('printroot').children.length"), len(memos(aud))], [0, 1])
    # 自動保存: 書き込み・吹き出しを変えると、一時ファイルに書かれる（フリーズ・異常終了のあと、復元するため）
    apath = api._deck.autosave_path()
    auto = wait_autosave(apath, 1, 1)
    check("線と吹き出しが、自動で一時ファイルに書かれる（発表者ビューで書いたものも）", [auto is not None, bool(auto) and auto['clean'], bool(auto) and auto['notes'][0]['t'] == memos(aud)[0]['text']], [True, False, True])
    auto_text = open(apath, encoding='utf-8').read() if auto else ''
    aud.evaluate_js("document.querySelector('.memo .mdel').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))"); time.sleep(.8)
    check("×で、メモが消える（両方の画面）", [len(memos(aud)), len(memos(pres)), st(aud)['i']], [0, 0, i_memo])
    key(aud, 't'); aud.evaluate_js("document.querySelector('.memo .medit').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))"); time.sleep(.6)
    check("聴衆の画面でも T で作れる。何も書かずに Esc で終えたメモは残らない", [len(memos(aud)), len(memos(pres))], [0, 0])
    key(aud, 't'); type_memo(aud, '残るメモ'); key(aud, 'e'); key(aud, 'E'); time.sleep(.5)
    aud.evaluate_js("document.querySelector('.memo .medit').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))"); time.sleep(.6)
    key(aud, 'e'); key(aud, 'E'); time.sleep(.6)
    check("線を消す E・Shift+E では、メモは消えない（別のもの）", [len(memos(aud)), len(memos(pres))], [1, 1])
    key(aud, 'Delete'); time.sleep(.6)
    check("選ばれているメモは、Delete で消せる", [len(memos(aud)), len(memos(pres))], [0, 0])

    key(aud, 'l'); time.sleep(.8)
    check("聴衆の画面で L を切ると、発表者ビューでも切れて、書き込めなくなる", [st(pres)['laser'], st(aud)['laser'], st(pres)['draw']], [False, False, False])
    drag(pres, '#presenter .cur-pane .inner', 0.3, 0.3, 0.5, 0.4); time.sleep(.6)
    check("L が切れていると、発表者ビューでも、ドラッグしても書けない", [st(pres)['ink'], st(aud)['ink']], [0, 0])
    # --- 発表者ビュー: スライドの上のクリックで進める（左: 次、右: 前）
    key(pres, 'c'); key(pres, 'c'); key(pres, 'c'); key(pres, 'c'); time.sleep(.4)
    i0 = st(pres)['i']
    pres.evaluate_js("document.querySelector('#presenter .cur-pane .inner').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))"); time.sleep(.8)
    check("発表者ビューの「いまのスライド」を左クリックすると、次へ進む（聴衆の画面も）", [st(pres)['i'], st(aud)['i']], [i0 + 1, i0 + 1])
    mouse(pres, '#presenter .cur-pane .inner', 'contextmenu', 0.5, 0.5, 2, 2); time.sleep(.8)
    check("右クリックで、前へ戻る（聴衆の画面も）", [st(pres)['i'], st(aud)['i']], [i0, i0])
    pres.evaluate_js("document.querySelector('#presenter .next-pane .inner').dispatchEvent(new MouseEvent('click', {bubbles: true, button: 0}))"); time.sleep(.8)
    check("「次のスライド」を左クリックしても、次へ進む", [st(pres)['i'], st(aud)['i']], [i0 + 1, i0 + 1])
    pres.evaluate_js("document.getElementById('pprev').click()"); time.sleep(.8)
    key(pres, 'l'); time.sleep(.6)
    drag(pres, '#presenter .cur-pane .inner', 0.3, 0.3, 0.5, 0.4, click=True)
    check("発表者ビューで書いたあとのクリックでは、進まない（書き込みと区別される）", [st(pres)['i'], st(aud)['i'], st(pres)['ink']], [i0, i0, 1])
    key(pres, 'e'); time.sleep(.6)
    key(pres, 'l'); time.sleep(.6)
    key(pres, "r"); time.sleep(.8)
    check("発表者ビューで R を押すと、聴衆の画面の比率も変わる（16:10）", [st(pres)["ratio"], st(aud)["ratio"], st(aud)["W"]], ["16:10", "16:10", 1152])
    key(pres, "r"); key(pres, "r"); key(pres, "r"); time.sleep(.8)
    check("R を続けて押すと、4:3 → 画面に合わせる → 16:9 と進み、両方の画面が同じ", [st(pres)["ratio"], st(aud)["ratio"]], ["16:9", "16:9"])
    key(pres, "l"); time.sleep(.6)
    check("発表者ビューで L を押すと、聴衆の画面でもレーザーが入る", [st(pres)["laser"], st(aud)["laser"]], [True, True])
    mv = "(() => { const r = document.querySelector('#presenter .cur-pane .inner').getBoundingClientRect(); document.dispatchEvent(new MouseEvent('mousemove', {clientX: r.left + r.width * %s, clientY: r.top + r.height * %s, bubbles: true})); })()"
    exp = "(() => { const l = document.getElementById('laser'), sc = Math.min(innerWidth / 1280, innerHeight / 720); return [parseFloat(l.style.left) - ((innerWidth - 1280 * sc) / 2 + %s * 1280 * sc), parseFloat(l.style.top) - ((innerHeight - 720 * sc) / 2 + %s * 720 * sc), l.style.visibility]; })()"
    pres.evaluate_js(mv % ("0.5", "0.5")); time.sleep(.8)
    p = aud.evaluate_js(exp % ("0.5", "0.5"))
    check("手元のスライドの中央にマウスを置くと、聴衆の画面のスライドの中央に、レーザーの点が出る", [abs(p[0]) < 6, abs(p[1]) < 6, p[2]], [True, True, ""])
    pres.evaluate_js(mv % ("0.25", "0.75")); time.sleep(.8)
    p = aud.evaluate_js(exp % ("0.25", "0.75"))
    check("マウスの位置に、点が付いてくる（左から 1/4・上から 3/4）", [abs(p[0]) < 6, abs(p[1]) < 6], [True, True])
    pres.evaluate_js(mv % ("-0.2", "0.5")); time.sleep(.8)
    check("スライドの外にマウスを出すと、聴衆の画面の点は消える", aud.evaluate_js("document.getElementById('laser').style.visibility"), "hidden")
    key(pres, "z"); time.sleep(.6)
    check("発表者ビューで Z を押すと、聴衆の画面で部分拡大が入る", [st(pres)["zoom"], st(aud)["zoom"]], [True, True])
    check("部分拡大は、等倍から始まる（入れた直後は拡大されていない）", [aud.evaluate_js("Deck.state().zk"), pres.evaluate_js("Deck.state().zk")], [1, 1])
    pres.evaluate_js(mv % ("0.5", "0.5")); time.sleep(.6)
    for _ in range(10):
        pres.evaluate_js("document.dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true, cancelable: true}))")
    time.sleep(.6)
    mt = pres.evaluate_js("document.getElementById('pmodes').textContent")
    check("発表者ビューに、L・Z の入切と状態が、いつも表示される", ["L 入" in mt, "Z 入" in mt, "書き込み" in mt, "太さ" in mt, "赤" in mt, "ペン" in mt, "枠の縁" in mt], [True] * 7)
    check("ホイールで、等倍から 0.1 倍ずつ上がる（10 回で 2 倍）", aud.evaluate_js("Deck.state().zk"), 2)
    pres.evaluate_js("document.dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true, cancelable: true}))"); time.sleep(.8)
    check("発表者ビューのホイールで、聴衆の画面の拡大の倍率が変わる（2 → 2.25）", [aud.evaluate_js("Deck.state().zk"), aud.evaluate_js("document.getElementById('scaler').style.transform.includes('scale(')")], [2.25, True])
    wh = "document.dispatchEvent(new WheelEvent('wheel', {deltaY: %d, shiftKey: %s, bubbles: true, cancelable: true}))"
    pres.evaluate_js(wh % (100, 'false')); pres.evaluate_js(wh % (100, 'false')); time.sleep(.5)
    check("ホイールで小さくするとき、2 倍までは 0.1 倍刻み（2.25 → 2 → 1.9）", aud.evaluate_js("Deck.state().zk"), 1.9)
    key(pres, "l"); time.sleep(.6)                                                    # 拡大の枠のつかみは、L が切れているとき
    fr = "(() => { const f = document.getElementById('zframe'), r = document.querySelector('#presenter .cur-pane .inner').getBoundingClientRect(), b = f.getBoundingClientRect(); return [getComputedStyle(f).display, b.width / r.width, b.height / r.height, (b.left + b.width / 2 - r.left) / r.width, (b.top + b.height / 2 - r.top) / r.height]; })()"
    f0 = pres.evaluate_js(fr)
    check("発表者ビューに、拡大している範囲が、枠で出る（大きさは、スライドの 1/倍率。中心は、スライドの中央）", [f0[0], abs(f0[1] - 1 / 1.9) < 0.02, abs(f0[2] - 1 / 1.9) < 0.02, abs(f0[3] - 0.5) < 0.02, abs(f0[4] - 0.5) < 0.02], ['block', True, True, True, True])
    check("発表者ビューがあるときは、聴衆の画面に、地図を出さない", aud.evaluate_js("!document.getElementById('zmap') || getComputedStyle(document.getElementById('zmap')).display === 'none'"), True)
    sz = aud.evaluate_js("[innerWidth, innerHeight]")
    aud.resize(1200, 900); time.sleep(2.2)                                                # 聴衆の画面を、4:3 に近い形にする
    f1 = pres.evaluate_js(fr)
    check("聴衆の画面の窓がスライドと違う形（4:3 に近い）なら、発表者ビューの枠は、聴衆に映る範囲の形になる（幅は 1/倍率、高さは 4/3 倍）", [abs(f1[1] - 1 / 1.9) < 0.03, abs(f1[2] - min(1, 1.333 / 1.9)) < 0.04], [True, True])
    aud.resize(sz[0], sz[1]); time.sleep(2.2)
    tr0 = aud.evaluate_js("document.getElementById('scaler').style.transform")
    pres.evaluate_js(mv % ("0.9", "0.9")); time.sleep(.6)
    check("マウスを動かしただけでは、拡大の位置は動かない（追従しない）", [aud.evaluate_js("document.getElementById('scaler').style.transform"), pres.evaluate_js("Deck.state().zc")], [tr0, [0.5, 0.5]])
    pres.evaluate_js("document.querySelector('#presenter .cur-pane .inner').click()"); time.sleep(.5)
    check("拡大中にクリックしても、スライドは進まず、拡大の位置も変わらない", [st(aud)['i'] == st(pres)['i'], aud.evaluate_js("document.getElementById('scaler').style.transform")], [True, tr0])
    grab = "(() => { const f = document.getElementById('zframe').getBoundingClientRect(), r = document.querySelector('#presenter .cur-pane .inner').getBoundingClientRect(), g = (n, x, y) => document.dispatchEvent(new MouseEvent(n, {clientX: r.left + r.width * x, clientY: r.top + r.height * y, button: 0, buttons: n === 'mouseup' ? 0 : 1, bubbles: true})); const ex = (f.left - r.left) / r.width, ey = (f.top + f.height / 2 - r.top) / r.height; g('mousedown', ex, ey); g('mousemove', ex + %s, ey + %s); g('mouseup', ex + %s, ey + %s); })()"
    pres.evaluate_js(grab % (0.1, 0.1, 0.1, 0.1)); time.sleep(.7)
    zp, za = pres.evaluate_js("Deck.state().zc"), aud.evaluate_js("Deck.state().zc")
    check("枠の縁をつかんでドラッグすると、枠がその分だけ動き（中心 0.5 → 0.6・0.6）、聴衆の画面も同じ位置になる", [abs(zp[0] - 0.6) < 0.02, abs(zp[1] - 0.6) < 0.02, abs(za[0] - zp[0]) < 0.02, abs(za[1] - zp[1]) < 0.02], [True] * 4)
    pres.evaluate_js(mv % ("0.2", "0.2")); time.sleep(.5)
    check("枠を動かしたあと、マウスを動かしても、枠は動かない（解除で飛ぶことがない）", pres.evaluate_js("Deck.state().zc"), zp)
    pres.evaluate_js(grab % (-2, -2, -2, -2)); time.sleep(.7)
    zp = pres.evaluate_js("Deck.state().zc")
    va = pres.evaluate_js("Deck.state().va") or 1280 / 720                                 # 発表者ビューが知っている、聴衆の窓の縦横比
    fx, fy = (va / (1280 / 720), 1) if va >= 1280 / 720 else (1, (1280 / 720) / va)       # 倍率 1 のとき、窓に映るスライドの範囲（窓の形で、1 を超える）
    hx, hy = min(0.5, fx / (2 * 1.9)), min(0.5, fy / (2 * 1.9))
    ex = aud.evaluate_js("(() => { const r = document.getElementById('scaler').getBoundingClientRect(), sc = Math.min(innerWidth / 1280, innerHeight / 720); const tx = (innerWidth - 1280 * sc) / 2, ty = (innerHeight - 720 * sc) / 2; return [Math.min(Math.abs(r.left), Math.abs(r.left - tx)) < 2, Math.min(Math.abs(r.top), Math.abs(r.top - ty)) < 2]; })()")
    check("枠を左上の外まで動かすと、枠はスライドの角で止まり、聴衆の画面に、スライドの左上の縁と角がちょうど映る", [abs(zp[0] - hx) < 0.02, abs(zp[1] - hy) < 0.02, ex[0], ex[1]], [True, True, True, True])
    pres.evaluate_js(grab % (3, 3, 3, 3)); time.sleep(.7)
    zp = pres.evaluate_js("Deck.state().zc")
    check("右下の外まで動かすと、反対の角で止まる（0.5 を引いた残り）", [abs(zp[0] - (1 - hx)) < 0.02, abs(zp[1] - (1 - hy)) < 0.02], [True, True])
    pres.evaluate_js("document.dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true, cancelable: true}))"); pres.evaluate_js("document.dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true, cancelable: true}))"); time.sleep(.5)
    pres.evaluate_js("document.dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true, cancelable: true}))"); time.sleep(.5)
    pres.evaluate_js("(() => { for (let i = 0; i < 12; i++) document.dispatchEvent(new WheelEvent('wheel', {deltaY: 100, bubbles: true, cancelable: true})); })()"); time.sleep(.6)
    check("倍率を戻して等倍にすると、枠は消える", [pres.evaluate_js("Deck.state().zk"), pres.evaluate_js("getComputedStyle(document.getElementById('zframe')).display")], [1, 'none'])
    key(pres, "l"); time.sleep(.6)                                                    # L を入れ直す（次の確認が、L を切る）
    key(pres, "l"); time.sleep(.6)
    rp = "(() => { const r = document.querySelector('#presenter .cur-pane .inner').getBoundingClientRect(); const f = (n, x, y) => (n === 'mousemove' || n === 'mouseup' ? document : document.querySelector('#presenter .cur-pane .inner')).dispatchEvent(new MouseEvent(n, {clientX: r.left + r.width * x, clientY: r.top + r.height * y, button: 0, buttons: n === 'mouseup' ? 0 : 1, bubbles: true})); f('mousedown', %s, %s); f('mousemove', %s, %s); f('mouseup', %s, %s); })()"
    pres.evaluate_js(rp % (0.25, 0.25, 0.5, 0.45, 0.5, 0.45)); time.sleep(.8)
    zs = [aud.evaluate_js("Deck.state().zk"), aud.evaluate_js("Deck.state().zc"), st(aud)['i'] == st(pres)['i']]
    check("拡大中にドラッグすると、その範囲が拡大される（4 倍前後。枠の中心は、その範囲の中心）", [3 < zs[0] <= 5, abs(zs[1][0] - 0.375) < 0.03 and abs(zs[1][1] - 0.35) < 0.03, zs[2]], [True, True, True])
    ct = aud.evaluate_js("(() => { const s = document.getElementById('scaler').getBoundingClientRect(), v = [innerWidth / 2, innerHeight / 2]; return [(v[0] - s.left) / s.width, (v[1] - s.top) / s.height]; })()")
    check("拡大した範囲の中心が、窓の中心にくる（スライドの 0.375・0.35 付近）", [abs(ct[0] - 0.375) < 0.03, abs(ct[1] - 0.35) < 0.03], [True, True])
    # 聴衆の画面（2 つ目の画面）で直接囲んだり、ホイールを回したりしても、発表者ビューの枠が合う（双方向）
    aud.evaluate_js(drag1 % (0.1, 0.1, 0.3, 0.3, 0.3, 0.3)); time.sleep(.9)
    za, zp = aud.evaluate_js("Deck.state()"), pres.evaluate_js("Deck.state()")
    check("聴衆の画面で範囲を囲むと、発表者ビューの枠も、同じ位置・倍率になる", [abs(za['zc'][0] - zp['zc'][0]) < 0.02, abs(za['zc'][1] - zp['zc'][1]) < 0.02, abs(za['zk'] - zp['zk']) < 0.02, pres.evaluate_js("getComputedStyle(document.getElementById('zframe')).display")], [True, True, True, 'block'])
    aud.evaluate_js("document.dispatchEvent(new WheelEvent('wheel', {deltaY: -100, bubbles: true, cancelable: true}))"); time.sleep(.8)
    check("聴衆の画面でホイールを回すと、発表者ビューの倍率も変わる", aud.evaluate_js("Deck.state().zk"), pres.evaluate_js("Deck.state().zk"))
    key(pres, "l"); time.sleep(.6)
    zk0, ink0 = aud.evaluate_js("Deck.state().zk"), st(pres)['inkAll']
    pres.evaluate_js(rp % (0.1, 0.1, 0.3, 0.3, 0.3, 0.3)); time.sleep(.8)
    check("L が入っていれば、Z を入れていても、ドラッグは書き込みになる（拡大の倍率は変わらない）", [st(pres)['inkAll'] > ink0, aud.evaluate_js("Deck.state().zk") == zk0], [True, True])
    key(pres, "z"); key(pres, "l"); time.sleep(.8)
    check("もう一度 Z・L で、聴衆の画面の拡大とレーザーが切れる", [st(aud)["zoom"], st(aud)["laser"], st(pres)["laser"]], [False, False, False])
    check("発表者ビューは、ノートと次のスライドを出す",
          pres.evaluate_js("[document.querySelector('#presenter .notes').textContent.includes('時間は 5 分'), document.querySelectorAll('#presenter .inner').length]"), [True, 2])
    pres.evaluate_js("document.getElementById('pnext').click()"); time.sleep(1)
    check("発表者ビューで次へ → 聴衆の画面も進む", [st(aud)['i'], st(pres)['i']], [1, 1])
    check("発表者ビューのノートが、次のスライドのものに変わる", pres.evaluate_js("document.querySelector('#presenter .notes').textContent.includes('議題を読み上げる')"), True)
    key(aud, 'ArrowRight'); time.sleep(.8)
    check("聴衆の画面で次へ → 発表者ビューも進む", [st(aud)['i'], st(pres)['i']], [2, 2])
    key(aud, 'b'); time.sleep(.8)
    check("聴衆の画面を暗転 → 発表者ビューにも反映される", st(pres)['black'], 'black')
    check("暗転しても、発表者ビューは、暗くならない（膜がかからない）", pres.evaluate_js("getComputedStyle(document.getElementById('screen')).display"), 'none')
    check("暗転中は、発表者ビューのボタンが「暗転を解除」になる", pres.evaluate_js("document.getElementById('pblack').textContent"), '暗転を解除')
    pres.evaluate_js("document.getElementById('pnext').click()"); time.sleep(.8)
    check("暗転中でも、発表者ビューで操作できる（次へ → 聴衆の位置も進む）", [st(pres)['i'], st(aud)['i']], [3, 3])
    pres.evaluate_js("document.getElementById('pprev').click()"); time.sleep(.6)
    pres.evaluate_js("document.getElementById('pblack').click()"); time.sleep(.8)
    check("発表者ビューから暗転を戻せる", st(aud)['black'], '')
    check("発表者ビューは、収まらないスライドを知らせる", pres.evaluate_js("document.getElementById('pwarn').textContent"), '収まらないスライド: 6')
    check("経過時間は、発表を始めたときから動いている（2 枚目に進む前から）", pres.evaluate_js("document.getElementById('pelapsed').textContent") != '00:00', True)
    check("経過時間の起点は、2 つのウィンドウで同じ", [type(st(aud)['t0']).__name__ in ('int', 'float'), st(aud)['t0'] == st(pres)['t0']], [True, True])
    pres.evaluate_js("document.getElementById('ptimer').click()"); time.sleep(.5)
    check("「タイマーを戻す」で、00:00 に戻る", pres.evaluate_js("document.getElementById('pelapsed').textContent"), '00:00')
    aud.destroy(); time.sleep(1.5)
    check("片方を閉じると、もう片方も閉じる", list(api._deck._windows), [])
    # --- 復元: 異常終了を模して（正常に終わった印の無い自動保存を置いて）、次の発表で復元する
    chk_clean = api.deck_autosave_check({'shot_dir': tmp, 'shot_base': 'deck', 'n': 7})
    check("正常に終えたあとも、短い間は残る（うっかり閉じたときのため）。「正常に終えた」印が付く", [chk_clean.get('found'), chk_clean.get('clean')], [True, True]) if os.path.exists(apath) else check("（書き込みを全部消したので、自動保存は残らない）", os.path.exists(apath), False)
    with open(apath, 'w', encoding='utf-8') as f:
        f.write(auto_text)
    chk = api.deck_autosave_check({'shot_dir': tmp, 'shot_base': 'deck', 'n': 7})
    check("異常終了を模した自動保存が、見つかる（線・吹き出しの数と、正常に終わっていないこと）", [chk['found'], chk['strokes'] >= 1, chk['notes'], chk['clean']], [True, True, 1, False])
    r = api.deck_open(html, {'screen': 0, 'presenter': True, 'fullscreen': False, 'title': '試験', 'shot_dir': tmp, 'shot_base': 'deck', 'restore': True})
    wsr = api._deck._windows
    wait("!!(window.Deck && window.Deck.state)", 25, wsr['audience']); wait("!!(window.Deck && window.Deck.state)", 25, wsr['presenter'])
    okr = wait("document.querySelectorAll('.memo').length === 1", 25, wsr['audience']) and wait("document.querySelectorAll('.memo').length === 1", 25, wsr['presenter'])
    ink_a = wsr['audience'].evaluate_js("document.getElementById('ink').querySelectorAll('polyline, line, circle').length")
    ink_p = wsr['presenter'].evaluate_js("document.querySelector('svg.ink').querySelectorAll('polyline, line, circle').length")
    check("復元すると、吹き出しと線が、両方の画面に戻る", [r['error'], okr, ink_a >= 1, ink_p >= 1, memos(wsr['audience'])[0]['text'] == json.loads(auto_text)['notes'][0]['t']], [None, True, True, True, True])
    check("復元の知らせが出る", wait("document.getElementById('toast').textContent.includes('復元しました')", 5, wsr['audience']), True)
    key(wsr['audience'], 't'); time.sleep(.6)
    ids = [m['id'] for m in memos(wsr['audience'])]
    check("復元したあとに作った吹き出しは、復元したものと名前（ID）が重ならない", [len(ids), len(set(ids))], [2, 2])
    api._deck.close(); time.sleep(1)
    with open(apath, 'w', encoding='utf-8') as f:
        f.write(auto_text)
    r = api.deck_open(html, {'screen': 0, 'presenter': False, 'fullscreen': False, 'title': '試験', 'shot_dir': tmp, 'shot_base': 'deck', 'restore': False})
    wait("!!(window.Deck && window.Deck.state)", 25, api._deck._windows['audience']); time.sleep(1)
    check("復元しないで始めると、前回の自動保存は捨てられ、書き込みは空で始まる", [os.path.exists(apath), api._deck._windows['audience'].evaluate_js("document.querySelectorAll('.memo').length")], [False, 0])
    api._deck.close(); time.sleep(1)
    if os.path.exists(apath):
        os.remove(apath)                                   # 試験で作った自動保存を、利用者の設定フォルダーに残さない

    # --- 発表者ビューを、あとから開く（O）
    r = api.deck_open(html, {'screen': 0, 'presenter': False, 'fullscreen': False, 'title': '試験'})
    check("発表者ビューなしで始める", r['windows'], ['audience'])
    wait("!!(window.Deck && window.Deck.state)", 25, api._deck._windows['audience'])
    api._deck.open_presenter(); time.sleep(.5)
    check("あとから、発表者ビューが開く", sorted(api._deck._windows), ['audience', 'presenter'])
    api._deck.close(); time.sleep(1)
    check("閉じると、すべて閉じる", list(api._deck._windows), [])

    # --- 大きな画像（貼り付けた画像は、base64 で文書に入る）を含む、約 3MB の画面。文字列のまま渡すと、WebView2 の上限（約 2MB）で、
    #     ページが読み込まれず、真っ黒なまま Esc も効かなかった。ファイルとして渡して、読み込めること
    big = html.replace('</body>', '<!--' + 'x' * 3_000_000 + '--></body>')
    check("試験用の画面が、2MB を超えている", len(big) > 2_500_000, True)
    rb = api.deck_open(big, {'screen': 0, 'presenter': True, 'fullscreen': False, 'title': '大きい'})
    wsb = api._deck._windows
    okb = wait("!!(window.Deck && window.Deck.state)", 25, wsb['audience']) and wait("!!(window.Deck && window.Deck.state)", 25, wsb['presenter'])
    check("2MB を超える画面でも、聴衆の画面と発表者ビューが動き出す", [rb['error'], okb], [None, True])
    tmpdir = api._deck._tmpdir
    check("画面は、一時フォルダーのファイルとして置かれている", [bool(tmpdir) and os.path.isdir(tmpdir)], [True])
    key(wsb['audience'], 'Escape'); time.sleep(1.5)
    check("Esc で閉じ、一時フォルダーも片づく", [list(api._deck._windows), not os.path.exists(tmpdir)], [[], True])
    rpb = api.deck_export_pdf(big, 'slides', os.path.join(tmp, 'big.pdf'))
    check("2MB を超える画面でも、PDF にできる", [rpb['error'], rpb['pages']], [None, 7])
    import deck as _deckmod
    _old_timeout = _deckmod.LOAD_TIMEOUT
    _deckmod.LOAD_TIMEOUT = 3
    api._deck.take_error()
    _orig_take, seen = api._deck.take_error, []              # 本体の画面が、知らせを取りに来る（その知らせを、横取りせずに記録する）
    api._deck.take_error = lambda: (lambda e: (seen.append(e) if e else None, e)[1])(_orig_take())
    api.deck_open('<html><body>"__DECK_ROLE__"</body></html>', {'screen': 0, 'presenter': False, 'fullscreen': False, 'title': '動かない'})
    time.sleep(7)
    api._deck.take_error = _orig_take
    check("動き出さない画面は、時間内に閉じ、知らせを返す（閉じられない真っ黒な窓を残さない）", [list(api._deck._windows), len(seen) == 1 and '読み込めませんでした' in seen[0]], [[], True])
    _deckmod.LOAD_TIMEOUT = _old_timeout

    # --- 発表者ビューの無い 1 画面の発表（聴衆の画面だけ。実際の 1 画面の発表と同じ経路）: 右下に、拡大の地図が出る
    r1 = api.deck_open(html, {'screen': 0, 'presenter': False, 'fullscreen': False, 'title': '1画面'})
    check("1 画面の発表を始める（聴衆の画面だけ）", [r1['error'], r1['windows']], [None, ['audience']])
    a1 = api._deck._windows['audience']
    wait("!!(window.Deck && window.Deck.state)", 25, a1); time.sleep(1.5)                  # 発表者ビューが無いことを、Python に聞くまで待つ
    key(a1, 'z'); time.sleep(.3)
    a1.evaluate_js(drag1 % (0.1, 0.1, 0.35, 0.35, 0.35, 0.35)); time.sleep(.5)
    a1.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: innerWidth / 2, clientY: innerHeight / 2, bubbles: true}))"); time.sleep(.6)
    z0 = a1.evaluate_js("Deck.state()")
    check("1 画面の聴衆の画面で、範囲を囲んで拡大すると、右下に地図が出る", [z0['role'], z0['zk'] > 2, a1.evaluate_js("[getComputedStyle(document.getElementById('zmap')).display, document.getElementById('zmapf').offsetWidth > 0]")], ['audience', True, ['block', True]])
    tr0 = a1.evaluate_js("document.getElementById('scaler').style.transform")
    a1.evaluate_js(mapg % (z0['zc'][0], z0['zc'][1], 0.7, 0.6, 0.7, 0.6)); time.sleep(.5)
    z1 = a1.evaluate_js("Deck.state()")
    check("1 画面の聴衆の画面で、地図の枠をつかんで動かすと、拡大の位置が動く", [abs(z1['zc'][0] - 0.7) < 0.03, abs(z1['zc'][1] - 0.6) < 0.03, a1.evaluate_js("document.getElementById('scaler').style.transform") != tr0], [True, True, True])
    a1.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: 5, clientY: 5, bubbles: True}))".replace('True', 'true')); time.sleep(.4)
    check("マウスを動かしても、拡大の位置は動かない", a1.evaluate_js("Deck.state().zc"), z1['zc'])
    a1.evaluate_js("document.getElementById('zmap').dispatchEvent(new MouseEvent('mouseenter'))"); time.sleep(5.6)
    check("マウスが地図の上にある間は、止まっても、地図は消えない", a1.evaluate_js("getComputedStyle(document.getElementById('zmap')).display"), 'block')
    a1.evaluate_js("document.getElementById('zmap').dispatchEvent(new MouseEvent('mouseleave'))"); time.sleep(5.6)
    check("マウスが地図の外で 5 秒止まると、地図は消える", a1.evaluate_js("getComputedStyle(document.getElementById('zmap')).display"), 'none')
    a1.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: innerWidth / 2, clientY: innerHeight / 2, bubbles: true}))"); time.sleep(.6)
    check("マウスを動かすと、地図がまた出る", a1.evaluate_js("getComputedStyle(document.getElementById('zmap')).display"), 'block')
    # 窓の形が、スライド（16:9）と違う（4:3 に近い）とき: 囲んだ範囲が、画面いっぱいに映り、地図の枠を動かせる
    a1.resize(1200, 900); time.sleep(1.5)
    key(a1, 'z'); key(a1, 'z'); time.sleep(.4)                                             # 等倍へ戻す
    geo = "(() => { const r = document.getElementById('scaler').getBoundingClientRect(); return [r.left, r.top, r.width, r.height, innerWidth, innerHeight]; })()"
    R0 = a1.evaluate_js(geo)
    a1.evaluate_js(drag1 % (0.3, 0.3, 0.6, 0.55, 0.6, 0.55)); time.sleep(.6)
    R1 = a1.evaluate_js(geo)
    iw, ih = R0[4], R0[5]
    pt = lambda fx, fy: (R1[0] + ((iw * fx - R0[0]) / R0[2]) * R1[2], R1[1] + ((ih * fy - R0[1]) / R0[3]) * R1[3])
    (x1, y1), (x2, y2) = pt(0.3, 0.3), pt(0.6, 0.55)
    check("窓がスライドと違う形でも、囲んだ範囲が、画面からはみ出さず、画面いっぱいに映る", [x1 >= -3, y1 >= -3, x2 <= iw + 3, y2 <= ih + 3, (x2 - x1) >= iw * 0.97 or (y2 - y1) >= ih * 0.97], [True] * 5)
    print('    囲んだ範囲が映る位置', [round(x1), round(y1), round(x2), round(y2)], '窓', iw, ih, flush=True)
    a1.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: innerWidth / 2, clientY: innerHeight / 2, bubbles: true}))"); time.sleep(.6)
    z0 = a1.evaluate_js("Deck.state()")
    a1.evaluate_js(mapg % (z0['zc'][0], z0['zc'][1], 0.8, 0.5, 0.8, 0.5)); time.sleep(.5)
    z1 = a1.evaluate_js("Deck.state().zc")
    check("窓がスライドと違う形でも、地図の枠を、つかんで横に動かせる（中心が 0.8 へ）", abs(z1[0] - 0.8) < 0.03, True)
    api._deck.close(); time.sleep(1)
    check("1 画面の発表を閉じる", list(api._deck._windows), [])

    # --- 設定で、発表者ビューがあるときも、聴衆の画面に、拡大の地図を出す
    html_z, _ = build(zmap=True)
    rz = api.deck_open(html_z, {'screen': 0, 'presenter': True, 'fullscreen': False, 'title': '地図つき'})
    check("地図の設定を付けて、聴衆と発表者ビューの 2 つで発表を始める", [rz['error'], rz['windows']], [None, ['audience', 'presenter']])
    wz = api._deck._windows
    wait("!!(window.Deck && window.Deck.state)", 25, wz['audience']); wait("!!(window.Deck && window.Deck.state)", 25, wz['presenter']); time.sleep(1.8)
    az, pz = wz['audience'], wz['presenter']
    key(az, 'z'); time.sleep(.3)
    az.evaluate_js(drag1 % (0.1, 0.1, 0.35, 0.35, 0.35, 0.35)); time.sleep(.6)
    az.evaluate_js("document.dispatchEvent(new MouseEvent('mousemove', {clientX: innerWidth / 2, clientY: innerHeight / 2, bubbles: true}))"); time.sleep(.8)
    check("発表者ビューがあっても、設定すれば、聴衆の画面に地図が出る（発表者ビューにも枠が出る）", [az.evaluate_js("getComputedStyle(document.getElementById('zmap')).display"), pz.evaluate_js("getComputedStyle(document.getElementById('zframe')).display")], ['block', 'block'])
    zq = az.evaluate_js("Deck.state().zc")
    az.evaluate_js(mapg % (zq[0], zq[1], 0.7, 0.6, 0.7, 0.6)); time.sleep(.8)
    za2, zp2 = az.evaluate_js("Deck.state().zc"), pz.evaluate_js("Deck.state().zc")
    check("聴衆の画面の地図の枠をつかんで動かすと、拡大の位置が動き、発表者ビューの枠も同じ位置になる", [abs(za2[0] - 0.7) < 0.03, abs(za2[1] - 0.6) < 0.03, abs(za2[0] - zp2[0]) < 0.02, abs(za2[1] - zp2[1]) < 0.02], [True] * 4)
    api._deck.close(); time.sleep(1)
    check("地図つきの発表を閉じる", list(api._deck._windows), [])

    # --- PDF
    out_slides, out_hand = os.path.join(tmp, 's.pdf'), os.path.join(tmp, 'h.pdf')
    rs = api.deck_export_pdf(html, 'slides', out_slides)
    check("スライドの PDF（7 ページ）", [rs['error'], rs['pages']], [None, 7])
    data = open(out_slides, 'rb').read()
    box = re.findall(rb'/MediaBox\s*\[([^\]]+)\]', data)[0].split()
    check("スライドの PDF: ページの大きさが 16:9（960×540pt）", [round(float(box[2])), round(float(box[3]))], [960, 540])
    rh = api.deck_export_pdf(html, 'handout', out_hand)
    check("配布資料の PDF（7 ページ）", [rh['error'], rh['pages']], [None, 7])
    box = re.findall(rb'/MediaBox\s*\[([^\]]+)\]', open(out_hand, 'rb').read())[0].split()
    check("配布資料の PDF: A4 縦（595×842pt）", [round(float(box[2])), round(float(box[3]))], [595, 842])
    check("PDF にできない内容は、エラーで返す（例外にしない）", bool(api.deck_export_pdf('<html></html>', 'slides', os.path.join(tmp, 'x.pdf'))['error']), True)

    # --- 発表の操作: ダイアログ（部分は、ask を差し替えて動かす）
    js("window.__asked = []; window._ask0 = ask; ask = async (t, x, b, extra) => { window.__asked.push(t); window.__form = extra ? extra.innerText : ''; return 0; }; const o = api.deck_open; api.deck_open = (h, op) => o.call(api, h, Object.assign({}, op, {fullscreen: false})); null")
    js("startPresentation()")
    check("「発表」のダイアログが開き、発表を始めると、ウィンドウが開く", wait("window.__asked.length >= 1", 20) and wait("true"), True)
    time.sleep(3)
    check("ダイアログの項目（画面・テーマ・比率・開始・発表者ビュー）", all(t in js("window.__form") for t in ('発表を出す画面', 'デザイン（テーマ）', '画面の比率', '開始', '発表者ビュー', 'レーザーポインターの大きさ')), True)
    check("開いたウィンドウに、スライドが入っている", bool(api._deck._windows) and wait("!!(window.Deck && window.Deck.state)", 20, api._deck._windows['audience']), True)
    check("選んだ設定が、次回の既定として保存される", sorted(api.get_prefs().get('deck', {}).keys()), ['laser', 'presenter', 'ratio', 'screen', 'theme', 'zmap'])
    check("発表中は、「発表」ボタンが押せなくなる", wait("document.getElementById('bDeck').disabled === true", 10), True)
    api._deck.close()
    check("発表を終えると、「発表」ボタンがまた押せる", wait("document.getElementById('bDeck').disabled === false", 10), True)
    time.sleep(1)

    print("RESULT", sum(results), "/", len(results), flush=True)
    api._dirty = False
    api._closing = True
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
