"""「ⓘ ライセンス」ボタンで、第三者のライセンス文が読めることを、実際の画面で確かめる。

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
    check("初めは、ライセンスの画面が隠れている", js("document.getElementById('licveil').hidden"), True)
    js("document.getElementById('btnLic').click(); null")
    ok = wait("document.getElementById('licText').textContent.length > 1000")
    check("ボタンを押すと、画面が開き、ライセンス文が入る", [ok, js("document.getElementById('licveil').hidden")], [True, False])
    vis = js("(function(){const d = document.getElementById('licdlg'); const r = d.getBoundingClientRect(); return [r.width > 300 && r.height > 300, d.getAttribute('aria-label')];})()")
    check("実際に画面に出ていて、第三者のライセンスの画面である（ほかの画面ではない）", vis, [True, '第三者のライセンス'])
    txt = js("document.getElementById('licText').textContent")
    check("elkjs の EPL-2.0 の注記が読める", [('elkjs' in txt), ('Eclipse Public License' in txt)], [True, True])
    check("details・summary のタグは、見えない", ('<details>' in txt) or ('<summary>' in txt), False)
    js("document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true})); null")
    time.sleep(.3)
    check("Esc で閉じる", js("document.getElementById('licveil').hidden"), True)
    js("document.getElementById('btnLic').click(); null")
    time.sleep(.5)
    js("document.getElementById('licClose').click(); null")
    check("「閉じる」で閉じる", js("document.getElementById('licveil').hidden"), True)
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
