// What the philosopher remembers. Kept in this browser only, and sent only along with a question.
const memory = (() => {
  const el = id => document.getElementById(id);
  const key = 'agora-memory-v1:' + new URL('.', location.href).pathname, MAX = 40;
  const bar = el('memoryBar'), panel = el('memoryPanel'), status = el('memoryStatus');
  const valid = n => n && typeof n.id === 'string' && n.id && n.id.length <= 60 && /^\d{4}-\d\d-\d\d$/.test(n.date) &&
    typeof n.text === 'string' && n.text.trim() && n.text.length <= 80;
  function check(data) {
    if (!data || typeof data.on !== 'boolean' || !Array.isArray(data.notes) || !data.notes.every(valid)) throw new Error('memory');
    return {on:data.on, notes:data.notes.map(({id,date,text}) => ({id,date,text})).slice(-MAX)};
  }
  function load() {
    const raw = localStorage.getItem(key);
    return raw === null ? {on:false, notes:[]} : check(JSON.parse(raw));
  }
  // Always re-read so that another open tab is not overwritten.
  function update(change) {
    const data = load();
    change(data);
    localStorage.setItem(key, JSON.stringify(check(data)));
    draw();
    return data;
  }
  function attempt(change, done = '') {
    try { update(change); status.textContent = done; return true; }
    catch { status.textContent = '無法儲存，請檢查瀏覽器空間或網站權限。原有筆記沒有更動。'; return false; }
  }
  // Notes to send with a question, or null when memory is off or unreadable.
  function notes() {
    try { const data = load(); return data.on ? data.notes : null; } catch { return null; }
  }
  // Returns a function that takes the note back, or null when nothing was saved.
  function keep(note, sent) {
    const old = note.replaces === null ? null : sent[note.replaces];
    const added = {id:crypto.randomUUID?.() || Date.now() + '-' + Math.random(), date:desk.day(), text:note.text};
    try {
      if (!notes()) return null;
      let removed = null;
      update(data => {
        // Leave a note alone if it was edited or deleted while waiting.
        const i = data.notes.findIndex(n => n.id === old?.id && n.text === old.text);
        if (i >= 0) [removed] = data.notes.splice(i,1);
        data.notes.push(added);
      });
      return () => attempt(data => {
        const i = data.notes.findIndex(n => n.id === added.id);
        if (i >= 0) data.notes.splice(i,1,...(removed ? [removed] : []));
      });
    } catch { return null; }
  }
  function draw() {
    let data;
    const list = el('memoryList');
    try { data = load(); } catch {
      bar.textContent = '記憶：無法讀取';
      list.textContent = '';
      status.textContent = '記憶資料已損壞或瀏覽器不允許儲存。原有資料沒有更動，可以按全部刪除重新開始。';
      return;
    }
    bar.textContent = '記憶：' + (!data.on ? '關' : data.notes.length ? data.notes.length + ' 則' : '開');
    el('memoryOn').checked = data.on;
    list.replaceChildren();
    for (const n of [...data.notes].reverse()) {
      const row = document.createElement('div'), date = document.createElement('small');
      const input = document.createElement('input'), remove = document.createElement('button');
      date.textContent = n.date;
      input.value = n.text;
      input.maxLength = 80;
      input.setAttribute('aria-label','筆記內容');
      input.onchange = () => {
        const value = input.value.trim();
        if (!value) { input.value = n.text; return; }
        attempt(d => { const x = d.notes.find(x => x.id === n.id); if (x) x.text = value; },'已修改。');
      };
      remove.textContent = '刪除';
      remove.onclick = () => attempt(d => { d.notes = d.notes.filter(x => x.id !== n.id); },'已刪除。');
      row.append(date,input,remove);
      list.append(row);
    }
    if (!data.notes.length) list.textContent = '還沒有筆記。';
    // How he should speak is worth remembering, but is not a topic to resume.
    memory.onchange?.(data.on ? data.notes.filter(n => !n.text.startsWith('希望')).at(-1) : null);
  }
  bar.onclick = () => { status.textContent = ''; draw(); panel.showModal(); };
  el('memoryClose').onclick = () => panel.close();
  el('memoryOn').onchange = async () => {
    const on = el('memoryOn').checked;
    if (!attempt(d => { d.on = on; },on ? '已開啟。' : '已關閉。筆記仍留在這裡，不會再使用或新增。')) el('memoryOn').checked = !on;
    // Ask the browser not to evict the notes when space runs low.
    else if (on) try { await navigator.storage?.persist?.(); } catch { /* best effort */ }
  };
  el('memoryErase').onclick = () => {
    if (!confirm('刪除哲人記得的所有事？無法復原。「關於我」不受影響。')) return;
    try { localStorage.removeItem(key); status.textContent = '已全部刪除，記憶已關閉。'; draw(); }
    catch { status.textContent = '瀏覽器無法刪除，請清除此網站資料。'; }
  };
  el('memoryExport').onclick = () => {
    try {
      desk.download('agora-memory-' + desk.day() + '.json',new Blob([JSON.stringify(load(),null,1)],{type:'application/json'}));
      status.textContent = '備份已下載。檔案未加密，請妥善保管。';
    } catch { status.textContent = '無法讀取記憶，未匯出。'; }
  };
  el('memoryImport').onclick = () => el('memoryFile').click();
  el('memoryFile').onchange = async () => {
    const [file] = el('memoryFile').files;
    if (!file) return;
    try {
      if (file.size > 1e6) throw new Error('size');
      const incoming = check(JSON.parse(await file.text())).notes;
      update(d => {
        const known = new Set(d.notes.map(n => n.id));
        d.notes = [...d.notes,...incoming.filter(n => !known.has(n.id))].sort((a,b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0);
      });
      status.textContent = '匯入完成。';
    } catch { status.textContent = '這不是有效的記憶備份，或空間不足。原有筆記沒有更動。'; }
    el('memoryFile').value = '';
  };
  // A self-description the user writes. Sent with every question until it is cleared.
  const slot = 'agora-about-v1:' + new URL('.', location.href).pathname, field = el('aboutMe');
  function about() {
    try { return (localStorage.getItem(slot) || '').trim().slice(0,600); } catch { return ''; }
  }
  field.value = about();
  field.onchange = () => {
    const value = field.value.trim();
    try {
      if (value) localStorage.setItem(slot,value); else localStorage.removeItem(slot);
      status.textContent = value ? '「關於我」已儲存。' : '「關於我」已清空。';
    } catch { status.textContent = '無法儲存，請檢查瀏覽器空間或網站權限。'; }
  };
  window.addEventListener('storage', e => { if (e.key === key || e.key === null) draw(); });
  return {notes,keep,draw,load,about};
})();
