"""一覧の並び順・サブフォルダーの非表示・右クリックの「Viewer で開く」を、実際の画面で確かめる（MarkdownEditor 用）。

    .venv\\Scripts\\python tests\\gui_check_listopts.py

設定は一時フォルダー。ほかのアプリは起動しない（起動の関数を差し替える）。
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
import otherapp

root = tempfile.mkdtemp(prefix='md_listopts_')
def put(rel, text, age):
    p = os.path.join(root, *rel.split('/')); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').write(text); t = time.time() - age; os.utime(p, (t, t))
put('a.md', '# a', 5000); put('b.md', '# b', 3000); put('sub/c.md', '# c', 100); put('old/d.md', '# d', 90000)

launched = []
import types
otherapp.subprocess = types.SimpleNamespace(Popen=lambda *a, **k: launched.append(a[0]) or None)      # 起動の部分だけを差し替える（ほかのアプリを起動しない）
otherapp.find = lambda name, base=None: 'C:\\fake\\' + name

api = mdeditor.Api(None)
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1200, height=800, x=20, y=20)
api._window = w
results = []
def js(c): return w.evaluate_js(c)
def check(name, got, want):
    ok = got == want; results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)
ORDER = "JSON.stringify([...document.querySelectorAll('#list .item, #list .dirrow')].map(e => e.classList.contains('dirrow') ? '[' + e.dataset.dir + ']' : e.dataset.rel))"
def order(): return json.loads(js(ORDER))

def run():
    time.sleep(8)
    js("loadFolder(%s)" % json.dumps(root)); time.sleep(1.5)
    check('既定: 名前順（フォルダーが先）', order(), ['[old]', '[sub]', 'a.md', 'b.md'])
    js("document.getElementById('sortSel').value = 'newest'; document.getElementById('sortSel').onchange()"); time.sleep(0.5)
    check('新しい順: フォルダーは、中の最も新しいファイルの日時で', order(), ['[sub]', '[old]', 'b.md', 'a.md'])
    js("document.getElementById('sortSel').value = 'oldest'; document.getElementById('sortSel').onchange()"); time.sleep(0.5)
    check('古い順', order(), ['[old]', '[sub]', 'a.md', 'b.md'])
    js("document.getElementById('sortSel').value = 'name_desc'; document.getElementById('sortSel').onchange()"); time.sleep(0.5)
    check('名前の逆順', order(), ['[sub]', '[old]', 'b.md', 'a.md'])
    check('並び順が設定に保存される', mdeditor.load_settings().get('list_sort'), 'name_desc')
    js("document.getElementById('sortSel').value = 'name'; document.getElementById('sortSel').onchange()"); time.sleep(0.3)
    js("document.getElementById('hideSub').checked = true; document.getElementById('hideSub').onchange()"); time.sleep(1.2)
    check('サブフォルダーを表示しない: 直下のファイルだけ', order(), ['a.md', 'b.md'])
    check('件数も、直下だけ', js("document.getElementById('count').textContent"), '2 / 2 件')
    check('設定に保存される', mdeditor.load_settings().get('hide_sub'), True)
    js("document.getElementById('hideSub').checked = false; document.getElementById('hideSub').onchange()"); time.sleep(1.2)
    check('戻すと、サブフォルダーも出る', len(order()), 4)
    js("document.querySelector('#list .item').dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 60, clientY: 60 }))"); time.sleep(0.4)
    labels = json.loads(js("JSON.stringify([...document.querySelectorAll('#ctx .citem')].map(b => b.firstChild.textContent))"))
    check('右クリック: 「Viewer で開く」がある', 'Viewer で開く' in labels, True)
    js("[...document.querySelectorAll('#ctx .citem')].find(b => b.firstChild.textContent === 'Viewer で開く').click()"); time.sleep(0.8)
    check('押すと、Viewer を、そのファイルで起動する（差し替えた起動で確認）', launched and launched[0][0].endswith('Viewer'.replace('Editor','MarkdownEditor.exe').replace('Viewer','MarkdownViewer.exe')) and launched[0][1].endswith('.md'), True)
    print('RESULT', sum(results), '/', len(results), flush=True)
    os._exit(0)

def drive():
    try: run()
    except Exception:
        import traceback; traceback.print_exc(); sys.stdout.flush(); os._exit(1)
threading.Thread(target=drive, daemon=True).start()
webview.start()
