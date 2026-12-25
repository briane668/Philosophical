'use strict';
(() => {
  const view = document.getElementById('view'), status = document.getElementById('status');
  const readings = new Map(library.rows.filter(r => r[3]).map(r => [r[0] + '-' + r[1], r]));
  // A death passage is not suitable as an unprompted daily text.
  const dailyIds = [...readings.keys()].filter(id => id !== '6-28');
  const tracks = {
    compare:{name:'放下比較', about:'分清別人的進度和自己的方向。', ids:['8-1','3-4','4-21','7-60','8-35','6-21','5-1']},
    worry:{name:'和焦慮相處', about:'把能準備的事和還不知道的事分開。', ids:['7-8','5-16','8-49','8-51','4-3','4-45','3-10']},
    people:{name:'面對衝突與關係', about:'守住界線，也守住自己想成為的樣子。', ids:['6-6','8-51','6-21','6-39','12-20','7-9','8-34']}
  };
  const WORRY = {no:'沒有發生', partly:'發生了一部分', yes:'發生了'};
  const AGAIN = {yes:'會', no:'不會', unsure:'不確定'};
  const DEFAULT_CHALLENGE = '替反對你的人說出他最有力的一個理由。你怎麼回答？';
  let dirty = false, current = location.hash;

  function node(parent, tag, text = '', cls = '') {
    const child = document.createElement(tag);
    if (cls) child.className = cls;
    child.textContent = text;
    parent.append(child);
    return child;
  }
  const button = (parent, text, action, cls = '') => {
    const b = node(parent,'button',text,cls);
    b.type = 'button';
    b.onclick = action;
    return b;
  };
  function field(parent, label, {value = '', rows = 3, max = 2000, placeholder = '', required = false} = {}) {
    const wrapper = node(parent,'label',label);
    const input = node(wrapper, rows ? 'textarea' : 'input');
    if (rows) input.rows = rows; else input.type = 'text';
    Object.assign(input,{maxLength:max, placeholder, required, value, autocomplete:'off'});
    input.addEventListener('input',() => { dirty = true; });
    return input;
  }
  function choices(parent, label, options, selected) {
    const set = node(parent,'fieldset');
    node(set,'legend',label);
    const group = node(set,'div','','choices'), name = 'c' + Math.random().toString(36).slice(2);
    for (const [value,text] of Object.entries(options)) {
      const wrapper = node(group,'label'), input = node(wrapper,'input');
      Object.assign(input,{type:'radio', name, value, checked:value === selected, required:true});
      input.onchange = () => { dirty = true; };
      node(wrapper,'span',text);
    }
    return () => set.querySelector('input:checked')?.value;
  }
  function start(title, lead) {
    dirty = false;
    status.textContent = '';
    view.replaceChildren();
    node(view,'h1',title);
    if (lead) node(view,'p',lead,'lead');
  }
  function save(change, message) {
    try { desk.update(change); }
    catch {
      status.textContent = '無法儲存，內容仍留在畫面上。請檢查瀏覽器儲存權限或空間。';
      return false;
    }
    dirty = false;
    badge();
    if (message) queueMicrotask(() => { status.textContent = message; });
    return true;
  }
  function badge() {
    const count = desk.due(desk.load()).length, mark = document.getElementById('due');
    mark.hidden = !count;
    mark.textContent = count;
    mark.setAttribute('aria-label',count + ' 個決定可以回顧');
  }
  function passage(id) {
    const [book,paragraph,,item] = readings.get(id);
    node(view,'p',item.ai_translation,'passage');
    node(view,'blockquote',item.quote).lang = 'en';
    const line = node(view,'small','《沉思錄》第 ' + book + ' 卷 · 本版第 ' + paragraph + ' 段 · 中文為 AI 譯意　');
    const link = node(line,'a','讀完整段落');
    link.href = 'reader.html#' + id;
    link.target = '_blank';
    link.rel = 'noopener';
    return item;
  }
  function shareButton(parent, id) {
    const [book,paragraph,,item] = readings.get(id);
    const b = button(parent,'製作引文卡片',async () => {
      b.disabled = true;
      try { await desk.share({book,paragraph,quote:item.quote,translation:item.ai_translation}); status.textContent = '卡片已產生。'; }
      catch { status.textContent = '無法產生圖片，請重新整理後再試。'; }
      b.disabled = false;
    });
  }
  // The same safety rules as the chat. Nothing here is sent anywhere.
  async function screen(text) {
    for (let i = 0; i < Math.max(text.length,1); i += 900) {
      const r = await device.chat({message:text.slice(i,i+1000) || ' ', history:[], model_id:'guided'});
      if (r.status === 'safety_support') return {text:r.answer[0].text, danger:r.answer[0].text === library.support};
    }
    return null;
  }
  function support(check) {
    view.querySelector('.notice')?.remove();
    const box = node(view,'div',check.text,'notice');
    box.setAttribute('role','alert');
    box.scrollIntoView({block:'center'});
  }

  function today() {
    const date = desk.day(), n = Math.floor(Date.parse(date + 'T00:00:00Z') / 864e5);
    const data = desk.load(), saved = data.daily[date];
    const id = readings.has(saved?.passage) ? saved.passage : dailyIds[n % dailyIds.length];
    start('今日一段', '讀一段，回答一個問題。一天一次就好。');
    const item = passage(id);
    const answer = field(view,item.challenge,{value:saved?.text, rows:4, placeholder:'一兩句就夠了'});
    const actions = node(view,'div','','actions');
    button(actions,saved ? '更新回答' : '寫下回答',async () => {
      const text = answer.value.trim();
      if (!text) { status.textContent = '先寫一句話，再儲存。'; return answer.focus(); }
      const check = await screen(text);
      if (check?.danger) return support(check);
      if (save(d => { d.daily[date] = {passage:id, text, time:Date.now()}; },'今天的回答已儲存。')) today();
    },'primary');
    shareButton(actions,id);
    const past = Object.entries(data.daily).filter(([d]) => d !== date).sort().reverse();
    if (past.length) {
      node(view,'h2','寫過的回答');
      for (const [d,entry] of past.slice(0,60)) {
        const box = node(view,'div','','item');
        node(box,'small',d + ' · ' + (readings.get(entry.passage)?.[3].practice.title || '沉思錄'));
        node(box,'div',entry.text);
      }
    }
  }

  function decisions() {
    const data = desk.load();
    start('決定紀錄','寫下現在為什麼這樣選。過一段時間，再回來看當時想得對不對。');
    button(node(view,'div','','actions'),'記下一個決定',() => compose(),'primary');
    const reviewed = data.decisions.filter(d => d.outcome);
    if (reviewed.length) {
      const calm = reviewed.filter(d => d.outcome.worry === 'no').length;
      const again = reviewed.filter(d => d.outcome.again === 'yes').length;
      node(view,'p','你回顧了 ' + reviewed.length + ' 個決定。最擔心的事有 ' + calm + ' 次沒有發生，有 ' + again + ' 次你仍會這樣選。');
    }
    const due = desk.due(data);
    const groups = [['可以回顧了',due],
      ['等待回顧',data.decisions.filter(d => !d.outcome && !due.includes(d)).sort((a,b) => a.review < b.review ? -1 : 1)],
      ['已回顧',reviewed.sort((a,b) => b.outcome.date < a.outcome.date ? -1 : 1)]];
    for (const [title,items] of groups) {
      if (!items.length) continue;
      node(view,'h2',title);
      for (const d of items) {
        const row = button(view,d.title,() => show(d.id),'item' + (due.includes(d) ? ' due' : ''));
        node(row,'small',d.outcome ? d.outcome.date + ' 回顧' : d.review + ' 回顧');
      }
    }
    if (!data.decisions.length) node(view,'p','還沒有紀錄。可以從一件這週要決定的小事開始。','empty');
  }
  function compose(title = '') {
    start('記下一個決定','先說清楚你在決定什麼。');
    const form = node(view,'form');
    const subject = field(form,'你在決定什麼？',{value:title.slice(0,200), rows:0, max:200, required:true, placeholder:'例如：要不要接下外派的機會'});
    const reason = field(form,'你目前傾向怎麼做？最有力的理由是什麼？',{required:true});
    const actions = node(form,'div','','actions');
    const next = node(actions,'button','請馬可反問','primary');
    button(actions,'返回',() => leave(decisions));
    form.onsubmit = async event => {
      event.preventDefault();
      const values = [subject,reason].map(i => i.value.trim());
      if (!values.every(Boolean)) { status.textContent = '兩個欄位都需要填寫。'; return; }
      next.disabled = true;
      const check = await screen(values.join('\n'));
      const match = check ? null : await device.chat({message:values[0], history:[], model_id:'guided'});
      next.disabled = false;
      if (check) support(check);
      if (check?.danger) return;
      const id = match?.citations[0]?.chunk_id.replace('local-','');
      form.remove();
      view.querySelector('.lead').remove();
      examine(values[0],values[1],readings.has(id) ? id : null);
    };
    subject.focus();
  }
  function examine(title, reason, id) {
    dirty = true;
    const form = node(view,'form');
    node(form,'p',title,'passage');
    let challenge = DEFAULT_CHALLENGE;
    if (id) {
      const [book,paragraph,,item] = readings.get(id);
      challenge = item.challenge;
      node(form,'blockquote',item.ai_translation);
      node(form,'small','《沉思錄》第 ' + book + ' 卷 · 本版第 ' + paragraph + ' 段 · AI 譯意');
    }
    const answer = field(form,challenge);
    const worry = field(form,'你最擔心發生什麼？');
    const change = field(form,'出現什麼事實，會讓你改變主意？');
    const choice = field(form,'那麼，你現在的決定是？',{rows:2, max:500, required:true, placeholder:'也可以寫：先不決定，月底前問清楚兩件事'});
    const slider = node(form,'label','你有多大把握？ '), shown = node(slider,'output','60%'), range = node(slider,'input');
    Object.assign(range,{type:'range',min:0,max:100,step:10,value:60});
    range.oninput = () => { shown.textContent = range.value + '%'; };
    const when = choices(form,'什麼時候回來看？',{7:'7 天後',30:'30 天後',90:'90 天後'},'30');
    const actions = node(form,'div','','actions');
    node(actions,'button','存成決定卡','primary');
    button(actions,'放棄',() => leave(decisions));
    form.onsubmit = async event => {
      event.preventDefault();
      const values = Object.fromEntries(Object.entries({answer,worry,change,choice}).map(([k,i]) => [k,i.value.trim()]));
      if (!values.choice) { status.textContent = '請先寫下你現在的決定。'; return choice.focus(); }
      const check = await screen(Object.values(values).join('\n'));
      if (check?.danger) return support(check);
      const d = {id:crypto.randomUUID?.() || Date.now() + '-' + Math.random(), title, reason, passage:id, challenge, ...values,
        confidence:Number(range.value), created:desk.day(), review:desk.day(Number(when())), outcome:null, time:Date.now()};
      if (save(data => data.decisions.push(d),'決定卡已儲存。可以加入行事曆，到時提醒自己回來。')) show(d.id);
    };
    answer.focus();
  }
  function calendar(d) {
    const date = d.review.replaceAll('-',''), stamp = new Date().toISOString().replace(/[-:]|\.\d+/g,'');
    // The calendar may be shared or synced, so it never contains the decision itself.
    const lines = ['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Agora//Desk//ZH','BEGIN:VEVENT','UID:' + d.id + '@agora-desk',
      'DTSTAMP:' + stamp,'DTSTART:' + date + 'T090000','DTEND:' + date + 'T091500','SUMMARY:回顧一個決定（哲人殿堂）',
      'URL:' + new URL('desk.html#decisions',desk.base),'BEGIN:VALARM','ACTION:DISPLAY','DESCRIPTION:回顧一個決定','TRIGGER:PT0M',
      'END:VALARM','END:VEVENT','END:VCALENDAR',''];
    desk.download('decision-review-' + d.review + '.ics',new Blob([lines.join('\r\n')],{type:'text/calendar;charset=utf-8'}));
  }
  function show(id) {
    const d = desk.load().decisions.find(x => x.id === id);
    if (!d) return decisions();
    start(d.title,d.created + ' 記下 · ' + d.review + ' 回顧');
    const list = node(view,'dl');
    const rows = [['我的決定',d.choice],['當時的把握',d.confidence + '%'],['理由',d.reason],[d.challenge,d.answer],
      ['最擔心的事',d.worry],['會讓我改變主意的事實',d.change]];
    if (d.outcome) rows.push(['擔心的事後來',WORRY[d.outcome.worry]],['還會這樣選嗎',AGAIN[d.outcome.again]],['學到什麼',d.outcome.learned]);
    for (const [term,text] of rows) if (text) { node(list,'dt',term); node(list,'dd',text); }
    const actions = node(view,'div','','actions');
    if (!d.outcome) {
      button(actions,d.review <= desk.day() ? '開始回顧' : '提前回顧',() => review(d),'primary');
      button(actions,'加入行事曆',() => { calendar(d); status.textContent = '已下載行事曆檔，打開它即可加入提醒。'; });
    }
    button(actions,'全部決定',decisions);
    button(actions,'刪除',() => {
      if (confirm('刪除這個決定？此操作無法復原。') &&
        save(data => { data.decisions = data.decisions.filter(x => x.id !== id); },'已刪除。')) decisions();
    });
    view.focus();
  }
  function review(d) {
    start('回顧：' + d.title,'當時你決定「' + d.choice + '」，把握 ' + d.confidence + '%。');
    const form = node(view,'form');
    if (d.worry) { node(form,'small','你當時最擔心'); node(form,'p',d.worry,'question'); }
    const worry = choices(form,'擔心的事發生了嗎？',WORRY);
    const again = choices(form,'以當時知道的事來看，你還會這樣選嗎？',AGAIN);
    const learned = field(form,'關於自己怎麼做決定，你看見了什麼？');
    const actions = node(form,'div','','actions');
    node(actions,'button','完成回顧','primary');
    button(actions,'返回',() => leave(() => show(d.id)));
    form.onsubmit = async event => {
      event.preventDefault();
      const outcome = {date:desk.day(), worry:worry(), again:again(), learned:learned.value.trim()};
      if (!outcome.worry || !outcome.again) { status.textContent = '請先回答前兩題。'; return; }
      const check = await screen(outcome.learned);
      if (check?.danger) return support(check);
      if (save(data => {
        const target = data.decisions.find(x => x.id === d.id);
        if (!target) throw new Error('missing');
        target.outcome = outcome;
        target.time = Date.now();
      },'回顧完成。')) show(d.id);
    };
  }

  function weeks() {
    start('七日練習','選一個主題，每天一段原典和一個小練習。中斷了也沒關係，從停下的地方繼續。');
    const data = desk.load();
    for (const [id,track] of Object.entries(tracks)) {
      const count = data.weeks[id]?.notes.length || 0;
      const row = button(view,track.name,() => week(id),'item');
      node(row,'small',track.about + (count === 7 ? ' 已完成。' : count ? ' 已完成 ' + count + ' / 7 天。' : ''));
    }
  }
  function week(id) {
    const track = tracks[id], notes = desk.load().weeks[id]?.notes || [], index = notes.length;
    start(track.name,index < 7 ? '第 ' + (index+1) + ' 天，共 7 天' : '七天都完成了。看看第一天和今天的差別。');
    if (index < 7) {
      const item = passage(track.ids[index]);
      node(view,'h2','今天的練習');
      node(view,'p',item.practice.exercise);
      const text = field(view,item.practice.reflect,{rows:4, placeholder:'寫一兩句今天的觀察'});
      const actions = node(view,'div','','actions');
      button(actions,'完成這一天',async () => {
        const value = text.value.trim();
        if (!value) { status.textContent = '寫下一句觀察，再完成這一天。'; return text.focus(); }
        const check = await screen(value);
        if (check?.danger) return support(check);
        if (save(d => {
          const w = d.weeks[id] ||= {notes:[],time:0};
          if (w.notes.length !== index) throw new Error('changed');
          w.notes.push(value);
          w.time = Date.now();
        },index < 6 ? '第 ' + (index+1) + ' 天完成。建議明天再繼續下一天。' : '七天完成。')) week(id);
      },'primary');
      shareButton(actions,track.ids[index]);
      button(actions,'換一個主題',() => leave(weeks));
    }
    if (index) {
      node(view,'h2','我的觀察');
      notes.forEach((text,i) => {
        const box = node(view,'div','','item');
        node(box,'small','第 ' + (i+1) + ' 天 · ' + readings.get(track.ids[i])[3].practice.title);
        node(box,'div',text);
      });
      const actions = node(view,'div','','actions');
      if (index === 7) button(actions,'換一個主題',weeks);
      button(actions,'重新開始',() => {
        if (confirm('刪除這個主題的觀察並重新開始？') && save(d => { delete d.weeks[id]; })) week(id);
      });
    }
  }

  const leave = next => { if (!dirty || confirm('放棄尚未儲存的內容？')) next(); };
  const pages = {'#today':today, '#decisions':decisions, '#week':weeks};
  function route() {
    current = pages[location.hash] ? location.hash : '#today';
    for (const a of document.querySelectorAll('nav a')) {
      if (a.hash === current) a.setAttribute('aria-current','page'); else a.removeAttribute('aria-current');
    }
    try { badge(); pages[current](); }
    catch {
      start('無法讀取紀錄');
      node(view,'p','瀏覽器儲存空間無法使用，或資料已損壞。請檢查網站權限。原有資料沒有被更動。');
    }
  }
  for (const a of document.querySelectorAll('nav a')) a.onclick = event => {
    event.preventDefault();
    leave(() => { history.replaceState(null,'',a.hash); route(); });
  };
  window.onhashchange = route;
  window.onbeforeunload = event => { if (dirty) event.preventDefault(); };
  document.getElementById('export').onclick = () => {
    try {
      desk.download('agora-desk-' + desk.day() + '.json',new Blob([JSON.stringify(desk.load(),null,1)],{type:'application/json'}));
      status.textContent = '備份已下載。檔案未加密，請妥善保管。不含原典收藏與筆記。';
    } catch { status.textContent = '無法讀取紀錄，未匯出。'; }
  };
  const file = document.getElementById('file');
  document.getElementById('import').onclick = () => leave(() => file.click());
  file.onchange = async () => {
    const chosen = file.files[0];
    file.value = '';
    if (!chosen) return;
    try {
      if (chosen.size > 5e6) throw new Error('size');
      desk.merge(JSON.parse(await chosen.text()));
      route();
      status.textContent = '匯入完成，相同項目保留較新的版本。';
    } catch { status.textContent = '這不是有效的書桌備份，或空間不足。原有資料沒有更動。'; }
  };
  // The chat page hands over a topic in memory, never through the URL or storage.
  let topic;
  try { topic = window.opener?.pendingDecision; if (topic) window.opener.pendingDecision = null; } catch { /* other origin */ }
  route();
  if (topic) compose(String(topic));
})();
