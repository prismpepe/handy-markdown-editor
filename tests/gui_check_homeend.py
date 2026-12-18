"""長い文書で、Home / End キーが、プレビューの先頭・末尾へ動くことを、実際の画面で確かめる（実ウィンドウ。設定は一時フォルダー）。

    .venv\\Scripts\\python tests\\gui_check_homeend.py
編集欄の中の Home / End は、ふつうの動き（行頭・行末）のまま。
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

work = tempfile.mkdtemp(prefix='md_homeend_')
doc = os.path.join(work, '長い.md')
lines = ["# 長い文書", ""]
for i in range(1, 61):
    lines += ["## 項目%d" % i, ""] + ["本文の行です。" * 4] * 10 + [""]
with open(doc, 'w', encoding='utf-8', newline='\n') as f:
    f.write("\n".join(lines) + "\n")

api = mdeditor.Api(doc)
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1300, height=800, x=20, y=20)
api._window = w
results = []
js = lambda c: w.evaluate_js(c)
KEY = "(() => { const t = %s; t.dispatchEvent(new KeyboardEvent('keydown', {key: '%s', keyCode: %d, bubbles: true, cancelable: true})); })()"


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)


def drive():
    try:
        time.sleep(8)
        ps = "document.getElementById('pscroll')"
        js("document.activeElement && document.activeElement.blur(); null")
        js(KEY % ("document.body", "End", 35)); time.sleep(0.8)
        check('End で、プレビューの末尾へ行く', js("%s.scrollTop + %s.clientHeight >= %s.scrollHeight - 2" % (ps, ps, ps)), True)
        time.sleep(1.5)
        check('しばらくしても、末尾にとどまる（編集欄の位置へ引き戻されない）', js("%s.scrollTop + %s.clientHeight >= %s.scrollHeight - 2" % (ps, ps, ps)), True)
        js(KEY % ("document.body", "Home", 36)); time.sleep(0.8)
        check('Home で、プレビューの先頭へ行く', js("%s.scrollTop" % ps), 0)
        time.sleep(1.5)
        check('しばらくしても、先頭にとどまる', js("%s.scrollTop" % ps), 0)
        # 編集欄の中では、ふつうの動き（文書の端へは行かない）
        js("cm.focus(); cm.setCursor({line: 30, ch: 5}); null"); time.sleep(0.3)
        js(KEY % ("cm.getInputField()", "End", 35)); time.sleep(0.5)
        check('編集欄の中の 1 回目の End は、行末へ（文書の末尾へは、行かない）', js("(() => { const c = cm.getCursor(); return [c.line, c.ch === cm.getLine(c.line).length]; })()"), [30, True])
        js(KEY % ("cm.getInputField()", "End", 35)); time.sleep(0.5)
        check('すでに行末で、もう 1 回 End を押すと、文書の末尾へ', js("cm.getCursor().line === cm.lastLine()"), True)
        js(KEY % ("cm.getInputField()", "Home", 36)); time.sleep(0.5)
        check('末尾の行で Home は、行頭へ（1 回目）', js("cm.getCursor().ch"), 0)
        js(KEY % ("cm.getInputField()", "Home", 36)); time.sleep(0.5)
        check('すでに行頭で、もう 1 回 Home を押すと、文書の先頭へ', js("[cm.getCursor().line, cm.getCursor().ch]"), [0, 0])
        # 検索欄などの入力欄でも、ふつうの動き
        js("document.getElementById('filter').focus(); null"); time.sleep(0.2)
        before = js("%s.scrollTop" % ps)
        js(KEY % ("document.getElementById('filter')", "End", 35)); time.sleep(0.5)
        check('入力欄の中の End は、プレビューを動かさない', js("%s.scrollTop" % ps), before)
        print('RESULT', sum(results), '/', len(results), flush=True)
    except Exception:
        import traceback; traceback.print_exc()
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
