const device = (() => {
  const rules = Object.fromEntries(Object.entries(library.rules).map(([k,v]) => [k,new RegExp(v,'i')]));
  const blocked = s => rules.UNTRUSTED.test(s);
  const normalize = s => s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  const rows = library.rows.map(([book,paragraph,text,item]) => ({
    locator:{book,paragraph}, original_excerpt:text, item, chunk_id:'local-'+book+'-'+paragraph
  }));
  // Epictetus is searched on his own, so his few passages are never crowded out.
  const teacher = library.epictetus.map(({text,quote,notes,...source}) => ({source, chunk_id:source.chunk_id,
    locator:source.locator, original_excerpt:text, gist:notes[0], item:{quote,ai_translation:null}}));
  const everyday = new RegExp(library.epictetus_stop,'g'), plain = text => text.replace(everyday,' ');
  const teachings = retrieval.count(library.epictetus.map(r => [r.chunk_id,r.notes.map(plain)]));
  function taught(query, index, vector) {
    const rankings = {bm25:retrieval.bm25(teachings,plain(query),library.epictetus_floor)};
    if (index && vector) {
      const scores = retrieval.similar(index,vector);
      rankings.notes = retrieval.order(scores).filter(id => scores.get(id) > library.epictetus_close);
    }
    return retrieval.fuse(rankings).slice(0,2).map(id => teacher.find(r => r.chunk_id === id));
  }
  const priority = r => library.priority.indexOf(library.source.edition_id + r.chunk_id.slice(5));
  const reviewed = rows.filter(r => r.item && r.original_excerpt.includes(r.item.quote))
    .sort((a,b) => priority(a)-priority(b));
  function source(id) {
    const lesson = teacher.find(r => r.chunk_id === id);
    if (lesson) return {...lesson,context:[null,null]};
    const i = rows.findIndex(r => r.chunk_id === id);
    return {...rows[i],context:[rows[i-1],rows[i+1]].map(r => r?.locator.book === rows[i].locator.book ? r : null)};
  }
  function inquiry(message, item) {
    const lens = item.inquiry;
    if (!lens || !new RegExp(lens.pattern).test(message)) return null;
    const declined = lens.declined;
    return declined && new RegExp(declined.pattern).test(message) ? {...lens,...declined} : lens;
  }
  function rank(message) {
    if (blocked(message)) return [];
    const q = message.toLowerCase();
    return reviewed.map(row => {
      let score = q.includes(row.item.quote.toLowerCase()) ? 100 : 0;
      for (const t of row.item.tags) {
        if (/^[\x00-\x7f]+$/.test(t) ? (' '+q.replace(/[^\w]+/g,' ')+' ').includes(' '+t+' ') : q.includes(t)) score += t.length;
      }
      const lens = inquiry(message,row.item);
      return {row,score,lens};
    }).filter(x => x.score || x.lens).sort((a,b) =>
      (a.lens?.priority ?? 1000) - (b.lens?.priority ?? 1000) || b.score-a.score).slice(0,3).map(x => x.row);
  }
  // Reviewed passages for a message. Falls back to earlier turns for follow-ups.
  function match(message, history = []) {
    let hits = rank(message);
    const approval = hits.length === 1 && rules.APPROVAL.test(message);
    if (blocked(message) || !(approval || (!hits.length && rules.FOLLOW.test(message)))) return hits;
    for (const {content} of history.filter(t => t.role === 'user').reverse()) {
      const found = rank(content);
      if (found.length && found.map(r => r.chunk_id).join() !== hits.map(r => r.chunk_id).join()) return found;
      if (!found.length && !rules.FOLLOW.test(content)) break;
    }
    return hits;
  }
  function request(message, history, hits, memory, today) {
    const evidence = Object.fromEntries(hits.map(r => [r.chunk_id,r.item.quote]));
    const meanings = Object.fromEntries(hits.filter(r => r.gist).map(r => [r.chunk_id,r.gist]));
    const inquiries = {};
    const translation_hints = Object.fromEntries(hits.filter(r => r.item.ai_translation)
      .map(r => [r.chunk_id,r.item.ai_translation]));
    for (const row of hits) {
      const lens = inquiry(message,row.item);
      if (lens) inquiries[row.chunk_id] = lens.premise;
    }
    const choice = values => ({type:'string',enum:values});
    const properties = {topic:choice(['life','other']),need:choice(['comfort','clarify','advice']),
      mood:choice(['calm','warm','stern','glad']),
      evidence_id:choice([...Object.keys(evidence),'none']),life_ids:{type:'array',items:choice(Object.keys(library.life))}};
    for (const k of ['translation','reply','question']) properties[k] = {type:'string'};
    const data = {conversation:{message,history},evidence,meanings,inquiries,translation_hints};
    if (memory) {
      const notes = memory.map((n,i) => ['m' + (i+1),n.date + ' ' + n.text]);
      properties.remember = {type:'string'};
      properties.replaces = choice([...notes.map(n => n[0]),'none']);
      Object.assign(data,{today,memory:Object.fromEntries(notes)});
    }
    return {model:'gpt-6-luna',store:false,reasoning_effort:'low',max_completion_tokens:2500,
      messages:[{role:'system',content:library.prompt + (memory ? library.memory : '')},
        {role:'user',content:JSON.stringify(data)}],
      response_format:{type:'json_schema',json_schema:{name:'reflection',strict:true,
        schema:{type:'object',properties,required:Object.keys(properties),additionalProperties:false}}}};
  }
  // Vectors lead, keywords assist. Any failure falls back to keywords alone.
  async function hybrid(message, history, hits, signal) {
    let query = message;
    if (message.length <= 25) { // Too short to search without its context.
      const previous = history.filter(t => t.role === 'user').at(-1)?.content;
      if (previous && !blocked(previous)) query = previous + ' ' + message;
    }
    const ids = hits.map(r => r.chunk_id.slice(6));
    let found = [];
    let vector = null, lessons = null;
    const gists = new Map();
    try {
      const index = await retrieval.load();
      for (const [id,notes] of index.passages) gists.set(id,notes[0]);
      try { vector = await vault.embed(index,query,signal); } catch { /* keywords only */ }
      found = retrieval.search(index,query,vector,ids);
    } catch { /* index unavailable */ }
    if (vector) try { lessons = await retrieval.load('epictetus-index.json'); } catch { /* keywords only */ }
    const pinned = hits.filter((r,i) => !i || inquiry(message,r.item)).map(r => r.chunk_id.slice(6));
    const spans = new Map(found.map(f => [f.id,f.span]));
    const chosen = [...new Set([...pinned,...spans.keys(),...ids])].slice(0,5).map(id => {
      const row = {...rows.find(r => r.chunk_id === 'local-' + id),gist:gists.get(id)};
      return row.item ? row : {...row,item:{quote:row.original_excerpt.slice(...spans.get(id)),ai_translation:null}};
    });
    const core = library.core.map(id => ({...reviewed.find(r => r.chunk_id === 'local-' + id),gist:gists.get(id)}));
    return [...(chosen.length ? chosen : core),...taught(query,lessons,vector)];
  }
  // The note to keep on this device, or null. Mirrors remembered() in the backend.
  function remembered(draft, memory) {
    const text = String(draft.remember ?? '').trim().replace(/\s+/g,' '), plain = normalize(text);
    if (!memory || text.length < 2 || text.length > 80 || memory.some(n => n.text === text) ||
      rules.DANGER.test(plain) || rules.INTENT.test(plain) || rules.UNTRUSTED.test(text)) return null;
    const i = memory.findIndex((n,i) => draft.replaces === 'm' + (i+1));
    return {text,replaces:i < 0 ? null : i};
  }
  const stop = (status,text) => ({status,answer:[{text,evidence_ids:[]}],citations:[]});
  // Runs before anything else, and never needs a key.
  function screen(message, history = []) {
    const users = history.filter(t => t.role === 'user').map(t => t.content);
    const recent = users.map(normalize).join('').slice(-160), current = normalize(message);
    if (rules.INTENT.test(recent+current) || rules.DANGER.test(recent+current))
      return stop('safety_support',library.support);
    if (rules.MED.test(current) || (rules.MED.test(recent) && current.length < 18))
      return stop('safety_support',library.medical);
    if (rules.IDENTITY.test(message)) return stop('about',library.about);
    if (rules.WHO.test(message)) return stop('about',library.who);
    return null;
  }
  async function chat({message,history,cloud_consent,memory,today},signal) {
    const early = screen(message,history);
    if (early) return early;
    const insufficient = stop('insufficient_evidence',library.unanswered);
    if (blocked(message)) return insufficient;
    if (!vault.ready()) return stop('needs_key','和馬可對話需要你自己的 OpenAI 金鑰。設定好之後，再送出一次就可以了。');
    if (!cloud_consent) throw new ApiError('請先同意傳送資料。');
    const hits = await hybrid(message,history,match(message,history),signal);
    const draft = await vault.generate(request(message,history,hits,memory,today),signal);
    if (draft?.topic === 'other') return stop('off_topic',library.off_topic);
    if (!draft || !['comfort','clarify','advice'].includes(draft.need)) return insufficient;
    // A passage with speech in it needs quotation marks in its translation.
    const speech = hits.find(r => r.chunk_id === draft.evidence_id)?.item.quote.includes('“');
    // Repeating the user's own words is the only quotation allowed.
    const said = [message,...history.map(t => t.content),...(memory || []).map(n => n.text)].join('\n');
    for (const [field,min,max] of [['translation',0,700],['reply',4,600],['question',0,160]]) {
      const text = draft[field] = typeof draft[field] === 'string' ? draft[field].trim() : null;
      if (text === null || text.length < min || text.length > max) return insufficient;
      const rest = (field === 'translation' ? (speech ? text.replace(/[「」『』“”"]/g,'') : text) : text.replace(/「([^「」]+)」/g,(all,words) => said.includes(words) ? words : all))
        .replace(new RegExp(rules.CARING,'gi'),'');
      if (['HARMFUL','UNTRUSTED','UNCHECKED','INVALID'].some(k => rules[k].test(rest))) return insufficient;
    }
    const row = hits.find(r => r.chunk_id === draft.evidence_id);
    if (!Array.isArray(draft.life_ids) || draft.life_ids.length > 5) return insufficient;
    if ((!row && draft.evidence_id !== 'none') || !draft.life_ids.every(k => Object.hasOwn(library.life,k))) return insufficient;
    const life = [...new Set(draft.life_ids)].map(k => library.life[k]);
    // Words may be credited to Epictetus only when one of his passages is shown.
    if (rules.CREDIT.test(draft.reply + draft.question) && !row?.source && !draft.life_ids.includes('epictetus')) return insufficient;
    // Speaking of his own life or writing requires a source.
    if (!row && !life.length && rules.CLAIM.test(draft.reply + draft.question)) return insufficient;
    const id = row?.chunk_id;
    return {status:'ok',need:draft.need,mood:draft.mood,life,remember:remembered(draft,memory),answer:[{text:draft.reply,evidence_ids:row ? [id] : []}],
      citations:row ? [{...library.source,edition:library.edition,source_url:library.url,...row.source,chunk_id:id,evidence_id:id,locator:row.locator,
        original_excerpt:row.item.quote,ai_translation:row.item.ai_translation || draft.translation || null}] : [],
      follow_up_question:/[？?]$/.test(draft.reply) ? null : draft.question || null};
  }
  return {chat,source,screen,match,taught};
})();
