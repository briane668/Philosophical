// Past conversations. Kept in this browser only, so a reload never loses them.
const chats = (() => {
  const el = id => document.getElementById(id);
  const key = 'agora-chats-v1:' + new URL('.', location.href).pathname, MAX = 60;
  const panel = el('historyPanel'), status = el('historyStatus'), list = el('historyList');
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
  function remember(id) {
    try { if (id) sessionStorage.setItem(key, id); else sessionStorage.removeItem(key); } catch { /* this page only */ }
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
  function draw() {
    list.replaceChildren();
    let data;
    try { data = load(); } catch {
      status.textContent = '對話紀錄已損壞或瀏覽器不允許儲存。原有資料沒有更動，可以按全部刪除重新開始。';
      return;
    }
    el('historyOn').checked = data.on;
    for (const chat of [...data.chats].reverse()) {
      const row = document.createElement('div'), open = document.createElement('button'), date = document.createElement('small'), remove = document.createElement('button');
      open.textContent = chat.items[0].message;
      open.className = 'openChat';
      open.onclick = () => { panel.close(); chats.onopen(chat); };
      date.textContent = new Date(chat.at).toLocaleString('zh-TW',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}) + '　' + chat.items.length + ' 次問答';
      remove.textContent = '刪除';
      remove.setAttribute('aria-label','刪除：' + chat.items[0].message.slice(0,30));
      remove.onclick = () => {
        try { const d = load(); d.chats = d.chats.filter(c => c.id !== chat.id); store(d); chats.onremove(chat.id); draw(); }
        catch { status.textContent = '無法刪除，請檢查網站權限。'; }
      };
      row.append(open,remove,date);
      list.append(row);
    }
    if (!data.chats.length) list.textContent = '還沒有對話紀錄。';
  }
  el('history').onclick = () => { status.textContent = ''; draw(); panel.showModal(); };
  el('historyClose').onclick = () => panel.close();
  el('historyOn').onchange = () => {
    const on = el('historyOn').checked;
    try { const d = load(); d.on = on; store(d); status.textContent = on ? '之後的對話會保存。' : '之後的對話不會保存。已有的紀錄仍在這裡。'; }
    catch { el('historyOn').checked = !on; status.textContent = '無法儲存設定。'; }
  };
  el('historyErase').onclick = () => {
    if (!confirm('刪除所有對話紀錄？無法復原。')) return;
    try { localStorage.removeItem(key); status.textContent = '已全部刪除。'; chats.onremove(null); draw(); }
    catch { status.textContent = '瀏覽器無法刪除，請清除此網站資料。'; }
  };
  return {current,save,remember,load};
})();
