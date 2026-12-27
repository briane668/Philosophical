const device = (() => {
  const rules = Object.fromEntries(Object.entries(library.rules).map(([k,v]) => [k,new RegExp(v,'i')]));
  const blocked = s => rules.UNTRUSTED.test(s);
  const normalize = s => s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  const rows = library.rows.map(([book,paragraph,text,item]) => ({
    locator:{book,paragraph}, original_excerpt:text, item, chunk_id:'local-'+book+'-'+paragraph
  }));
  // Epictetus and Seneca are each searched alone, so none crowds out another.
  const everyday = new RegExp(library.stoics_stop,'g'), plain = text => text.replace(everyday,' ');
  const lessons = library.stoics.map(({text,quote,notes,...source}) => ({source, chunk_id:source.chunk_id,
    locator:source.locator, original_excerpt:text, gist:notes[0], item:{quote,ai_translation:null}}));
  const teachers = ['epictetus','seneca'].map(name => ({file:name + '-index.json',
    words:retrieval.count(library.stoics.filter(r => r.chunk_id.startsWith(name)).map(r => [r.chunk_id,r.notes.map(plain)]))}));
  function taught(query, indexes = [], vector) {
    return teachers.flatMap(({words},i) => {
      const rankings = {bm25:retrieval.bm25(words,plain(query),library.stoics_floor)};
      if (indexes[i] && vector) {
        const scores = retrieval.similar(indexes[i],vector);
        rankings.notes = retrieval.order(scores).filter(id => scores.get(id) > library.stoics_close);
      }
      return retrieval.fuse(rankings).slice(0,2);
    }).map(id => lessons.find(r => r.chunk_id === id));
  }
  const priority = r => library.priority.indexOf(library.source.edition_id + r.chunk_id.slice(5));
  const reviewed = rows.filter(r => r.item && r.original_excerpt.includes(r.item.quote))
    .sort((a,b) => priority(a)-priority(b));
  function source(id) {
    const lesson = lessons.find(r => r.chunk_id === id);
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
  function request(message, history, hits, memory, today, about) {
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
    for (const k of ['translation','reply','letter','question']) properties[k] = {type:'string'};
    const record = properties => ({type:'object',properties,required:Object.keys(properties),additionalProperties:false});
    properties.points = {type:'array',items:record({title:{type:'string'},evidence_id:properties.evidence_id,
      translation:{type:'string'},text:{type:'string'}})};
    const data = {conversation:{message,history},evidence,meanings,inquiries,translation_hints};
    if (about) data.about_user = about;
    if (memory) {
      const notes = memory.map((n,i) => ['m' + (i+1),n.date + ' ' + n.text]);
      properties.remember = {type:'string'};
      properties.replaces = choice([...notes.map(n => n[0]),'none']);
      Object.assign(data,{today,memory:Object.fromEntries(notes)});
    }
    return {model:'gpt-6-luna',store:false,reasoning_effort:'low',max_completion_tokens:5000,
      messages:[{role:'system',content:library.prompt + (memory ? library.memory : '')},
        {role:'user',content:JSON.stringify(data)}],
      response_format:{type:'json_schema',json_schema:{name:'reflection',strict:true,
        schema:record(properties)}}};
  }
  // Vectors lead, keywords assist. Any failure falls back to keywords alone.
  async function hybrid(message, history, hits, signal) {
    let query = message;
    if (message.length <= 25) { // Too short to search without its context.
      const earlier = history.filter(t => t.role === 'user').map(t => t.content).reverse();
      // Skip bare requests such as "say more" to reach the actual worry.
      const previous = earlier.find(t => !rules.FOLLOW.test(t)) ?? earlier[0];
      if (previous && !blocked(previous)) query = previous + ' ' + message;
    }
    const ids = hits.map(r => r.chunk_id.slice(6));
    let found = [];
    let vector = null, indexes = [];
    const gists = new Map();
    try {
      const index = await retrieval.load();
      for (const [id,notes] of index.passages) gists.set(id,notes[0]);
      try { vector = await vault.embed(index,query,signal); } catch { /* keywords only */ }
      found = retrieval.search(index,query,vector,ids);
    } catch { /* index unavailable */ }
    if (vector) indexes = await Promise.all(teachers.map(t => retrieval.load(t.file).catch(() => null)));
    const pinned = hits.filter((r,i) => !i || inquiry(message,r.item)).map(r => r.chunk_id.slice(6));
    const spans = new Map(found.map(f => [f.id,f.span]));
    const chosen = [...new Set([...pinned,...spans.keys(),...ids])].slice(0,5).map(id => {
      const row = {...rows.find(r => r.chunk_id === 'local-' + id),gist:gists.get(id)};
      return row.item ? row : {...row,item:{quote:row.original_excerpt.slice(...spans.get(id)),ai_translation:null}};
    });
    const core = library.core.map(id => ({...reviewed.find(r => r.chunk_id === 'local-' + id),gist:gists.get(id)}));
    return [...(chosen.length ? chosen : core),...taught(query,indexes,vector)];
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
  async function chat({message,history,cloud_consent,memory,today, about = ''},signal) {
    const early = screen(message,history);
    if (early) return early;
    const insufficient = stop('insufficient_evidence',library.unanswered);
    if (blocked(message)) return insufficient;
    if (!vault.ready()) return stop('needs_key','和哲人對話需要你自己的 OpenAI 金鑰。設定好之後，再送出一次就可以了。');
    if (!cloud_consent) throw new ApiError('請先同意傳送資料。');
    const hits = await hybrid(message,history,match(message,history),signal);
    const draft = await vault.generate(request(message,history,hits,memory,today,about),signal);
    if (draft?.topic === 'other') return stop('off_topic',library.off_topic);
    if (!draft || !['comfort','clarify','advice'].includes(draft.need)) return insufficient;
    // The user's own words may always be repeated in quotation marks.
    const said = [message,about || '',...history.map(t => t.content),...(memory || []).map(n => n.text)].join('\n');
    const unquote = text => text.replace(/「([^「」]+)」/g,(all,words) => said.includes(words) ? words : all);
    draft.letter ??= '';
    const points = draft.points ??= [], spoken = [];
    if (!Array.isArray(points) || points.length > 4) return insufficient;
    for (const [part,field,min,max,free] of [[draft,'translation',0,700,true],[draft,'reply',4,600],[draft,'question',0,160],[draft,'letter',0,1000,true],
      ...points.flatMap(p => [[p,'title',2,60],[p,'translation',0,700,true],[p,'text',20,1200]])]) {
      const text = part[field] = typeof part[field] === 'string' ? part[field].replaceAll('\\n','\n').trim() : null;
      if (text === null || text.length < min || text.length > max) return insufficient;
      if (!free) spoken.push(text);
      const rest = (free ? text : unquote(text)).replace(new RegExp(rules.CARING,'gi'),'');
      if (['HARMFUL','UNTRUSTED','UNCHECKED','INVALID'].some(k => rules[k].test(rest))) return insufficient;
    }
    if (!Array.isArray(draft.life_ids) || draft.life_ids.length > 5 || !draft.life_ids.every(k => Object.hasOwn(library.life,k))) return insufficient;
    const life = [...new Set(draft.life_ids)].map(k => library.life[k]), citations = [];
    for (const {evidence_id:id,translation} of [draft,...points]) {
      if (id === 'none' || citations.some(c => c.chunk_id === id)) continue;
      const row = hits.find(r => r.chunk_id === id);
      if (!row) return insufficient;
      citations.push({...library.source,edition:library.edition,source_url:library.url,...row.source,chunk_id:id,evidence_id:id,locator:row.locator,
        original_excerpt:row.item.quote,ai_translation:row.item.ai_translation || translation || null});
    }
    // A letter cut to a single line is not worth keeping.
    if (!draft.letter.includes('\n')) draft.letter = '';
    // A philosopher may be credited only when one of his passages is shown.
    const shown = new Set(citations.map(c => c.locator.label ? c.author : '馬可'));
    if (life.length) shown.add('馬可');
    for (const text of spoken) {
      if ([...text.matchAll(new RegExp(rules.CREDIT,'g'))].some(m => !shown.has(m[1]))) return insufficient;
      if (rules.CLAIM.test(text.replace(/「[^「」]*」/g,''))) return insufficient;
    }
    const part = (kind,{evidence_id:id},rest) => ({kind,...rest,evidence_ids:id && id !== 'none' ? [id] : []});
    return {status:'ok',need:draft.need,mood:draft.mood,life,remember:remembered(draft,memory),
      answer:[part('reply',draft,{text:draft.reply}),...points.map(p => part('point',p,{title:p.title,text:p.text})),
        ...(draft.letter ? [part('letter',{},{text:draft.letter})] : [])],
      citations, follow_up_question:/[？?]$/.test(draft.reply) ? null : draft.question || null};
  }
  return {chat,source,screen,match,taught};
})();
