const $ = selector => document.querySelector(selector);
const log = $('#log'), input = $('#question'), send = $('#send'), dialog = $('dialog');
const picker = $('#model'), consent = $('#consent');
let models = [], available = false;
function selectModel() {
  const model = models.find(m => m.id === picker.value);
  const locked = model.id === 'personal' && !vault.ready();
  consent.checked = false;
  // Loading a personal key is the consent, as stated beside the key field.
  $('#permission').hidden = !model.cloud || model.id === 'personal';
  $('#needKey').hidden = !locked;
  $('#mode').textContent = !available ? '原典暫時無法讀取' : '';
  update();
}
picker.onchange = () => {
  $('#clear').click();
  selectModel();
  if (!$('#permission').hidden) consent.focus();
};
consent.onchange = update;
let historyTurns = [], active, ready = false;
function add(parent, tag, text, className = '') {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  parent.append(element);
  return element;
}
class ApiError extends Error {}

async function api(url, options) {
  if (/^sources\/(local|epictetus|seneca)-/.test(url)) return device.source(url.slice(8));
  if (url === 'chat' && (window.staticEdition || picker.value === 'personal'))
    return device.chat(JSON.parse(options.body), options.signal);
  let response;
  try {
    response = await fetch('/api/' + url, options);
  } catch {
    throw new ApiError('連線失敗，請確認服務仍在執行，並從 Codespaces 的連接埠 8000 重新開啟頁面。');
  }
  if (!response.ok) {
    const hint = {
      401: '請重新登入開發環境並開啟預覽。',
      403: '請確認預覽存取權及雲端資料傳送同意。',
      404: '服務路徑或模型已變更，請重新整理頁面。',
      422: '訊息或歷史紀錄格式不符，請開啟新對話。',
      429: '服務忙碌或提問過於頻繁，請稍後再試。',
      502: '閘道無法取得正常回應，請確認後端仍在執行。',
      503: '服務暫時無法使用。',
      504: '閘道等待逾時，請先確認後端狀態。'
    }[response.status] || '請檢查後端服務狀態。';
    throw new ApiError('HTTP ' + response.status + ' · ' + hint);
  }
  if (response.headers.get('content-type')?.includes('text/html')) {
    throw new ApiError('收到網頁而非對話資料，請重新登入並由連接埠 8000 開啟預覽。');
  }
  try {
    return await response.json();
  } catch {
    throw new ApiError('無法解析服務回應，請確認前後端版本一致。');
  }
}
async function init() {
  try {
    const [health, profiles, options] = window.staticEdition ?
      [{status:'ok'},[{bio:library.bio}],[]] :
      await Promise.all([api('health'), api('philosophers'), api('models')]);
    $('#bio').textContent = profiles[0].bio;
    available = health.status === 'ok';
    models = [...options, {id:'personal', name:'個人金鑰 · gpt-6-luna', semantic:true, cloud:true, available:true}];
    for (const model of models) {
      const label = (model.id === 'personal' ? '' : model.cloud ? 'OpenAI · ' : 'Ollama · ') + model.name;
      const option = add(picker, 'option', label);
      option.value = model.id;
    }
    picker.value = models[0].id;
    $('.models').hidden = models.length === 1;
    ready = true;
    selectModel();
    const last = chats.current();
    if (last) restore(last);
    await vault.restore();
  } catch {
    $('#mode').textContent = '連線失敗，請重新整理';
  }
}
const locator = c => c.locator.label ? c.author + '《' + c.work + '》' + c.locator.label : '《' + c.work + '》第 ' + c.locator.book + ' 卷 · 本版第 ' + c.locator.paragraph + ' 段';
const wide = matchMedia('(min-width: 1040px)');
wide.onchange = () => dialog.close();
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && dialog.open && !document.querySelector('dialog:modal') && wide.matches) dialog.close();
});
async function read(c) {
  // The reader, notes and picture card cover the Meditations only.
  const outside = Boolean(c.locator.label);
  $('.sourceActions').hidden = $('#continue').hidden = outside;
  $('#card').onclick = async () => {
    $('#card').disabled = true;
    try {
      await desk.share({book:c.locator.book, paragraph:c.locator.paragraph, quote:c.original_excerpt, translation:c.ai_translation});
    } catch { alert('無法產生圖片，請重新整理後再試。'); }
    $('#card').disabled = false;
  };
  $('#annotate').dataset.passage = c.locator.book + '-' + c.locator.paragraph;
  $('#title').textContent = locator(c);
  $('#translation').textContent = c.ai_translation || '此段暫無譯意';
  $('#excerpt').textContent = c.original_excerpt;
  $('#edition').textContent = c.author + ' · ' + c.translator + ' 英譯 · ' + c.edition;
  $('#link').href = c.source_url;
  $('#continue').href = (window.staticEdition ? 'reader.html#' : '/reader.html#') + c.locator.book + '-' + c.locator.paragraph;
  $('details').open = false;
  const context = $('#context');
  context.textContent = '讀取中…';
  context.dataset.id = c.chunk_id;
  if (!dialog.open) {
    if (wide.matches) dialog.show();
    else dialog.showModal();
  }
  dialog.scrollTop = 0;
  try {
    const source = await api('sources/' + encodeURIComponent(c.chunk_id));
    if (context.dataset.id !== c.chunk_id) return;
    context.replaceChildren();
    for (const row of [source.context[0], source, source.context[1]]) {
      if (!row) continue;
      const line = add(context, 'p', outside ? '' : row.locator.paragraph + ' · ', row === source ? 'current' : '');
      const start = row === source ? row.original_excerpt.indexOf(c.original_excerpt) : -1;
      if (start < 0) line.append(row.original_excerpt);
      else {
        line.append(row.original_excerpt.slice(0, start));
        add(line, 'mark', c.original_excerpt);
        line.append(row.original_excerpt.slice(start + c.original_excerpt.length));
      }
    }
  } catch {
    if (context.dataset.id === c.chunk_id) context.textContent = '上下文無法載入，請重新開啟。';
  }
}
function update() {
  $('#settings').disabled = Boolean(active);
  picker.disabled = !ready || Boolean(active);
  consent.disabled = Boolean(active);
  const allowed = $('#permission').hidden || consent.checked;
  for (const button of document.querySelectorAll('#ideas button')) button.disabled = !ready || !allowed;
  send.disabled = !ready || (!active && !input.value.trim());
  send.textContent = active ? '■' : '↑';
  send.setAttribute('aria-label', active ? '停止等待' : '送出');
  input.readOnly = Boolean(active);
}
function bottom() {
  $('#scroll').scrollTop = $('#scroll').scrollHeight;
}
// The conversation on screen, and what the model needs to know of it.
let chat = null, items = [];
const turns = () => items.flatMap(({message, result}) => [{role:'user', content:message},
  {role:'assistant', content:[...result.answer.map(a => a.text), result.follow_up_question].join('\n').trim().slice(0,2400)}]).slice(-16);
// `sent` holds the memory notes for a fresh reply and is undefined for a restored one.
function show(article, message, result, sent) {
  article.replaceChildren();
  add(article, 'small', result.status === 'ok' ? '斯多葛哲人' :
    ({safety_support:'安全支持', about:'斯多葛哲人', insufficient_evidence:'沒有通過檢查', off_topic:'不在這裡的範圍', needs_key:'需要金鑰', unavailable:'服務暫時無法使用'})[result.status]);
  const lines = [];
  article.classList.toggle('long', result.answer.length > 1);
  for (const part of result.answer) {
    const cited = result.citations.filter(c => part.evidence_ids.includes(c.evidence_id));
    const say = (parent, text) => { for (const line of text.split(/\n+/)) if (line.trim()) lines.push(add(parent, 'p', line.trim())); };
    if (part.kind === 'letter') {
      lines.push(add(article, 'h3', '寫給現在的你'));
      say(add(article, 'blockquote', '', 'letter'), part.text);
    } else if (part.kind === 'point') {
      // A long answer shows whose words each step rests on before explaining them.
      lines.push(add(article, 'h3', part.title));
      for (const c of cited) {
        const quote = add(article, 'blockquote', '', 'passage');
        lines.push(add(quote, 'strong', c.locator.label ? c.author : '馬可・奧理略'));
        if (c.ai_translation) lines.push(add(quote, 'p', c.ai_translation));
        add(quote, 'button', '《' + c.work + '》' + (c.locator.label || '第 ' + c.locator.book + ' 卷 · 本版第 ' + c.locator.paragraph + ' 段'), 'citation').onclick = () => read(c);
      }
      say(article, part.text);
    } else {
      say(article, part.text);
      for (const c of cited) add(article, 'button', '查閱原典　' + locator(c), 'citation').onclick = () => read(c);
    }
  }
  for (const event of result.life || []) {
    const note = add(article, 'details', '', 'life');
    add(note, 'summary', '馬可的生平　' + event.title);
    add(note, 'p', event.text);
    if (event.quote) add(note, 'p', '“' + event.quote + '”').lang = 'en';
    const link = add(note, 'a', event.source + ' ↗');
    link.href = event.url;
    link.target = '_blank';
    link.rel = 'noreferrer';
  }
  if (result.follow_up_question) lines.push(add(article, 'p', result.follow_up_question));
  // Safety support appears at once, without any performance. So do restored replies.
  if (sent !== undefined && ['ok','about'].includes(result.status)) portrait.speak(article, lines, result.mood);
  else portrait.face(result.status === 'safety_support' ? 'warm' : 'calm');
  const undo = sent !== undefined && result.remember && memory.keep(result.remember,sent);
  if (undo) {
    const note = add(article, 'p', '已記下：' + result.remember.text + ' ', 'remembered');
    add(note, 'button', '不要記').onclick = () => { if (undo()) note.textContent = '已取消，沒有記下。'; };
  }
  log.querySelector('.followups')?.remove();
  if (result.status === 'ok') {
    const choices = add(article, 'div', '', 'followups');
    const prompts = result.need === 'comfort' ?
      ['陪我想想接下來怎麼辦', '深入談談這件事'] :
      [...(result.answer.length > 1 ? [] : ['深入談談這件事']), '給我具體的建議', '挑戰我的想法', '我不同意'];
    for (const text of prompts) {
      if (message === text) continue;
      add(choices, 'button', text).onclick = () => {
        if (active || input.value.trim()) return input.focus();
        if (!$('#permission').hidden && !consent.checked) return consent.focus();
        input.value = text;
        update();
        $('form').requestSubmit();
      };
    }
    const follow = new RegExp(library.rules.FOLLOW,'i');
    const topic = [...historyTurns.filter(t => t.role === 'user').map(t => t.content), message].filter(t => !follow.test(t)).pop();
    if (topic) add(choices, 'button', '記成決定 ↗').onclick = () => {
      // Same-origin handover in memory. The conversation is not written to storage.
      window.pendingDecision = topic;
      if (!window.open('desk.html#decisions')) window.pendingDecision = null;
    };
  }
}
function restore(saved) {
  $('#clear').click();
  chat = saved.id;
  items = saved.items;
  chats.remember(chat);
  $('#welcome').hidden = true;
  for (const {message, result} of items) {
    add(log, 'p', message, 'user');
    show(add(log, 'article', ''), message, result);
  }
  portrait.face('calm');
  historyTurns = turns();
  bottom();
}
chats.onopen = restore;
chats.onremove = id => { if (chat && (!id || id === chat)) $('#clear').click(); };
$('form').onsubmit = async event => {
  event.preventDefault();
  if (active) return active.abort();
  const message = input.value.trim();
  if (!message || !ready) return;
  // Safety support is local, so it must not wait for consent.
  if (!$('#permission').hidden && !consent.checked && !device.screen(message, historyTurns)) return consent.focus();
  $('#welcome').hidden = true;
  add(log, 'p', message, 'user');
  const article = add(log, 'article', '');
  portrait.ponder(add(article, 'p', '正在想…', 'thinking'));
  const controller = active = new AbortController(), sent = memory.notes();
  input.value = '';
  portrait.face('think');
  update();
  bottom();
  try {
    const result = await api('chat', {
      method:'POST', signal:controller.signal, headers:{'Content-Type':'application/json'},
      body:JSON.stringify({message, model_id:picker.value, cloud_consent:consent.checked || picker.value === 'personal', history:historyTurns, philosopher_id:'marcus_aurelius',
        memory:sent && sent.map(({date,text}) => ({date,text})), today:desk.day(), about:memory.about() || undefined})
    });
    if (active !== controller) return;
    show(article, message, result, sent);
    if (result.status === 'needs_key') {
      add(article, 'button', '設定金鑰', 'citation').onclick = () => $('#settings').click();
      input.value = message;
      return;
    }
    items.push({message, result:{...result, remember:null}});
    chat ??= crypto.randomUUID?.() || Date.now() + '-' + Math.random();
    chats.save(chat, items);
    historyTurns = turns();
  } catch (error) {
    if (active !== controller) return;
    portrait.face('calm');
    const reason = error instanceof ApiError ? error.message : '顯示回覆時發生錯誤，請重新整理頁面。';
    article.textContent = controller.signal.aborted ? '已停止等待。' :
      reason + ' 若有立即危險，請直接聯絡所在地緊急服務。';
    input.value = message;
  } finally {
    if (active === controller) {
      active = null;
      update();
      bottom();
      // A long answer is read from its beginning.
      if (article.classList.contains('long')) article.previousElementSibling.scrollIntoView();
      input.focus({preventScroll:true});
    }
  }
};
input.oninput = update;
input.onkeydown = event => {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && !active) {
    event.preventDefault();
    $('form').requestSubmit();
  }
};
$('#clear').onclick = () => {
  dialog.close();
  active?.abort();
  active = null;
  portrait.face('calm');
  historyTurns = [];
  items = [];
  chat = null;
  chats.remember(null);
  consent.checked = false;
  log.replaceChildren();
  input.value = '';
  $('#welcome').hidden = false;
  update();
  input.focus();
};
// Offer to pick up the most recent thing he remembers. Costs nothing until pressed.
memory.onchange = latest => {
  $('#resume')?.remove();
  if (!latest) return;
  const button = add($('#ideas'), 'button', '接著上次：' + latest.text);
  button.id = 'resume';
  button.onclick = () => {
    input.value = '想接著聊上次的事：' + latest.text;
    update();
    $('form').requestSubmit();
  };
  $('#ideas').prepend(button);
  update();
};
$('#newChat').onclick = () => $('#clear').click();
$('#setKey').onclick = () => $('#settings').click();
$('#select').onclick = () => input.focus();
$('#close').onclick = () => dialog.close();
for (const button of document.querySelectorAll('#ideas button')) {
  button.onclick = () => {
    input.value = button.textContent;
    update();
    $('form').requestSubmit();
  };
}
function personalModel(enabled) {
  if (!ready) return;
  picker.value = enabled ? 'personal' : models[0].id;
  selectModel();
}
async function install() {
  $('#installation').hidden = false;
  const manifest = document.createElement('link');
  manifest.rel = 'manifest';
  manifest.href = 'manifest.webmanifest';
  document.head.append(manifest);
  try {
    const worker = await navigator.serviceWorker.register('./sw.js');
    // Offer a new version instead of leaving people to force a reload.
    const offer = () => { $('#update').hidden = !(worker.waiting && navigator.serviceWorker.controller); };
    worker.addEventListener('updatefound', () => worker.installing?.addEventListener('statechange', offer));
    offer();
    $('#update').onclick = () => {
      navigator.serviceWorker.addEventListener('controllerchange', () => location.reload(), {once:true});
      worker.waiting?.postMessage('update');
    };
    window.addEventListener('focus', () => worker.update().catch(() => {}));
    await navigator.serviceWorker.ready;
    $('#cacheState').textContent = '離線閱讀與書桌已就緒。對話需要連網。';
  } catch {
    $('#cacheState').textContent = '無法啟用離線快取，請確認使用 HTTPS 並允許網站儲存資料。';
  }
}
if (window.staticEdition && !window.desktopEdition) install();
function remind() {
  try {
    const count = desk.due(desk.load()).length;
    $('#desk').textContent = count ? '書桌（' + count + ' 待回顧）↗' : '書桌 ↗';
  } catch { /* The desk page explains unreadable records. */ }
}
remind();
memory.draw();
window.addEventListener('focus', remind);
init();
