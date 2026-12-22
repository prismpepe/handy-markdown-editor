"""出典のリンク（file:///C:/…の書き方。Handy Index の書き出しが使う）を、プレビューでクリックして開けることを、実際の画面で確かめる（エディタ用）。

    .venv\\Scripts\\python tests\\gui_check_filelink.py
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

work = tempfile.mkdtemp(prefix='md_filelink_')
sub = os.path.join(work, 'メール 変換 (1)')
os.makedirs(sub)
target = os.path.join(sub, '出典 #1.md')
with open(target, 'w', encoding='utf-8', newline='\n') as f:
    f.write("# 出典の文書\n\n本文です。\n")
url = 'file:///' + target.replace('\\', '/').replace('%', '%25').replace('#', '%23')
mh = os.path.join(work, '原本 1.mhtml')
open(mh, 'w', encoding='utf-8').write('x')
opened = []
mdeditor.os.startfile = opened.append          # 本物のブラウザーは起動しない
doc = os.path.join(work, 'まとめ.md')
with open(doc, 'w', encoding='utf-8', newline='\n') as f:
    f.write("# まとめ\n\n**出典**: [出典 #1.md › 見出し](<%s>)\n\n原本: [原本 1.mhtml](<原本 1.mhtml>)\n" % url)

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
        check('まとめが開いている', js("doc.path.split('\\\\').pop()"), 'まとめ.md')
        check('リンクが、プレビューに出ている', js("!!document.querySelector('#preview a[href^=\"file:\"]')"), True)
        js("document.querySelector('#preview a[href^=\"file:\"]').click()"); time.sleep(2.5)
        check('クリックすると、出典の文書が開く（エラーにならない）', js("doc.path.split('\\\\').pop()"), '出典 #1.md')
        check('状態欄に、開けない旨が出ていない', js("document.getElementById('status').textContent.includes('開けません')"), False)
        js("openPath(%s)" % __import__("json").dumps(doc)); time.sleep(2)          # 出典の文書に移っているので、まとめに戻る
        js("window.confirm = () => false; null")
        js("document.querySelector('#preview a[href$=\"mhtml\"]').click()"); time.sleep(1.5)
        check('MHTML の原本リンク: 確認で「いいえ」なら、開かない', opened, [])
        js("window.confirm = () => true; null")
        js("document.querySelector('#preview a[href$=\"mhtml\"]').click()"); time.sleep(1.5)
        check('MHTML の原本リンク: 確認で「はい」なら、開く', opened, [mh])
        # 設定（確認する / 確認しない / 開かない）
        js("openFontDlg(); null"); time.sleep(1)
        check('設定画面に、HTML・MHTML のリンクの設定がある（既定は「確認してから開く」）', js("document.getElementById('fHtmlLink').value"), 'confirm')
        js("var s = document.getElementById('fHtmlLink'); s.value = 'on'; s.dispatchEvent(new Event('change')); document.getElementById('fveil').hidden = true; null"); time.sleep(1)
        opened.clear(); js("window.confirm = () => { window.__asked = true; return false; }; null")
        js("document.querySelector('#preview a[href$=\"mhtml\"]').click()"); time.sleep(1.5)
        check('「確認せずに開く」: 確認を出さずに、開く', (opened, js("!!window.__asked")), ([mh], False))
        js("var s = document.getElementById('fHtmlLink'); s.value = 'off'; s.dispatchEvent(new Event('change')); null"); time.sleep(1)
        opened.clear()
        js("document.querySelector('#preview a[href$=\"mhtml\"]').click()"); time.sleep(1.5)
        check('「開かない」: 開かない', opened, [])
        print('RESULT', sum(results), '/', len(results), flush=True)
    except Exception:
        import traceback; traceback.print_exc()
    os._exit(0)


threading.Thread(target=drive, daemon=True).start()
webview.start()
