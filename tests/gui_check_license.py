"""「ⓘ」ボタンの「このアプリについて」で、バージョンと第三者のライセンス文が読めることを、実際の画面で確かめる。

    .venv\Scripts\python tests\gui_check_license.py
"""
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, '.')
sys.path.insert(0, 'tests')
os.environ['APPDATA'] = tempfile.mkdtemp(prefix='md_appdata_')
import webview
import mdeditor
import gui_nodialog  # noqa: F401  OS のダイアログを出さない

api = mdeditor.Api(None)
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1200, height=800, x=20, y=20)
api._window = w
results = []


def js(code):
    return w.evaluate_js(code)


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)


def wait(code, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        try:
            if js(code):
                return True
        except Exception:
            pass
        time.sleep(.2)
    return False


def drive():
    time.sleep(6)
    g = lambda i: "document.getElementById('%s')" % i
    check("初めは、画面が隠れている", js(g('licveil') + ".hidden"), True)
    pos = js("(function(){const b = %s.getBoundingClientRect(), t = document.getElementById('toolbar').getBoundingClientRect(); const rights = [...document.querySelectorAll('#toolbar button')].map(x => x.getBoundingClientRect().right); return [t.right - b.right < 24, Math.max(...rights) <= b.right + 1];})()" % g('btnLic'))
    check("このアプリについてのボタンは、ツールバーの一番右に寄っている", pos, [True, True])
    js(g('btnLic') + ".click(); null")
    time.sleep(.5)
    vis = js("(function(){const d = %s; const r = d.getBoundingClientRect(); return [r.width > 300 && r.height > 100, d.getAttribute('aria-label')];})()" % g('licdlg'))
    check("実際に画面に出ていて、「このアプリについて」の画面である", vis, [True, 'このアプリについて'])
    txt = js(g('licdlg') + ".textContent")
    check("バージョン・ライセンス・著作権が出ている", [('バージョン ' + mdeditor.APP_VERSION) in txt, 'MIT License' in txt, 'Copyright' in txt], [True, True, True])
    js("window.__opened = []; api.open_external = u => { window.__opened.push(u); }; null")
    js("document.querySelectorAll('#licdlg a.ext')[0].click(); document.querySelectorAll('#licdlg a.ext')[1].click(); null")
    time.sleep(.3)
    check("公開場所と最新版のリンクを押すと、既定のブラウザーで開く依頼が出る", js("window.__opened"), ['https://github.com/prismpepe/handy-markdown-editor', 'https://github.com/prismpepe/handy-markdown-editor/releases/latest'])
    check("初めは、第三者のライセンス文は出ていない", js(g('licText') + ".hidden"), True)
    js(g('licThird') + ".click(); null")
    ok = wait(g('licText') + ".textContent.length > 1000")
    t = js(g('licText') + ".textContent")
    check("「第三者のライセンスを見る」で、文が出る（elkjs の EPL-2.0 を含む）", [ok, js(g('licText') + ".hidden"), 'elkjs' in t, 'Eclipse Public License' in t], [True, False, True, True])
    check("details・summary のタグは、見えない", ('<details>' in t) or ('<summary>' in t), False)
    js(g('licThird') + ".click(); null")
    check("もう一度押すと、隠れる", js(g('licText') + ".hidden"), True)
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); null")
    time.sleep(.3)
    check("Esc で閉じる", js(g('licveil') + ".hidden"), True)
    js(g('btnLic') + ".click(); null")
    time.sleep(.4)
    js(g('licClose') + ".click(); null")
    check("「閉じる」で閉じる", js(g('licveil') + ".hidden"), True)
    print("RESULT", sum(results), "/", len(results), flush=True)
    api._dirty = False
    api._closing = True
    os._exit(0)


def watchdog():
    time.sleep(120)
    print('NG 時間切れ', flush=True)
    os._exit(1)


threading.Thread(target=drive, daemon=True).start()
threading.Thread(target=watchdog, daemon=True).start()
webview.start()
