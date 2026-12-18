"""プレビューの文書内リンク（#見出し）をクリックしたとき、その位置にとどまる（編集欄の位置へ戻されない）ことを、実際の画面で確かめる（実際のマウスと同じ順序で、押す→離す→クリックを送る。クリックだけを機械的に送ると、利用者の操作と見なされず、編集欄の位置へ戻る動きだけが見えてしまう）。

    .venv\\Scripts\\python tests\\gui_check_anchor.py
"""
import os
import sys
import tempfile
import threading
import time

sys.path.insert(0, '.')
os.environ['APPDATA'] = tempfile.mkdtemp(prefix='md_appdata_')
import webview
import mdeditor
import gui_nodialog  # noqa: F401

work = tempfile.mkdtemp(prefix='md_anchor_')
doc = os.path.join(work, '目次.md')
MODE = os.environ.get('ANCHOR_MODE', 'a')          # a: 見出しに <a id> の目印（Handy Index の書き出し） / h: 見出しの自動の ID（ふつうの目次）
lines = ["# 目次つきの文書", "", "## 目次", ""] + ["%d. [項目%d](#%s)" % (i, i, ('item-%d' % i) if MODE == 'a' else '項目%d' % i) for i in range(1, 41)] + [""]
for i in range(1, 41):
    lines += [('### <a id="item-%d"></a>[%d] 項目%d' % (i, i, i)) if MODE == 'a' else '### 項目%d' % i, ""] + ["本文の行です。"] * 12 + [""]
with open(doc, 'w', encoding='utf-8', newline='\n') as f:
    f.write("\n".join(lines) + "\n")

ID = 'item-30' if MODE == 'a' else '項目30'
api = mdeditor.Api(doc)
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1300, height=800, x=20, y=20)
api._window = w
results = []
js = lambda c: w.evaluate_js(c)


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)


def drive():
    try:
        time.sleep(8)
        check('目次のリンクが 40 個ある', js("document.querySelectorAll('#preview a[href^=\"#\"]').length"), 40)
        js("(() => { const a = [...document.querySelectorAll('#preview a[href^=\"#\"]')].find(a => decodeURIComponent(a.getAttribute('href')) === '#%s'); for (const t of ['mousedown', 'mouseup', 'click']) a.dispatchEvent(new MouseEvent(t, {bubbles: true, cancelable: true, view: window})); })()" % ID)          # 実際のマウスと同じ順序; time.sleep(2.0)
        top = js("document.getElementById('%s').getBoundingClientRect().top" % ID)
        check('クリックすると、その見出しが、画面に見える位置に来る', 0 <= top < 600, True)
        time.sleep(2.0)
        top2 = js("document.getElementById('%s').getBoundingClientRect().top" % ID)
        check('しばらくしても、位置は戻らない（編集欄の位置へ引き戻されない）', abs(top2 - top) < 5, True)
        print('RESULT', sum(results), '/', len(results), flush=True)
    except Exception:
        import traceback; traceback.print_exc()
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
