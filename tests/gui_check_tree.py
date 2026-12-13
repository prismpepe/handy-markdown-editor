"""左の一覧の階層表示（サブフォルダの開閉）を、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_tree.py

設定の置き場所は一時フォルダーへ向ける（利用者の設定を書き換えない）。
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
import gui_nodialog  # noqa: F401  OS のダイアログを出さない（キー入力を奪うため）

tmp = tempfile.mkdtemp()
for rel in ['top.md', 'A/a1.md', 'A/a2.md', 'A/B/b1.md', 'A/B/C/c1.md', 'D/d1.md', 'Z.md']:
    p = os.path.join(tmp, *rel.split('/'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, 'w', encoding='utf-8').write('# ' + rel + '\n')

api = mdeditor.Api(None)
w = webview.create_window('t', html=mdeditor.build_html(), js_api=api, width=1400, height=900, x=20, y=20)
api._window = w
results = []


def js(code):
    return w.evaluate_js(code)


def check(name, got, want):
    ok = got == want
    results.append(ok)
    print(('OK ' if ok else 'NG ') + name + ('' if ok else f'\n    実際: {got!r}\n    期待: {want!r}'), flush=True)


def wait(code, timeout=12):
    t = time.time()
    while time.time() - t < timeout:
        if js(code):
            return True
        time.sleep(.2)
    return bool(js(code))


ROWS = "[...document.querySelectorAll('#list > div')].map(r => r.classList.contains('dirrow') ? (r.querySelector('.chev').textContent + r.querySelector('.dname').textContent.replace('📁 ', '') + '(' + r.querySelector('.dcnt').textContent + ')') : r.textContent.trim())"


def rows():
    return js(ROWS)


def click_dir(path):
    js("document.querySelector('.dirrow[data-dir=%s]').click()" % json.dumps(path))
    time.sleep(.2)


def drive():
    time.sleep(8)
    wait("typeof tree !== 'undefined'")
    js("loadFolder(%s)" % json.dumps(tmp))
    wait("document.querySelectorAll('#list > div').length > 0")
    # 「エクスプローラー」ボタン・Ctrl+Shift+E: いま使っているフォルダーを、エクスプローラーで開く（本物は開かず、渡す先だけを確かめる）
    js("window.__ex = []; api.open_in_explorer = async p => { __ex.push(p); return { error: null }; }")
    check("ツールバーに「エクスプローラー」のボタンがある", js("!!document.getElementById('bExplorer')"), True)
    js("document.getElementById('bExplorer').click()"); time.sleep(.5)
    js("document.dispatchEvent(new KeyboardEvent('keydown', { key: 'E', ctrlKey: true, shiftKey: true, bubbles: true }))"); time.sleep(.5)
    check("ボタンも Ctrl+Shift+E も、一覧のフォルダーを渡す", json.loads(js("JSON.stringify(__ex)")), [tmp, tmp])
    # 境界線のドラッグで、一覧の幅を変える（Editor と Viewer で既定の幅が違うので、どちらも変えられる）
    def side_w():
        return js("Math.round(document.getElementById('side').getBoundingClientRect().width)")
    def saved_w():
        js("window.__sw = 'wait'; api.get_prefs().then(v => { window.__sw = v.side_width === undefined ? null : v.side_width; })")
        wait("window.__sw !== 'wait'")
        return js("window.__sw")
    DRAG_JS = """(() => { const s = document.getElementById('sideSplit'), r = s.getBoundingClientRect();
        s.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, clientX: r.left + 2, clientY: r.top + 20 }));
        document.dispatchEvent(new MouseEvent('mousemove', { bubbles: true, clientX: __X__, clientY: r.top + 20 }));
        document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true })); })()"""
    def drag_to(x):
        js(DRAG_JS.replace('__X__', str(x)))
        time.sleep(.4)
    check("既定の一覧の幅（Viewer と同じ 320px）", side_w(), 320)          
    check("境界線がある（一覧と本文のあいだ）", js("document.getElementById('side').nextElementSibling.id"), 'sideSplit')
    drag_to(500)
    check("境界線をドラッグすると、一覧の幅が変わる", abs(side_w() - 500) <= 2, True)
    drag_to(20)
    check("狭くしすぎない（一覧の最小幅まで）", side_w(), js("parseInt(getComputedStyle(document.getElementById('side')).minWidth)"))
    drag_to(5000)
    check("広くしすぎない（本文に 360px は残す）", js("document.getElementById('main').getBoundingClientRect().width") >= 355, True)
    drag_to(420)
    time.sleep(.5)
    check("ドラッグした幅が、設定に保存される", saved_w() in (419, 420, 421, 422), True)
    js("setZoom(1.25)"); time.sleep(.5); drag_to(480)
    check("表示倍率（1.25）がかかっていても、ドラッグした位置に境界線が来る", abs(side_w() - 480) <= 3, True)
    js("setZoom(1)"); time.sleep(.3)
    js("document.getElementById('sideSplit').dispatchEvent(new MouseEvent('dblclick', { bubbles: true }))"); time.sleep(.5)
    check("ダブルクリックで、既定の幅へ戻る", side_w(), 320)
    check("戻した幅が設定にも反映される（0 = 既定）", saved_w() in (0, None), True)
    check("初めは、すべて閉じる。サブフォルダーが先、ファイルが後",
          rows(), ['▸A(4)', '▸D(1)', 'Z.md', 'top.md'])
    check("フォルダ行に、中のファイルの数（下の階層を含む）", js("document.querySelector('.dirrow[data-dir=\"A\"] .dcnt').textContent"), '4')
    check("「すべて開く・閉じる」のボタンが出る（「フォルダー」の見出しの行にある）", js("[document.getElementById('treeBtns').hidden, document.getElementById('treeBtns').parentElement.tagName]"), [False, 'H2'])
    check("「本文を探す」は、絞り込み欄の上にある", js("document.getElementById('bodyRow').compareDocumentPosition(document.getElementById('filter')) & Node.DOCUMENT_POSITION_FOLLOWING"), 4)

    click_dir('A')
    check("閉じているフォルダを押すと、開く（中のサブフォルダーが先、ファイルが後）", rows(), ['▾A(4)', '▸B(2)', 'a1.md', 'a2.md', '▸D(1)', 'Z.md', 'top.md'])
    check("階層が深いほど、字下げが大きい", js("(() => { const a = document.querySelector('.dirrow[data-dir=\"A\"]'), b = document.querySelector('.dirrow[data-dir=\"A/B\"]'); return parseInt(b.style.paddingLeft) > parseInt(a.style.paddingLeft) })()"), True)
    click_dir('A/B')
    check("さらに下のフォルダも開く", rows(), ['▾A(4)', '▾B(2)', '▸C(1)', 'b1.md', 'a1.md', 'a2.md', '▸D(1)', 'Z.md', 'top.md'])
    click_dir('A')
    check("開いているフォルダを押すと、閉じる（中の階層も隠れる）", rows(), ['▸A(4)', '▸D(1)', 'Z.md', 'top.md'])
    check("aria-expanded が付く", js("document.querySelector('.dirrow[data-dir=\"A\"]').getAttribute('aria-expanded')"), 'false')

    js("document.getElementById('treeOpen').click()")
    check("「すべて開く」で、全部のフォルダが開く", rows(), ['▾A(4)', '▾B(2)', '▾C(1)', 'c1.md', 'b1.md', 'a1.md', 'a2.md', '▾D(1)', 'd1.md', 'Z.md', 'top.md'])
    js("document.getElementById('treeClose').click()")
    check("「すべて閉じる」で、全部のフォルダが閉じる", rows(), ['▸A(4)', '▸D(1)', 'Z.md', 'top.md'])

    # 文書を開くと、そのフォルダまで自動で開く
    js("openPath(%s)" % json.dumps(os.path.join(tmp, 'A', 'B', 'C', 'c1.md')))
    check("深いところの文書を開くと、そこまでのフォルダが開く", wait("document.querySelector('.item.sel') !== null"), True)
    check("開いた文書が選ばれている", js("document.querySelector('.item.sel').textContent.trim()"), 'c1.md')
    click_dir('A/B/C')
    check("開いた文書のあるフォルダも、自分で閉じられる（また開き直されない）", js("document.querySelector('.item.sel')"), None)
    js("renderList()")
    check("描き直しても、閉じたまま", js("document.querySelector('.item.sel')"), None)

    # 絞り込み中も、フォルダごとにまとめる（初めは、すべて開く）
    js("const f = document.getElementById('filter'); f.value = 'b1'; f.dispatchEvent(new Event('input'))")
    time.sleep(.3)
    check("絞り込み中は、フォルダごとにまとめ、初めはすべて開く", rows(), ['▾A(1)', '▾B(1)', 'b1.md'])
    check("絞り込み中も、開閉ボタンが使える", js("document.getElementById('treeBtns').hidden"), False)
    js("document.getElementById('treeClose').click()")
    check("「すべて閉じる」で、結果のフォルダが畳まれる（絞り込みの対象は、そのまま）", [rows(), js("document.getElementById('count').textContent")], [['▸A(1)'], '1 / 7 件'])
    js("document.getElementById('treeOpen').click()")
    check("「すべて開く」で、また開く", rows(), ['▾A(1)', '▾B(1)', 'b1.md'])
    js("const f = document.getElementById('filter'); f.value = ''; f.dispatchEvent(new Event('input'))")
    time.sleep(.3)
    check("絞り込みを消すと、通常の階層表示に戻り、開閉の状態も保たれる", '▾A(4)' in js(ROWS), True)

    # ファイルの選択
    js("document.querySelector('.item[data-rel=\"top.md\"]').click()")
    check("ファイルを押すと開く", wait("document.querySelector('#preview h1') && document.querySelector('#preview h1').textContent === 'top.md'"), True)

    print("RESULT", sum(results), "/", len(results), flush=True)
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
