"""Mermaid の 2 つの版（11 と 12）の使い分けを、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_mermaid12.py

既定（自動）は、従来の 11 で描き、11 が図の種類を認識できないとき（ユースケース図など）だけ、12 で描く。
設定で「11 だけ」「12 だけ」にもできる。設定の置き場所は一時フォルダーへ向ける（利用者の設定を書き換えない）。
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

FLOW = "flowchart LR\n  A[開始] --> B{判断}\n  B -->|はい| C[処理]\n  B -->|いいえ| D[終了]"
USECASE = 'usecase-beta\n  actor User("利用者")\n  systemBoundary System("システム")\n    Login("ログイン")\n  end\n  User --> Login'
DOC_FLOW = os.path.join(tmp, 'flow.md')
DOC_USE = os.path.join(tmp, 'use.md')
DOC_BAD = os.path.join(tmp, 'bad.md')
open(DOC_FLOW, 'w', encoding='utf-8').write("# 従来の図\n\n```mermaid\n" + FLOW + "\n```\n")
open(DOC_USE, 'w', encoding='utf-8').write("# ユースケース\n\n```mermaid\n" + FLOW + "\n```\n\n```mermaid\n" + USECASE + "\n```\n")
open(DOC_BAD, 'w', encoding='utf-8').write("# 失敗\n\n```mermaid\nflowchart LR\n  A --> \n  B[[[\n```\n")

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


def open_doc(path):
    js("cm.markClean(); doc.metaDirty = false; null")
    js("%s(%s)" % (APP_OPEN, json.dumps(path)))
    time.sleep(.8)


def counts():
    return js("JSON.stringify({svg: document.querySelectorAll('%s .diagram > svg').length, err: document.querySelectorAll('%s .diagram-error').length, ver: mermaidLoadedVersions(), msg: [...document.querySelectorAll('%s .diagram-error p')].map(p => p.textContent)})" % (BODY, BODY, BODY))


def drive():
    time.sleep(8)
    check("既定は「自動」", js("mermaidMode"), 'auto')

    # --- 従来の図だけの文書: 11 だけで描く（12 は読み込まない）
    open_doc(DOC_FLOW)
    wait("document.querySelectorAll('%s .diagram > svg').length === 1" % BODY)
    time.sleep(.5)
    c = json.loads(counts())
    check("従来の図は、11 で描かれ、12 は読み込まれない", [c['svg'], c['err'], c['ver']], [1, 0, [11]])

    # --- ユースケース図のある文書: 従来の図は 11、ユースケース図は 12
    open_doc(DOC_USE)
    wait("document.querySelectorAll('%s .diagram > svg').length === 2" % BODY, 60)
    time.sleep(.5)
    c = json.loads(counts())
    check("ユースケース図は、12 で描かれる（2 つとも描け、11 と 12 の両方が読み込まれる）", [c['svg'], c['err'], c['ver']], [2, 0, [11, 12]])
    txt = js("document.querySelectorAll('%s .diagram')[1].textContent" % BODY)
    check("ユースケース図に、アクターとユースケースの文字が出る", [('利用者' in txt), ('ログイン' in txt), ('システム' in txt)], [True, True, True])
    flow_ver = js("document.querySelectorAll('%s .diagram')[0].querySelector('svg').getAttribute('viewBox')" % BODY)
    check("同じ文書の従来の図は、11 の描き方のまま（viewBox が 0 0 から始まる。12 では 4 4 から）", flow_ver.startswith('0 0 '), True)

    # --- 12 でだけ効くレイアウト（grid・elk）を指定した図は、最初から 12 で描く
    fm = '\n'.join(['---', 'config:', '  layout: %s', '---', 'flowchart LR', '  A-->B'])
    order = lambda code: js("JSON.stringify(mermaidOrderFor(%s))" % json.dumps(code))
    check("front matter に layout: grid を書いた図は、12 で描く", order(fm % 'grid'), '[12]')
    check("front matter に layout: elk を書いた図も、12 で描く", order(fm % 'elk'), '[12]')
    check("layout: dagre の図は、これまでどおり 11 から試す", order(fm % 'dagre'), '[11,12]')
    check("%%{init}%% に layout を書いた図も、判定できる", order('%%{init: {"layout": "elk"}}%%\nflowchart LR\n  A-->B'), '[12]')
    check("指定のない図は、11 から試す", order('flowchart LR\n  A-->B'), '[11,12]')

    # --- 設定「11 だけ」: ユースケース図は、描けない（従来のまま）
    js("mermaidMode = '11'; null")
    js("svgCache.clear(); updatePreview(); null") if BODY == '#preview' else js("openFile(%s, true); null" % json.dumps(DOC_USE))
    wait("document.querySelectorAll('%s .diagram-error').length >= 1" % BODY, 30)
    c = json.loads(counts())
    check("「11 だけ」にすると、ユースケース図は描けず、図の種類が分からない旨が出る", [c['svg'], c['err'], 'No diagram type' in ''.join(c['msg'])], [1, 1, True])

    # --- 設定「12 だけ」: 従来の図も 12 で描く
    js("mermaidMode = '12'; null")
    js("svgCache.clear(); updatePreview(); null") if BODY == '#preview' else js("openFile(%s, true); null" % json.dumps(DOC_USE))
    wait("document.querySelectorAll('%s .diagram > svg').length === 2" % BODY, 40)
    time.sleep(.5)
    c = json.loads(counts())
    flow_vb = js("document.querySelectorAll('%s .diagram')[0].querySelector('svg').getAttribute('viewBox')" % BODY)
    check("「12 だけ」にすると、従来の図も 12 で描かれる（2 つとも描け、viewBox が 4 4 から始まる）", [c['svg'], c['err'], flow_vb.startswith('4 4 ')], [2, 0, True])

    # --- 設定の保存（表示フォントの設定の画面の選択欄）
    js("mermaidMode = 'auto'; null")
    js("document.getElementById('fMermaid').value = '12'; document.getElementById('fMermaid').dispatchEvent(new Event('change')); null")
    time.sleep(1.0)
    check("選んだ版が、設定に保存される", [api.get_prefs().get('mermaid'), js("mermaidMode")], ['12', '12'])
    js("document.getElementById('fMermaid').value = 'auto'; document.getElementById('fMermaid').dispatchEvent(new Event('change')); null")
    time.sleep(1.0)
    check("「自動」に戻すと、保存も戻る", [api.get_prefs().get('mermaid'), js("mermaidMode")], ['auto', 'auto'])
    check("正しくない値は、保存されない", [api.set_prefs({'mermaid': '13'}), api.get_prefs().get('mermaid')], [{}, 'auto'])

    # --- 構文の間違いは、自動のままでも、エラーとして出る（12 でも描けない）
    open_doc(DOC_BAD)
    wait("document.querySelectorAll('%s .diagram-error').length === 1" % BODY, 30)
    c = json.loads(counts())
    check("構文の間違いは、描けない図として、エラーを出す", [c['svg'], c['err']], [0, 1])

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
