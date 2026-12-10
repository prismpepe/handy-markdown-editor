"""Vega-Lite の小分割・格子の図の幅のヒント（usermeta.fluidPanels）を、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_vegapanels.py

バイオリン図・リッジライン・散布図行列は、1 枚の幅を枠の幅から決めて、枠いっぱいに広げる。設定の置き場所は一時フォルダーへ向ける。
"""
import json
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
import gui_nodialog  # noqa: F401  OS のダイアログを出さない（キー入力を奪うため）

APP_OPEN = 'openPath'
BODY = '#preview'
tmp = tempfile.mkdtemp()

SPECS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vega_panels_specs.json'), encoding='utf-8'))
DOC = os.path.join(tmp, 'panels.md')
fence = lambda spec: "```vega-lite\n" + json.dumps(spec, ensure_ascii=False) + "\n```\n"
open(DOC, 'w', encoding='utf-8').write("# 小分割\n\n" + "\n".join(fence(SPECS[k]) for k in ('violin', 'ridge', 'splom')) + "\n")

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


def wait(code, timeout=40):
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
    time.sleep(8)
    js("cm.markClean(); doc.metaDirty = false; null")
    js("%s(%s)" % (APP_OPEN, json.dumps(DOC)))
    wait("document.querySelectorAll('%s .diagram > .vega-embed, %s .diagram svg').length >= 3" % (BODY, BODY), 60)
    time.sleep(1.5)
    info = json.loads(js("JSON.stringify(Array.from(document.querySelectorAll('%s .diagram')).map(d => { const s = d.querySelector('svg'); const r = s.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), d.clientWidth]; }))" % BODY))
    check("図が 3 つ描かれる", len(info), 3)
    for name, (w_, h_, cw) in zip(('バイオリン図', 'リッジライン', '散布図行列'), info):
        check("%s: 幅は枠いっぱいで、はみ出さない" % name, abs(w_ - cw) < 8, True)
    check("散布図行列: 1 枚が正方形のまま（全体の縦横比がほぼ 1）", abs(info[2][0] / info[2][1] - 1) < 0.35, True)
    before = [i[0] for i in info]
    w.resize(1700, 900)
    time.sleep(2.5)
    info2 = json.loads(js("JSON.stringify(Array.from(document.querySelectorAll('%s .diagram')).map(d => { const s = d.querySelector('svg'); const r = s.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), d.clientWidth]; }))" % BODY))
    print("INFO", before, info2, flush=True)
    for name, b_, (w_, h_, cw) in zip(('バイオリン図', 'リッジライン', '散布図行列'), before, info2):
        check("%s: ウィンドウを広げると、図も広がって、枠いっぱいになる" % name, [w_ > b_ + 100, abs(w_ - cw) < 8], [True, True])
    w.resize(900, 700)
    time.sleep(2.5)
    info3 = json.loads(js("JSON.stringify(Array.from(document.querySelectorAll('%s .diagram')).map(d => { const s = d.querySelector('svg'); const r = s.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height), d.clientWidth]; }))" % BODY))
    for name, (w_, h_, cw) in zip(('バイオリン図', 'リッジライン', '散布図行列'), info3):
        check("%s: ウィンドウを狭めると、図も縮んで、はみ出さない" % name, abs(w_ - cw) < 8, True)
    print("RESULT", sum(results), "/", len(results), flush=True)
    api._dirty = False
    api._closing = True
    os._exit(0)


def watchdog():
    time.sleep(300)
    print('NG 時間切れ（試験が止まったため、終了した）', flush=True)
    os._exit(1)


threading.Thread(target=drive, daemon=True).start()
threading.Thread(target=watchdog, daemon=True).start()
webview.start()
