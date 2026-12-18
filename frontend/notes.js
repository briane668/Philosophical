(() => {
  const prefix = 'agora-notes:' + new URL('.', location.href).pathname + ':' + library.source.edition_id + ':';
  const entries = new Map(library.rows.map(row => [row[0] + '-' + row[1],row]));
  const label = ([book, paragraph,, item]) =>
    (item?.practice.title || '沉思錄') + ' · 第 ' + book + ' 卷第 ' + paragraph + ' 段';
  function node(parent, tag, text, cls = '') {
    const child = document.createElement(tag);
    child.className = cls;
    child.textContent = text;
    parent.append(child);
    return child;
  }
  const panel = node(document.body,'dialog','');
  panel.id = 'notes';
  panel.setAttribute('aria-labelledby','notesHeading');
  const close = node(panel,'button','關閉','dismiss');
  const heading = node(panel,'h2','');
  heading.id = 'notesHeading';
  const content = node(panel,'div','');
  const status = node(panel,'p','');
  status.setAttribute('role','status');
  node(panel,'small','只保存在此瀏覽器，未加密，不會傳給模型。清除網站資料會一併刪除收藏。');
  let dirty = false;
  const discard = () => !dirty || confirm('放棄尚未儲存的修改？');
  panel.oncancel = e => { if (!discard()) e.preventDefault(); };
  close.onclick = () => { if (discard()) panel.close(); };
  panel.onclose = () => { content.replaceChildren(); dirty = false; };
  function start(title) {
    dirty = false;
    heading.textContent = title;
    content.replaceChildren();
    status.textContent = '';
    if (!panel.open) panel.showModal();
    panel.scrollTop = 0;
  }
  function readNote(id) {
    const raw = localStorage.getItem(prefix + id);
    if (raw === null) return null;
    const record = JSON.parse(raw);
    if (typeof record.note !== 'string' || !Number.isFinite(record.time)) throw new Error();
    return record;
  }
  function list(message = '') {
    start('我的收藏');
    const search = node(content,'input','');
    search.type = 'search';
    search.placeholder = '搜尋筆記、主題或英文原文';
    search.setAttribute('aria-label','搜尋收藏');
    search.autocomplete = 'off';
    const results = node(content,'div','','savedRows');
    const saved = [];
    try {
      for (const [id,row] of entries) {
        const record = readNote(id);
        if (record) saved.push({id,row,...record});
      }
    } catch {
      status.textContent = '部分收藏無法讀取，請檢查瀏覽器儲存權限或資料。';
      return;
    }
    saved.sort((a,b) => b.time-a.time);
    function render() {
      results.replaceChildren();
      const term = search.value.trim().toLowerCase();
      for (const {id,row,note} of saved) {
        if (![label(row),row[2],row[3]?.ai_translation || '',note].some(s => s.toLowerCase().includes(term))) continue;
        const button = node(results,'button',label(row));
        node(button,'span',note || row[3]?.ai_translation || row[2]);
        button.onclick = () => edit(id);
      }
      if (!results.childElementCount) node(results,'p',saved.length ? '沒有符合的收藏。' : '在對話中查閱原典，或打開閱讀頁，選「收藏與筆記」保存段落。');
    }
    search.oninput = render;
    render();
    status.textContent = message;
    search.focus();
  }
  function edit(id) {
    const row = entries.get(id);
    if (!row) return;
    start(label(row));
    let original;
    try { original = readNote(id); }
    catch { status.textContent = '無法讀取筆記，請檢查瀏覽器儲存權限或資料。'; return; }
    const excerpt = node(content,'div','','noteQuote');
    if (row[3]) node(excerpt,'p',row[3].ai_translation,'meaning');
    node(excerpt,'p',row[3]?.quote || row[2]);
    const link = node(content,'a','閱讀完整段落 ↗');
    link.href = 'reader.html#' + id;
    link.target = '_blank';
    link.rel = 'noopener';
    const field = node(content,'label','我的反思');
    const text = node(field,'textarea','');
    text.rows = 5;
    text.maxLength = 4000;
    text.placeholder = '寫下想法，或留空只收藏原文';
    text.value = original?.note || '';
    text.autocomplete = 'off';
    text.oninput = () => { dirty = text.value !== (original?.note || ''); status.textContent = ''; };
    const actions = node(content,'div','','noteActions');
    const save = node(actions,'button',original ? '儲存修改' : '儲存收藏','primary');
    node(actions,'button','全部收藏').onclick = () => { if (discard()) list(); };
    function change(remove) {
      try {
        const current = readNote(id);
        if (current?.time !== original?.time || current?.note !== original?.note) {
          status.textContent = '另一個分頁已更新此段。請先複製草稿，再重新開啟收藏。';
          return;
        }
        if (remove) localStorage.removeItem(prefix + id);
        else localStorage.setItem(prefix + id,JSON.stringify({note:text.value,time:Date.now()}));
      } catch {
        status.textContent = '操作失敗，請檢查網站儲存權限及可用空間。';
        return;
      }
      list(remove ? '已移除收藏與筆記。' : '已儲存。');
    }
    save.onclick = () => change(false);
    if (original) node(actions,'button','移除收藏').onclick = () => {
      if (confirm('移除此段收藏及筆記？此操作無法復原。')) change(true);
    };
    text.focus();
  }
  document.getElementById('annotate').onclick = e => edit(e.currentTarget.dataset.passage);
  document.getElementById('notebook').onclick = () => list();
})();
