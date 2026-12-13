"""発表（スライドショー）のスクリーンショットを作る（書き込み・吹き出し・復元の確認・発表者ビュー）。

    .venv\\Scripts\\python tools\\make_deck_screenshots.py

実際のアプリの画面を動かして撮る（WebView2 の CapturePreviewAsync）。
- 設定の置き場所は一時フォルダー（利用者の設定は書き換えない）。
- 見本のフォルダーは、空きドライブ文字（subst）に見せる（自分のフォルダー名が写らない）。
- docs/images/<アプリ>-restore.png（復元の確認）・-memo.png（聴衆の画面）・-presenter.png（発表者ビュー）を書く。
- 発表の聴衆の画面は全画面で開く。撮り終えるまで、画面が隠れる。
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
os.environ['APPDATA'] = tempfile.mkdtemp(prefix='md_appdata_')
import webview
if os.path.exists('mdviewer.py'):
    import mdviewer as appmod
    APP, OPEN = 'MarkdownViewer', 'openFile'
else:
    import mdeditor as appmod
    APP, OPEN = 'MarkdownEditor', 'openPath'
import printing

OUT = os.path.join(ROOT, 'docs', 'images')
tmp = tempfile.mkdtemp()
letter = next(chr(c) for c in range(ord('Z'), ord('D'), -1) if not os.path.exists(chr(c) + ':\\'))
subprocess.run(['subst', letter + ':', tmp], check=True)
DOC = letter + ':\\第4回理事会.md'
open(os.path.join(tmp, '第4回理事会.md'), 'w', encoding='utf-8').write("""# 第25期 第4回 理事会

<!-- _class: lead -->

マンション管理組合

<!-- note: 開会のあいさつ。出席は 9 名。 -->

---

## 議題

- 自家発電設備の燃料補充
- 漏水調査の見積比較
- 自転車置き場の整理
- その他

<!-- note: 議題を読み上げる -->

---

## 見積の比較

| 業者 | 金額 |
| --- | ---: |
| A 社 | 27万8300円 |
| B 社 | 16万1300円 |
| C 社 | 21万5000円 |
""")

api = appmod.Api(None)
html = appmod.build_html()
w = webview.create_window('t', html=html, js_api=api, width=1400, height=860, x=20, y=20)
api._window = w


def js(code, win=None):
    return (win or w).evaluate_js(code)


def wait(code, timeout=30, win=None):
    t = time.time()
    while time.time() - t < timeout:
        try:
            if js(code, win):
                return True
        except Exception:
            pass
        time.sleep(.25)
    return False


def save(win, name):
    data = printing.capture_png(win)
    path = os.path.join(OUT, '%s-%s.png' % (APP, name))
    open(path, 'wb').write(data)
    print('%s: %d KB' % (path, len(data) // 1024), flush=True)


def click_button(label):
    js("[...document.querySelectorAll('#dBtns button')].find(b => b.textContent.includes(%s)).click()" % json.dumps(label))


def drive():
    try:
        _drive()
    except BaseException:
        import traceback
        traceback.print_exc()
        os._exit(1)


def _drive():
    time.sleep(8)
    js("%s(%s)" % (OPEN, json.dumps(DOC)))
    js("loadFolder(%s%s)" % (json.dumps(letter + ':\\'), ', true' if OPEN == 'openFile' else ''))
    time.sleep(1)
    assert wait("document.querySelectorAll('%s h2, %s h1').length >= 1" % (('#content',) * 2 if OPEN == 'openFile' else ('#preview',) * 2)), '文書が開かない'
    time.sleep(1)
    # 1 回目の発表: 吹き出しと線を、自動保存の形で用意する（前回、異常終了した発表、という状況）
    js("window.__go = 0; null")
    # 発表の画面を一度開いて、スライドの上の位置（箇条書きの 2 つ目）を測る
    js("startPresentation()")
    assert wait("document.getElementById('veil').classList.contains('show')"), '発表のダイアログが出ない'
    js("(document.getElementById('dkPresenter') || {}).checked = true")
    click_button('発表を始める')
    assert wait("!!document.getElementById('bDeck') && document.getElementById('bDeck').disabled === true", 40), '発表が始まらない'
    assert wait("!!(window.Deck && window.Deck.state)", 40, api._deck._windows['audience']), '聴衆の画面が動かない'
    aud = api._deck._windows['audience']
    time.sleep(1.5)
    js("Deck.goto(1)", aud)
    time.sleep(.8)
    rect = json.loads(js("""(() => { const sl = document.querySelectorAll('.slide')[1], r = sl.getBoundingClientRect(), rg = document.createRange(); rg.selectNodeContents(sl.querySelectorAll('li')[1]); const li = rg.getBoundingClientRect();
        return JSON.stringify({ x0: (li.left - r.left) / r.width, x1: (li.right - r.left) / r.width, y0: (li.top - r.top) / r.height, y1: (li.bottom - r.top) / r.height, ratio: r.width / r.height }); })()""", aud))
    api._deck.close()
    assert wait("document.getElementById('bDeck').disabled === false", 20), '発表が終わらない'
    time.sleep(1)
    # 自動保存の内容: 2 つ目の項目に蛍光ペン、赤い丸、吹き出し 2 つ
    y = (rect['y0'] + rect['y1']) / 2
    xs = [rect['x0'] - 0.01, rect['x1'] + 0.012]
    tipx, tipy = xs[1], y
    snap = {'v': 1, 'saved': time.time(), 'clean': False, 'slides': 3,
            'strokes': [
                {'s': 1, 'id': 'a1', 't': 'marker', 'c': '#f2c200', 'w': 22.0, 'p': [[xs[0], y], [xs[1], y]]},
                {'s': 1, 'id': 'a2', 't': 'pen', 'c': '#e5302a', 'w': 5.0, 'p': [[xs[0] - .004, y - .035], [xs[1] + .004, y - .035], [xs[1] + .004, y + .035], [xs[0] - .004, y + .035], [xs[0] - .004, y - .035]]},
            ],
            'notes': [
                {'s': 1, 'id': 'an1', 'x': 0.42, 'y': 0.42, 'w': 0.34, 'h': 0.2, 'c': 0, 'd': 't', 'q': [tipx - 0.42, tipy - 0.42], 'f': 30, 't': '3 社の見積を比べる。27万8300円が最安ではない点に注意'},
                {'s': 1, 'id': 'an2', 'x': 0.42, 'y': 0.70, 'w': 0.34, 'h': 0.16, 'c': 1, 'd': 'b', 'q': [0.17, 0.18], 'f': 26, 't': '質問があれば、ここで受ける'},
            ]}
    path = api._deck.autosave_path({'shot_dir': letter + ':', 'shot_base': '第4回理事会'})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(snap, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    # 2 回目: 復元の確認 → 復元して始める
    w.resize(1400, 860)
    time.sleep(.5)
    js("startPresentation()")
    assert wait("document.getElementById('veil').classList.contains('show')"), '発表のダイアログが出ない（2 回目）'
    js("(document.getElementById('dkPresenter') || {}).checked = true")
    click_button('発表を始める')
    assert wait("document.getElementById('dTitle').textContent.includes('復元')", 30), '復元の確認が出ない'
    time.sleep(.6)
    save(w, 'restore')
    click_button('復元して始める')
    t0 = time.time()
    while 'audience' not in api._deck._windows and time.time() - t0 < 30:
        time.sleep(.3)
    assert wait("!!(window.Deck && window.Deck.state)", 40, api._deck._windows['audience']), '聴衆の画面が動かない（2 回目）'
    aud = api._deck._windows['audience']
    pres = api._deck._windows.get('presenter')
    assert pres is not None and wait("!!(window.Deck && window.Deck.state)", 40, pres), '発表者ビューが動かない'
    js("Deck.goto(1)", aud)
    assert wait("document.querySelectorAll('.memo').length === 2", 30, aud), '吹き出しが復元されない'
    time.sleep(1.2)
    js("document.querySelectorAll('.memo.sel').forEach(m => m.classList.remove('sel')); null", aud)
    time.sleep(5.5)                                   # 「復元しました」の通知が消えるまで待つ
    save(aud, 'memo')
    wait("document.querySelectorAll('.memo').length === 2", 10, pres)
    time.sleep(.8)
    save(pres, 'presenter')
    api._deck.close()
    time.sleep(1.5)
    try:
        os.remove(path)
    except OSError:
        pass
    subprocess.run(['subst', letter + ':', '/d'])
    api._dirty = False
    api._closing = True
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
