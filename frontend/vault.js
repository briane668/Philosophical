const vault = (() => {
  const el = id => document.getElementById(id);
  const panel = el('preferences'), secret = el('secret'), phrase = el('phrase');
  const slot = 'agora-key-v1:' + new URL('.', location.href).pathname;
  let key = '', busy = false, saved, storage;
  const secure = isSecureContext && ['https:', 'http:'].includes(location.protocol);
  const encode = value => new TextEncoder().encode(value);
  async function derive(salt) {
    const base = await crypto.subtle.importKey('raw', encode(phrase.value), 'PBKDF2', false, ['deriveKey']);
    return crypto.subtle.deriveKey({name:'PBKDF2', salt, iterations:600000, hash:'SHA-256'},
      base, {name:'AES-GCM', length:256}, false, ['encrypt','decrypt']);
  }
  // Without a password the key is sealed by one this browser holds and never reveals.
  function deviceKey(create) {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(slot);
      request.onupgradeneeded = () => request.result.createObjectStore('keys');
      request.onerror = () => reject(request.error);
      request.onsuccess = async () => {
        const db = request.result;
        const run = (mode, act) => new Promise((ok, no) => {
          const r = act(db.transaction('keys',mode).objectStore('keys'));
          r.onsuccess = () => ok(r.result);
          r.onerror = () => no(r.error);
        });
        try {
          let found = await run('readonly',s => s.get('device'));
          if (!found && create) {
            found = await crypto.subtle.generateKey({name:'AES-GCM',length:256}, false, ['encrypt','decrypt']);
            await run('readwrite',s => s.put(found,'device'));
          }
          if (found) resolve(found); else reject(new Error('missing'));
        } catch (e) { reject(e); } finally { db.close(); }
      };
    });
  }
  const automatic = () => { try { return Boolean(JSON.parse(saved)?.device); } catch { return false; } };
  async function open(raw, wrap) {
    const {iv, data} = JSON.parse(raw);
    return new TextDecoder().decode(await crypto.subtle.decrypt({name:'AES-GCM', iv:new Uint8Array(iv)}, wrap, new Uint8Array(data)));
  }
  // Loads a remembered key when the page opens.
  async function restore() {
    try {
      saved = localStorage.getItem(slot);
      if (!secure || key || !automatic()) return;
      key = await open(saved, await deviceKey(false));
      personalModel(true);
    } catch { /* The settings panel explains what to do. */ }
  }
  function reset() {
    secret.value = phrase.value = el('feedback').textContent = '';
    el('persist').checked = true;
  }
  el('settings').onclick = () => {
    reset();
    try {
      saved = localStorage.getItem(slot);
      storage = Boolean(crypto.subtle);
    } catch { saved = null; storage = false; }
    el('entry').hidden = Boolean(key || saved || !secure);
    el('remember').hidden = el('entry').hidden || !storage;
    el('password').hidden = Boolean(key || !secure || (saved ? automatic() : !storage));
    el('phraseHint').textContent = saved ? '解鎖密碼' : '解鎖密碼（選填。共用電腦建議設定，至少 12 字元，每次開啟都要輸入）';
    el('forget').hidden = !saved;
    el('use').hidden = !secure || Boolean(saved && automatic());
    el('use').textContent = key ? (saved ? '鎖定' : '移除金鑰') : saved ? '解鎖並使用' : '使用金鑰';
    el('state').textContent = !secure ? '請用 HTTPS 或 localhost 開啟。' :
      key ? (!saved ? '金鑰已載入，只在本頁有效。' : automatic() ? '金鑰已載入，並記住在這台裝置。要換金鑰，請先刪除。' : '金鑰已載入。重新開啟時要輸入密碼。') :
      saved ? (automatic() ? '無法讀取已記住的金鑰，請刪除後重新貼上。' : '已上鎖。忘記密碼時可刪除後重新設定。') :
      '能使用這台裝置的人，也能用記住的金鑰聊天。送出第一則問題時才會驗證金鑰。';
    panel.showModal();
  };
  el('persist').onchange = () => { el('password').hidden = !el('persist').checked; };
  el('done').onclick = () => panel.close();
  panel.onclose = reset;
  panel.oncancel = e => { if (busy) e.preventDefault(); };
  function change(value) {
    key = value;
    reset();
    panel.close();
    personalModel(Boolean(key));
  }
  el('forget').onclick = () => {
    if (!confirm('從此裝置刪除金鑰？對話紀錄會保留。')) return;
    try { localStorage.removeItem(slot); saved = null; indexedDB.deleteDatabase(slot); }
    catch { el('feedback').textContent = '瀏覽器無法刪除，請清除此網站資料。'; return; }
    change('');
  };
  el('use').onclick = async () => {
    if (busy || !secure) return;
    if (key) return change('');
    let value = secret.value.trim();
    if (!saved && !/^sk-[\w-]{16,}$/.test(value)) {
      el('feedback').textContent = '請填入完整的 OpenAI API Key。';
      return;
    }
    const persist = !saved && storage && el('persist').checked;
    if ((saved || (persist && phrase.value)) && phrase.value.length < 12) {
      el('feedback').textContent = '請輸入至少 12 字元的解鎖密碼。';
      return;
    }
    busy = true;
    const controls = panel.querySelectorAll('button,input');
    controls.forEach(c => c.disabled = true);
    try {
      if (saved) {
        value = await open(saved, await derive(new Uint8Array(JSON.parse(saved).salt)));
      } else if (persist) {
        const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
        const bytes = await crypto.subtle.encrypt({name:'AES-GCM',iv}, phrase.value ? await derive(salt) : await deviceKey(true), encode(value));
        saved = JSON.stringify({...(phrase.value ? {salt:[...salt]} : {device:true}),iv:[...iv],data:[...new Uint8Array(bytes)]});
        try { localStorage.setItem(slot, saved); } catch (e) { saved = null; throw e; }
        // Ask the browser not to evict the key when space runs low.
        navigator.storage?.persist?.().catch(() => {});
      }
      change(value);
    } catch {
      el('feedback').textContent = saved ? '密碼錯誤或已存資料損壞。' : '無法保存，請取消勾選再試。';
    } finally {
      controls.forEach(c => c.disabled = false);
      busy = false;
    }
  };
  async function send(endpoint, body, signal, read) {
    if (!key || !secure) throw new ApiError('請先在設定載入個人金鑰。');
    try {
      const response = await fetch('https://api.openai.com/v1/' + endpoint, {
        method:'POST', credentials:'omit', cache:'no-store', redirect:'error', referrerPolicy:'no-referrer',
        headers:{Authorization:'Bearer ' + key,'Content-Type':'application/json'}, body:JSON.stringify(body), signal
      });
      if (!response.ok) throw new ApiError(({401:'請確認個人金鑰是否有效。',429:'請檢查額度或稍後再試。'})[response.status]
        || 'OpenAI 無法完成請求，HTTP ' + response.status);
      return read(await response.json());
    } catch (e) {
      if (e instanceof ApiError) throw e;
      throw new ApiError('未能取得 OpenAI 回覆，請檢查網路後再試一次。');
    }
  }
  return {
    restore,
    ready: () => Boolean(key && secure),
    generate: (body, signal) =>
      send('chat/completions', body, signal, r => JSON.parse(r.choices[0].message.content)),
    embed: ({model, dim}, text, signal) =>
      send('embeddings', {model, input:[text], dimensions:dim}, signal, r => r.data[0].embedding)
  };
})();
