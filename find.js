// 検索・置換。編集欄（CodeMirror）に対して働く。表示は ui.html が持つ部品を受け取る。
//
// - 一致は全てハイライトし、「n / 全部で m 件」を出す。
// - 正規表現を使えるときの置換後の文字列では $1 $& $$ を使える（使わないときは書いたとおりに置換）。
// - すべて置換は1回の取り消しで元に戻る。
// - 長さ0の一致（^ だけなど）は無かったことにする（置換で文書が壊れやすいため）。
const MdFind = (() => {
  const CAP = 10000;                      // 数える上限（巨大な文書でも固まらないように）

  function build(query, caseSensitive, useRegex) {
    if (!query) return { re: null };
    try {
      const src = useRegex ? query : query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
      return { re: new RegExp(src, 'gm' + (caseSensitive ? '' : 'i')) };
    } catch (e) {
      return { re: null, error: String(e.message || e).replace(/^Invalid regular expression: /, '') };
    }
  }

  function matchesOf(text, re) {
    const out = []; re.lastIndex = 0; let m;
    while ((m = re.exec(text))) {
      if (m[0].length === 0) { re.lastIndex++; continue; }
      out.push({ index: m.index, length: m[0].length, m });
      if (out.length >= CAP) break;
    }
    return out;
  }

  function expand(repl, m, useRegex) {
    if (!useRegex) return repl;
    return repl.replace(/\$(\$|&|\d{1,2})/g, (s, d) => d === '$' ? '$' : d === '&' ? m[0] : (m[+d] === undefined ? '' : m[+d]));
  }

  // 文字列に対する、検索と置換（画面に依存しない）。置換セットが使う。長さ 0 の一致は、無かったことにする（create の replaceAll と同じ）。
  const REPLACE_CAP = 200000;
  function replaceText(text, query, repl, caseSensitive, useRegex) {
    const b = build(query, caseSensitive, useRegex);
    if (b.error) return { text, count: 0, error: b.error };
    if (!b.re) return { text, count: 0 };
    const re = b.re; re.lastIndex = 0;
    let out = '', last = 0, n = 0, m;
    while ((m = re.exec(text))) {
      if (m[0].length === 0) { re.lastIndex++; continue; }
      out += text.slice(last, m.index) + expand(repl, m, useRegex);
      last = m.index + m[0].length;
      if (++n >= REPLACE_CAP) return { text, count: 0, error: '一致が多すぎます（' + REPLACE_CAP + ' 件以上）' };
    }
    return { text: out + text.slice(last), count: n };
  }

  // ---- プレビュー画面への反映（Viewer の検索と同じ方法）
  // プレビューに出ている文字を1本につなぎ、一致を <mark class="find-hit"> で囲む。閉じたら元に戻す。
  // 編集欄の文字（Markdown の記号を含む）ではなく、画面に出ている文字を探すので、件数は編集欄と同じとは限らない。
  const PV_BLOCKS = 'p,li,ul,ol,h1,h2,h3,h4,h5,h6,td,th,tr,table,pre,blockquote,div,section,figure,figcaption,summary,details,dt,dd,dl,hr,body';
  function pvCollect(root) {
    const nodes = []; let text = '', lastBlock = null;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
      acceptNode(n) {
        const p = n.parentElement;
        if (!p || !n.nodeValue) return NodeFilter.FILTER_REJECT;
        if (p.closest('svg, script, style, noscript, .katex')) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    while (walker.nextNode()) {
      const node = walker.currentNode;
      const block = node.parentElement.closest(PV_BLOCKS);
      if (lastBlock !== null && block !== lastBlock) text += '\n';      // ブロックの境目をまたぐ一致を出さない
      nodes.push({ node, start: text.length });
      text += node.nodeValue;
      lastBlock = block;
    }
    return { text, nodes };
  }
  function pvHighlight(nodes, matches) {
    const marks = [];
    for (let k = matches.length - 1; k >= 0; k--) {               // 後ろから処理すると、前の位置がずれない
      const { index, length } = matches[k], end = index + length;
      for (let i = nodes.length - 1; i >= 0; i--) {
        const { node, start } = nodes[i], stop = start + node.nodeValue.length;
        if (stop <= index || start >= end) continue;
        const a = Math.max(index, start) - start, b = Math.min(end, stop) - start;
        if (b < node.nodeValue.length) node.splitText(b);
        const target = a > 0 ? node.splitText(a) : node;
        const mark = document.createElement('mark');
        mark.className = 'find-hit';
        target.parentNode.insertBefore(mark, target);
        mark.appendChild(target);
        marks.push(mark);
      }
    }
    return marks;
  }

  function create(cm, ui) {
    let overlay = null, list = [], timer = null, lastError = null, pvMarks = [], curMark = null;

    function clearPreview() {
      const touched = new Set();
      for (const m of pvMarks) {
        const p = m.parentNode;
        if (!p) continue;
        while (m.firstChild) p.insertBefore(m.firstChild, m);
        p.removeChild(m);
        touched.add(p);
      }
      touched.forEach(p => p.normalize());
      pvMarks = [];
    }
    // いま選んでいる一致だけを、色と枠で目立たせる（Viewer と同じ）。編集欄と、プレビューの両方
    function clearCurrent() {
      if (curMark) { curMark.clear(); curMark = null; }
      pvMarks.forEach(m => m.classList.remove('cur'));
    }
    function setCurrent() {
      clearCurrent();
      if (ui.bar.hidden) return;
      const i = currentIndex();
      if (i < 0) return;
      const it = list[i];
      curMark = cm.markText(cm.posFromIndex(it.index), cm.posFromIndex(it.index + it.length), { className: 'cm-search-cur' });
      // プレビューでは、同じ文字の一致のうち、編集欄で同じ順番のものを選ぶ（件数が違っても、ずれにくいように）
      const key = t => t.toLowerCase();
      const k = key(cm.getRange(cm.posFromIndex(it.index), cm.posFromIndex(it.index + it.length)));
      let ord = 0; const all = cm.getValue();
      for (let j = 0; j < i; j++) if (key(all.substr(list[j].index, list[j].length)) === k) ord++;
      // pvMarks は後ろの一致から作ってあるので、文書の順に並べ直し、一致ごとに、最初の <mark> だけ数える
      const ordered = pvMarks.filter(m => m.isConnected).sort((a, b) => (a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING) ? -1 : 1);
      const same = ordered.filter(m => key(m.textContent) === k);
      const pick = same[Math.min(ord, same.length - 1)];
      if (pick) pick.classList.add('cur');
    }
    // 検索バーが開いていて、語があるときだけ、プレビューに印を付ける。プレビューが描き直されたら、呼び直す
    function syncPreview() {
      clearPreview();
      const root = ui.preview && ui.preview();
      if (!root || ui.bar.hidden) return;
      const o = opts(), b = build(o.q, o.cs, o.re);
      if (!b.re) return;
      const { text, nodes } = pvCollect(root);
      pvMarks = pvHighlight(nodes, matchesOf(text, b.re));
      setCurrent();
    }

    const opts = () => ({ q: ui.q.value, cs: ui.cs.checked, re: ui.re.checked });
    function setOverlay(re) {
      if (overlay) cm.removeOverlay(overlay);
      overlay = null;
      if (!re) return;
      const r = new RegExp(re.source, re.flags);
      overlay = { token(stream) {
        r.lastIndex = stream.pos;
        const m = r.exec(stream.string);
        if (m && m.index === stream.pos) { stream.pos += m[0].length || 1; return 'searching'; }
        if (m) stream.pos = m.index; else stream.skipToEnd();
      } };
      cm.addOverlay(overlay);
    }

    // 検索語・文書が変わったら、一致の一覧とハイライトを作り直す
    function refresh() {
      clearTimeout(timer);
      const o = opts(), b = build(o.q, o.cs, o.re);
      lastError = b.error || null;
      list = b.re ? matchesOf(cm.getValue(), b.re) : [];
      setOverlay(b.re);
      updateCount();
      ui.q.classList.toggle('bad', !!b.error);
      syncPreview();
    }
    const schedule = () => { clearTimeout(timer); timer = setTimeout(refresh, 150); };

    function currentIndex() {                  // いま選んでいる一致が何番目か（なければ -1）
      const from = cm.indexFromPos(cm.getCursor('from')), to = cm.indexFromPos(cm.getCursor('to'));
      return list.findIndex(x => x.index === from && x.index + x.length === to);
    }
    function updateCount(note) {
      let t;
      if (lastError) t = '正規表現が正しくありません';
      else if (!ui.q.value) t = '';
      else if (!list.length) t = '見つかりません';
      else {
        const i = currentIndex();
        t = (i >= 0 ? `${i + 1} / ` : '') + `${list.length}${list.length >= CAP ? '+' : ''} 件`;
      }
      ui.count.textContent = note ? `${t}（${note}）` : t;
      ui.count.classList.toggle('bad', !list.length && !!ui.q.value);
      setCurrent();
    }

    function select(item) {
      const from = cm.posFromIndex(item.index), to = cm.posFromIndex(item.index + item.length);
      cm.setSelection(from, to);
      cm.scrollIntoView({ from, to }, 90);
    }

    // dir: 1=次へ, -1=前へ
    function step(dir) {
      refresh();
      if (!list.length) return false;
      const from = cm.indexFromPos(cm.getCursor('from')), to = cm.indexFromPos(cm.getCursor('to'));
      let pick, wrapped = false;
      if (dir > 0) {
        pick = list.find(x => x.index >= to) || list.find(x => x.index >= from && x.index + x.length > to);
        if (!pick) { pick = list[0]; wrapped = true; }
      } else {
        for (let i = list.length - 1; i >= 0; i--) if (list[i].index + list[i].length <= from) { pick = list[i]; break; }
        if (!pick) { pick = list[list.length - 1]; wrapped = true; }
      }
      select(pick);
      updateCount(wrapped ? (dir > 0 ? '先頭に戻りました' : '末尾に戻りました') : '');
      return true;
    }

    function replaceOne() {
      refresh();
      const i = currentIndex();
      if (i < 0) { step(1); return 0; }       // まず次の一致へ。選んだものを確かめてから置換できる
      const item = list[i], o = opts();
      const text = expand(ui.r.value, item.m, o.re);
      cm.operation(() => cm.replaceRange(text, cm.posFromIndex(item.index), cm.posFromIndex(item.index + item.length)));
      refresh();
      step(1);
      return 1;
    }

    function replaceAll() {
      refresh();
      if (!list.length) return 0;
      const o = opts(), items = list.slice(), n = items.length;
      cm.operation(() => {                    // 後ろから置換すると、前の位置がずれない
        for (let k = items.length - 1; k >= 0; k--) {
          const it = items[k];
          cm.replaceRange(expand(ui.r.value, it.m, o.re), cm.posFromIndex(it.index), cm.posFromIndex(it.index + it.length));
        }
      });
      refresh();
      ui.count.textContent = `${n} 件を置換しました`;
      return n;
    }

    function open(withReplace) {
      ui.bar.hidden = false;
      ui.rrow.hidden = !withReplace;
      const sel = cm.getSelection();
      if (sel && !sel.includes('\n') && sel.length <= 200) ui.q.value = sel;
      ui.q.focus(); ui.q.select();
      refresh();
    }
    function close() {
      ui.bar.hidden = true;
      setOverlay(null); list = [];
      clearPreview(); clearCurrent();
      cm.focus();
    }
    const isOpen = () => !ui.bar.hidden;

    ui.q.addEventListener('input', schedule);
    ui.cs.addEventListener('change', refresh);
    ui.re.addEventListener('change', refresh);
    cm.on('change', () => { if (isOpen()) schedule(); });
    cm.on('cursorActivity', () => { if (isOpen()) updateCount(); });
    return { open, close, isOpen, step, replaceOne, replaceAll, refresh, syncPreview, count: () => list.length };
  }

  return { create, build, matchesOf, expand, replaceText };
})();
