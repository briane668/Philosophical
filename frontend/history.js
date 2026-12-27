// Past conversations. Kept in this browser only, so a reload never loses them.
const chats = (() => {
  const el = id => document.getElementById(id);
  const key = 'agora-chats-v1:' + new URL('.', location.href).pathname, MAX = 60;
  const status = el('historyStatus'), note = el('historyNote'), list = el('historyList');
  const text = value => typeof value === 'string';
  const valid = c => c && text(c.id) && text(c.at) && Array.isArray(c.items) && c.items.length && c.items.every(i =>
    i && text(i.message) && text(i.result?.status) && Array.isArray(i.result.answer) && i.result.answer.every(a => text(a?.text) && Array.isArray(a.evidence_ids)) &&
    Array.isArray(i.result.citations));
  function check(data) {
    if (!data || typeof data.on !== 'boolean' || !Array.isArray(data.chats) || !data.chats.every(valid)) throw new Error('chats');
    return data;
  }
  function load() {
    const raw = localStorage.getItem(key);
    return raw === null ? {on:true, chats:[]} : check(JSON.parse(raw));
  }
  // Always re-read so that another open tab is not overwritten. Old chats make way when space runs out.
  function store(data) {
    data.chats = data.chats.slice(-MAX);
    for (;;) {
      try { return localStorage.setItem(key, JSON.stringify(data)); }
      catch (e) { if (data.chats.length < 2) throw e; data.chats.shift(); }
    }
  }
  // The open conversation belongs to this tab and survives a reload.
  let shown = null;
  function remember(id) {
    shown = id;
    try { if (id) sessionStorage.setItem(key, id); else sessionStorage.removeItem(key); } catch { /* this page only */ }
    draw();
  }
  function current() {
    try { return load().chats.find(c => c.id === sessionStorage.getItem(key)); } catch { return undefined; }
  }
  function save(id, items) {
    try {
      const data = load();
      if (!data.on) return;
      data.chats = data.chats.filter(c => c.id !== id);
      data.chats.push({id, at:new Date().toISOString(), items});
      store(data);
      remember(id);
    } catch { /* The conversation continues even when it cannot be kept. */ }
  }
  function group(at) {
    const start = new Date();
    start.setHours(0,0,0,0);
    const days = (start - new Date(at)) / 864e5;
    return days <= 0 ? '今天' : days <= 1 ? '昨天' : days <= 7 ? '過去七天' : '更早';
  }
  function draw() {
    list.replaceChildren();
    status.textContent = '';
    let data;
    try { data = load(); } catch {
      status.textContent = '對話紀錄已損壞或瀏覽器不允許儲存。原有資料沒有更動，可以在設定刪除全部對話，重新開始。';
      return;
    }
    el('historyOn').checked = data.on;
    let last;
    for (const chat of [...data.chats].reverse()) {
      const title = chat.items[0].message, when = group(chat.at);
      if (when !== last) {
        const heading = document.createElement('small');
        heading.textContent = last = when;
        list.append(heading);
      }
      const row = document.createElement('div'), open = document.createElement('button'), remove = document.createElement('button');
      open.textContent = open.title = title;
      open.className = 'openChat';
      if (chat.id === shown) open.setAttribute('aria-current','true');
      open.onclick = () => chats.onopen(chat);
      remove.textContent = '×';
      remove.setAttribute('aria-label','刪除：' + title.slice(0,30));
      remove.onclick = () => {
        if (!confirm('刪除這段對話？無法復原。\n' + title.slice(0,40))) return;
        try { const d = load(); d.chats = d.chats.filter(c => c.id !== chat.id); store(d); chats.onremove(chat.id); draw(); }
        catch { status.textContent = '無法刪除，請檢查網站權限。'; }
      };
      row.append(open,remove);
      list.append(row);
    }
  }
  el('historyOn').onchange = () => {
    const on = el('historyOn').checked;
    try { const d = load(); d.on = on; store(d); note.textContent = on ? '之後的對話會保存。' : '之後的對話不會保存。已有的紀錄仍在列表裡。'; }
    catch { el('historyOn').checked = !on; note.textContent = '無法儲存設定。'; }
  };
  el('historyErase').onclick = () => {
    if (!confirm('刪除所有對話紀錄？無法復原。')) return;
    try { localStorage.removeItem(key); note.textContent = '已全部刪除。'; chats.onremove(null); draw(); }
    catch { note.textContent = '瀏覽器無法刪除，請清除此網站資料。'; }
  };
  window.addEventListener('storage', e => { if (e.key === key || e.key === null) draw(); });

  // The sidebar: a column on wide screens that stays as the user left it, a drawer on narrow ones.
  const narrow = matchMedia('(max-width: 820px)'), slot = 'agora-side-v1:' + new URL('.', location.href).pathname;
  let folded = false;
  try { folded = localStorage.getItem(slot) === 'closed'; } catch { /* keep the default */ }
  function side(open) {
    document.body.classList.toggle('folded',!open && !narrow.matches);
    document.body.classList.toggle('drawer',open && narrow.matches);
    el('history').setAttribute('aria-expanded',open);
  }
  function toggle(open) {
    if (!narrow.matches) {
      folded = !open;
      try { if (open) localStorage.removeItem(slot); else localStorage.setItem(slot,'closed'); } catch { /* this visit only */ }
    }
    side(open);
    el(open ? 'sideClose' : 'history').focus();
  }
  const tuck = () => { if (narrow.matches) side(false); };
  narrow.onchange = () => side(!narrow.matches && !folded);
  narrow.onchange();
  el('history').onclick = () => toggle(true);
  el('sideClose').onclick = el('shade').onclick = () => toggle(false);
  // Choosing anything in the drawer puts it away, except deleting a chat.
  el('side').addEventListener('click', e => { if (e.target.closest('#newChat,.openChat,.sideLinks>*')) tuck(); });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && document.body.classList.contains('drawer')) toggle(false);
  });
  draw();
  return {current,save,remember,load};
})();
