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
  function reset() {
    secret.value = phrase.value = el('feedback').textContent = '';
    el('persist').checked = false;
  }
  el('settings').onclick = () => {
    reset();
    try {
      saved = localStorage.getItem(slot);
      storage = Boolean(crypto.subtle);
    } catch { saved = null; storage = false; }
    el('entry').hidden = Boolean(key || saved || !secure);
    el('remember').hidden = el('entry').hidden || !storage;
    el('password').hidden = Boolean(key || !saved || !secure);
    el('forget').hidden = !saved;
    el('use').hidden = !secure;
    el('use').textContent = key ? (saved ? '鎖定' : '移除金鑰') : saved ? '解鎖並使用' : '使用金鑰';
    el('state').textContent = !secure ? '請用 HTTPS 或 localhost 開啟。' :
      key ? '個人金鑰已載入。重新整理會清除記憶體中的金鑰。' :
      saved ? '已上鎖。忘記密碼時可刪除後重新設定。' :
      '預設僅本頁有效，送出第一則問題時才驗證。變更金鑰會清空對話。';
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
    if (!confirm('從此裝置刪除加密金鑰並清空本頁對話？')) return;
    try { localStorage.removeItem(slot); }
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
    if ((saved || el('persist').checked) && phrase.value.length < 12) {
      el('feedback').textContent = '請輸入至少 12 字元的解鎖密碼。';
      return;
    }
    busy = true;
    const controls = panel.querySelectorAll('button,input');
    controls.forEach(c => c.disabled = true);
    try {
      if (saved) {
        const {salt, iv, data} = JSON.parse(saved);
        value = new TextDecoder().decode(await crypto.subtle.decrypt(
          {name:'AES-GCM', iv:new Uint8Array(iv)}, await derive(new Uint8Array(salt)), new Uint8Array(data)));
      } else if (el('persist').checked) {
        const salt = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12));
        const bytes = await crypto.subtle.encrypt({name:'AES-GCM',iv}, await derive(salt), encode(value));
        localStorage.setItem(slot, JSON.stringify({salt:[...salt],iv:[...iv],data:[...new Uint8Array(bytes)]}));
      }
      change(value);
    } catch {
      el('feedback').textContent = saved ? '密碼錯誤或已存資料損壞。' : '無法加密保存，請取消勾選再試。';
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
    ready: () => Boolean(key && secure),
    generate: (body, signal) =>
      send('chat/completions', body, signal, r => JSON.parse(r.choices[0].message.content)),
    embed: ({model, dim}, text, signal) =>
      send('embeddings', {model, input:[text], dimensions:dim}, signal, r => r.data[0].embedding)
  };
})();
