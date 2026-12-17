"""起動引数 --line N / --find 語（Handy Search などが、位置を指定して開く）を、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_openargs.py

設定の置き場所は一時フォルダーへ向ける。--find は、指定の行から探す。
"""
import json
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
from handy_core import shellreg

work = tempfile.mkdtemp(prefix='md_openargs_')
doc = os.path.join(work, '議事録.md')
lines = ["# 議事録", ""] + ["行%d の本文です。" % i for i in range(1, 120)] + ["", "## 修繕積立金", "", "修繕積立金の残高は、前期より増えています。", "", "終わり。"]
with open(doc, 'w', encoding='utf-8', newline='\n') as f:
    f.write("\n".join(lines) + "\n")
want_line = next(i for i, l in enumerate(lines) if l.startswith("修繕積立金の残高"))          # 0 始まり

opened = shellreg.parse_open_args([doc, '--line', str(want_line + 1), '--find', '修繕積立金'])
api = mdeditor.Api(opened['path'], opened['line'], opened['find'])
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1400, height=900, x=20, y=20)
api._window = w
results = []


def js(code):
    return w.evaluate_js(code)


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)


def drive():
    try:
        run()
    except Exception:
        import traceback; traceback.print_exc(); sys.stdout.flush()
        print('RESULT', sum(results), '/', len(results), '(例外で中断)', flush=True)
        os._exit(1)


def run():
    time.sleep(9)
    check('ファイルが開いている', js("doc.path ? doc.path.split('\\\\').pop() : ''"), '議事録.md')
    sel = js("cm.getSelection()")
    check('--find: 指定の行の「修繕積立金」が選ばれている（見出しの同じ語ではなく）', sel, '修繕積立金')
    cur = json.loads(js("JSON.stringify(cm.getCursor('from'))"))
    check('--find: 選ばれているのは、--line の行', cur['line'], want_line)
    check('--find: その行が、編集欄で見える位置にある',
          js("(() => { const i = cm.getScrollInfo(), t = cm.cursorCoords(cm.getCursor(), 'local').top; return t >= i.top && t <= i.top + i.clientHeight; })()"), True)
    check('--find: 検索バーが開き、検索欄に語が入っている（Viewer と同じ）', js("!document.getElementById('find').hidden && document.getElementById('fq').value"), '修繕積立金')
    check('--find: 一致の件数が出る（検索の状態）', js("document.getElementById('fCount').textContent.length > 0"), True)
    check('--find: 全部の一致に色が付く', js("document.querySelectorAll('.cm-searching').length > 1"), True)
    # いま選んでいる一致だけ、目立つ（編集欄とプレビュー）
    check('編集欄: 選んでいる一致だけが目立つ', js("document.querySelectorAll('.cm-search-cur').length"), 1)
    check('プレビュー: 選んでいる一致だけが目立つ', js("document.querySelectorAll('#preview mark.find-hit.cur').length"), 1)
    pos0 = js("JSON.stringify(cm.getCursor('from'))")
    js("finder.step(1)"); time.sleep(0.5)
    check('次へ進むと、目立つ一致も移る', js("JSON.stringify(cm.getCursor('from'))") != pos0 and js("document.querySelectorAll('.cm-search-cur').length") == 1, True)
    js("finder.step(-1)"); time.sleep(0.3)
    # プレビューにも、一致の印が付く
    n_src = js("document.querySelectorAll('.cm-searching').length")
    n_pv = js("document.querySelectorAll('#preview mark.find-hit').length")
    check('プレビューにも、一致の印が付く', n_pv > 0, True)
    check('プレビューの印の文字は、検索語', js("[...document.querySelectorAll('#preview mark.find-hit')].every(m => m.textContent === '修繕積立金')"), True)
    check('プレビューの本文は、印を付けても変わらない', js("document.getElementById('preview').textContent.includes('修繕積立金')"), True)
    js("document.getElementById('fq').value = '本文'; document.getElementById('fq').dispatchEvent(new Event('input'))"); time.sleep(0.8)
    check('検索語を変えると、プレビューの印も変わる', js("[...document.querySelectorAll('#preview mark.find-hit')].every(m => m.textContent === '本文') && document.querySelectorAll('#preview mark.find-hit').length > 0"), True)
    js("cm.replaceRange('\\n新しい行に本文を足す\\n', {line: cm.lineCount(), ch: 0})"); time.sleep(1.5)
    check('文書を編集してプレビューが描き直されても、印が付く', js("[...document.querySelectorAll('#preview mark.find-hit')].some(m => m.closest('p') && m.closest('p').textContent.includes('新しい行'))"), True)
    js("document.getElementById('fClose').click()"); time.sleep(0.5)
    check('閉じると、目立つ印も消える', js("document.querySelectorAll('.cm-search-cur').length"), 0)
    check('検索バーを閉じると、プレビューの印が消える', js("document.querySelectorAll('#preview mark.find-hit').length"), 0)
    check('閉じたあと、プレビューの文字ノードが元に戻っている（印の分、分かれたままではない）', js("(() => { const p = document.querySelector('#preview p'); return p.childNodes.length === [...p.childNodes].filter((n,i,a) => !(n.nodeType===3 && a[i+1] && a[i+1].nodeType===3)).length; })()"), True)
    js("jumpStart(%d, '修繕積立金')" % (want_line + 1)); time.sleep(0.8)
    # 語なし（行だけ）・語が無い場合
    js("jumpStart(5, '')")
    check('--line だけ: その行の頭へ', json.loads(js("JSON.stringify(cm.getCursor())"))['line'], 4)
    js("jumpStart(5, 'この語は無い')")
    check('語が見つからなければ、行の頭へ（落ちない）', json.loads(js("JSON.stringify(cm.getCursor())"))['line'], 4)
    js("jumpStart(9999, '')")
    check('行が大きすぎても、最後の行に収まる', json.loads(js("JSON.stringify(cm.getCursor())"))['line'], js('cm.lineCount() - 1'))
    print('RESULT', sum(results), '/', len(results), flush=True)
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
