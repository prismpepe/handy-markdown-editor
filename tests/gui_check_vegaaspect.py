"""Vega-Lite の縦横比のヒント（usermeta.aspectRatio）を、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_vegaaspect.py

幅が container の図は、枠の幅から高さを決め、円がゆがまないようにする。ヒントが無い図は、従来どおり。
コードブロックの前に空白を 1〜3 個入れても、描き方は同じ。設定の置き場所は一時フォルダーへ向ける。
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

PIE = {"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "data": {"values": [{"c": "A", "v": 3}, {"c": "B", "v": 5}, {"c": "C", "v": 2}]},
       "mark": "arc", "encoding": {"theta": {"field": "v", "type": "quantitative"}, "color": {"field": "c", "type": "nominal"}},
       "width": "container", "height": 380, "usermeta": {"aspectRatio": 1.6842}}
NOHINT = dict(PIE, usermeta={})
DOC = os.path.join(tmp, 'pie.md')
fence = lambda spec, pre='': pre + "```vega-lite\n" + json.dumps(spec) + "\n" + pre + "```\n"
open(DOC, 'w', encoding='utf-8').write("# 円\n\n" + fence(PIE) + "\n" + fence(PIE, ' ') + "\n" + fence(NOHINT) + "\n")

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
    for i in (0, 1):
        w_, h_, cw = info[i]
        check("ヒントつきの図(%d): 幅は枠いっぱい、縦横比（1.6842）を保つ" % (i + 1), [abs(w_ - cw) < 40, abs(w_ / h_ - 1.6842) < 0.08], [True, True])
    check("コードブロックの前の空白（1 個）があっても、同じ大きさで描かれる", abs(info[0][0] - info[1][0]) < 4 and abs(info[0][1] - info[1][1]) < 4, True)
    check("ヒントの無い図は、高さが 380 のまま（従来どおり）", info[2][1] <= 400 and info[2][1] >= 360, True)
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
