"""プレビューのダブルクリックで編集欄の該当の場所を開く・対応する場所の目印を、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_pvjump.py

ダブルクリックは、実際のレイアウト上の座標（言葉の位置）へ、ダブルクリックのイベントを送って試す。
設定の置き場所は一時フォルダーへ向ける。
"""
import json
import re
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

PARAS = "\n\n".join("段落%d の本文です。ユニーク%dキー と、そのあとに続く文。" % (i, i) for i in range(1, 41))
DOC = ("# 見出しの題\n\n" + PARAS + "\n\n- 項目あ\n- 項目い\n- 項目う\n\n| 列A | 列B |\n| --- | --- |\n| 甲 | 乙 |\n\n"
       "```python\nprint('コード行')\n```\n\n最後の段落。[リンク先](https://example.com/) の文。\n")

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


# プレビューの中の word の、1 文字目の中央へ、ダブルクリックを送る（実際の座標）。戻り値は、送ったかどうか
DBL = """((word, sel) => {
  const root = document.querySelector(sel || '#preview');
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n; (n = tw.nextNode());) {
    const i = n.data.indexOf(word); if (i < 0) continue;
    n.parentElement.scrollIntoView({ block: 'center' });
    const r = document.createRange(); const k = Math.min(i + 1, i + word.length - 1); r.setStart(n, k); r.setEnd(n, k + 1);
    const b = r.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2;
    const el = document.elementFromPoint(x, y);
    el.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true, clientX: x, clientY: y }));
    return true;
  }
  return false;
})(%s, %s)"""


def dbl(word, sel=None):
    return js(DBL % (json.dumps(word), json.dumps(sel)))


def line_of(text):
    return js("cm.getValue().split('\\n').findIndex(l => l.includes(%s))" % json.dumps(text))


def drive():
    try:
        run()
    except Exception:
        import traceback; traceback.print_exc(); sys.stdout.flush()
        print('RESULT', sum(results), '/', len(results), '(例外で中断)', flush=True)
        os._exit(1)


def run():
    time.sleep(8)
    js("setView('split')")
    js("cm.setValue(%s)" % json.dumps(DOC))
    time.sleep(2.5)

    # ---- ダブルクリックで、編集欄の該当の場所を開く
    ln = line_of("ユニーク17キー")
    check("文書の中に、探す行がある", ln > 0, True)
    js("cm.scrollTo(null, 0); syncFromTop()")
    time.sleep(0.3)
    check("ダブルクリックを送れた", dbl("ユニーク17キー"), True)
    time.sleep(0.5)
    cur = json.loads(js("JSON.stringify(cm.getCursor())"))
    check("段落のダブルクリック: カーソルが、その段落の行に来る", cur['line'], ln)
    want_ch = js("cm.getLine(%d).indexOf('ユニーク17キー')" % ln)
    check("段落のダブルクリック: カーソルが、クリックした言葉の中（行の途中）に来る", want_ch <= cur['ch'] <= want_ch + len("ユニーク17キー"), True)
    check("編集欄に、フォーカスが移る", js("cm.hasFocus()"), True)
    check("編集欄で、その行が見える位置までスクロールしている",
          js("(() => { const i = cm.getScrollInfo(), t = cm.cursorCoords(cm.getCursor(), 'local').top; return t >= i.top && t <= i.top + i.clientHeight; })()"), True)
    check("該当の言葉に、目印の色が付く", js("document.querySelectorAll('.pv-jump-hit').length"), 1)

    # ---- プレビューの固定
    check("ダブルクリックしたあとは、プレビューを固定中", js("pvPinned"), True)
    check("固定中のボタンが、状態欄に出る", js("!document.getElementById('pinBtn').hidden"), True)
    pv0 = js("document.getElementById('pscroll').scrollTop")
    js("cm.scrollTo(null, 0)")
    time.sleep(0.5)
    js("cm.scrollTo(null, 1500)")
    time.sleep(0.5)
    check("固定中は、編集欄をスクロールしても、プレビューは動かない", js("Math.abs(document.getElementById('pscroll').scrollTop - %s) < 2" % pv0), True)
    js("document.getElementById('pinBtn').click()")
    time.sleep(0.5)
    check("固定ボタンを押すと、解除されて、ボタンが消える", js("[pvPinned, document.getElementById('pinBtn').hidden]"), [False, True])
    js("cm.scrollTo(null, 0)")
    time.sleep(0.6)
    check("解除したあとは、編集欄に合わせて、プレビューが動く", js("document.getElementById('pscroll').scrollTop") != pv0, True)

    dbl("ユニーク30キー")
    time.sleep(0.4)
    check("もう一度ダブルクリックすると、また固定される", js("pvPinned"), True)
    js("cm.replaceRange('あ', cm.getCursor())")
    time.sleep(0.5)
    check("編集すると、固定が解ける", js("[pvPinned, document.getElementById('pinBtn').hidden]"), [False, True])
    js("cm.undo()")
    time.sleep(0.3)

    # ---- いろいろなブロック
    for word, text, label in [("項目い", "- 項目い", "箇条書きの項目"), ("コード行", "print('コード行')", "コードブロックの中"),
                              ("見出しの題", "# 見出しの題", "見出し")]:
        dbl(word)
        time.sleep(0.4)
        want = line_of(text)
        check(label + ": その行にカーソルが来る", js("cm.getCursor().line"), want)
    dbl("乙")
    time.sleep(0.4)
    check("表のセル: その行（表の行）にカーソルが来る", js("cm.getLine(cm.getCursor().line)"), "| 甲 | 乙 |")
    n_before = js("cm.getValue().length")
    dbl("リンク先")
    time.sleep(0.4)
    check("リンクのダブルクリックは、編集欄を開く動作にしない（カーソルは動かない）", js("cm.getCursor().line") == line_of("| 甲 | 乙 |"), True)

    js("setView('preview')")
    time.sleep(0.4)
    dbl("ユニーク5キー")
    time.sleep(0.5)
    check("プレビューだけの表示でダブルクリックすると、編集欄が出る（2 画面になる）", js("prefs.view"), 'split')
    check("そのうえで、該当の行にカーソルが来る", js("cm.getCursor().line"), line_of("ユニーク5キー"))

    # ---- 対応する場所の目印
    js("cm.setCursor({line: %d, ch: 3})" % line_of("ユニーク10キー"))
    time.sleep(0.5)
    check("編集欄のカーソルの行に対応する、プレビューのブロックに、目印が出る", js("!document.getElementById('pvCur').hidden"), True)
    ok = js("""(() => { const m = document.getElementById('pvCur').getBoundingClientRect();
      const el = [...document.querySelectorAll('#preview p')].find(p => p.textContent.includes('ユニーク10キー')).getBoundingClientRect();
      return Math.abs(m.top - el.top) < 2 && Math.abs(m.height - el.height) < 2; })()""")
    check("目印は、そのブロックの位置と大きさに重なる", ok, True)
    js("cm.setCursor({line: %d, ch: 0})" % (line_of("ユニーク10キー") + 1))     # 空行
    time.sleep(0.4)
    check("カーソルが空行にあるときは、目印を出さない", js("document.getElementById('pvCur').hidden"), True)
    check("目印は、プレビューの中には入らない（書き出し・印刷に混ざらない）", js("document.querySelectorAll('#preview .pvmark').length"), 0)

    js("""(() => { const p = [...document.querySelectorAll('#preview p')].find(p => p.textContent.includes('ユニーク22キー'));
      p.dispatchEvent(new MouseEvent('mousemove', { bubbles: true })); })()""")
    time.sleep(0.4)
    check("プレビューでマウスを乗せたブロックを、編集欄でも目印にする", js("(() => { let n = 0; for (let l = 0; l < cm.lineCount(); l++) if ((cm.lineInfo(l).bgClass || '').includes('pv-hover-line')) n++; return n; })()") >= 1, True)   # 画面の外の行は、DOM に無いので、行の情報で数える
    check("乗せたブロックにも、目印が出る", js("!document.getElementById('pvHov').hidden"), True)
    js("document.getElementById('pscroll').dispatchEvent(new MouseEvent('mouseleave'))")
    time.sleep(0.3)
    check("マウスが外れると、どちらの目印も消える", js("[(() => { let n = 0; for (let l = 0; l < cm.lineCount(); l++) if ((cm.lineInfo(l).bgClass || '').includes('pv-hover-line')) n++; return n; })(), document.getElementById('pvHov').hidden]"), [0, True])

    # ---- プレビューの右クリックメニュー（固定／固定を解除）
    MENU = "(() => { previewMenu({ preventDefault() {}, clientX: 300, clientY: 300 }); return JSON.stringify([...document.querySelectorAll('#ctx .citem')].map(b => [b.firstChild.textContent, b.disabled])); })()"
    js("setPinned(false); window.getSelection().removeAllRanges()")
    check("固定していないとき: 「固定」が使え、「固定を解除」は使えない（コピー・すべて選択は出ない）",
          json.loads(js(MENU)), [["プレビューを固定", False], ["プレビューの固定を解除", True]])
    js("[...document.querySelectorAll('#ctx .citem')][0].click()")
    time.sleep(0.3)
    check("メニューの「プレビューを固定」で、固定される", js("[pvPinned, !document.getElementById('pinBtn').hidden]"), [True, True])
    check("固定しているとき: 「固定」は使えず、「固定を解除」が使える",
          json.loads(js(MENU)), [["プレビューを固定", True], ["プレビューの固定を解除", False]])
    js("[...document.querySelectorAll('#ctx .citem')][1].click()")
    time.sleep(0.3)
    check("メニューの「プレビューの固定を解除」で、解除される", js("[pvPinned, document.getElementById('pinBtn').hidden]"), [False, True])
    # 固定中に編集欄だけ動かしてから、メニューで解除しても、プレビューの表示位置は戻らない
    js("setPinned(true); document.getElementById('pscroll').scrollTop = 400")
    time.sleep(0.4)
    pv1 = js("document.getElementById('pscroll').scrollTop")
    js("cm.scrollTo(null, 0)")
    time.sleep(0.5)
    js("previewMenu({ preventDefault() {}, clientX: 300, clientY: 300 }); [...document.querySelectorAll('#ctx .citem')][1].click()")
    time.sleep(0.8)
    check("メニューで固定を解除しても、プレビューの表示位置は戻らない", js("Math.abs(document.getElementById('pscroll').scrollTop - %s) < 2" % pv1), True)
    check("プレビューの文字は、選べる（user-select）", js("getComputedStyle(document.querySelector('#preview p')).userSelect"), "text")
    js("window.__dk = null; buildDeckHtml({ theme: 'default', title: 't', ratio: '16:9', assets: { css: '', js: '' } }).then(h => { window.__dk = h && h.html; }).catch(e => { window.__dk = 'ERR ' + e; })")
    time.sleep(3)
    dk = js("window.__dk")
    check("スライドショーの HTML を組み立てられ、本文（.md-body）の規則に user-select が入っていない", [bool(dk) and not str(dk).startswith("ERR"), bool(re.search(r"\.md-body[^{}]*\{[^}]*user-select", str(dk)))], [True, False])
    check("選べる設定は、HTML 書き出し・スライドショーへ写る CSS に入らない（スライドショーで、ドラッグが文字の選択になるため）", js("/user-select/.test(collectExportCss())"), False)
    SEL_MENU = """(() => { document.activeElement && document.activeElement.blur(); const p = [...document.querySelectorAll('#preview p')].find(p => p.textContent.includes('ユニーク3キー')); const r = document.createRange(); r.selectNodeContents(p); const s = getSelection(); s.removeAllRanges(); s.addRange(r);
      previewMenu({ preventDefault() {}, clientX: 300, clientY: 300 }); return JSON.stringify([...document.querySelectorAll('#ctx .citem')].map(b => [b.firstChild.textContent, b.disabled])); })()"""
    names = [x[0] for x in json.loads(js(SEL_MENU))]
    check("文字を選んでいるときだけ、「コピー」が先頭に出る", names, ["コピー", "プレビューを固定", "プレビューの固定を解除"])
    js("hideCtx()")

    print("RESULT", sum(results), "/", len(results), flush=True)
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
