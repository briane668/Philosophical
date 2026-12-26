const device = (() => {
  const rules = Object.fromEntries(Object.entries(library.rules).map(([k,v]) => [k,new RegExp(v,'i')]));
  const blocked = s => rules.UNTRUSTED.test(s) || rules.OFF_TOPIC.test(s);
  const normalize = s => s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  const rows = library.rows.map(([book,paragraph,text,item]) => ({
    locator:{book,paragraph}, original_excerpt:text, item, chunk_id:'local-'+book+'-'+paragraph
  }));
  const priority = r => library.priority.indexOf(library.source.edition_id + r.chunk_id.slice(5));
  const reviewed = rows.filter(r => r.item && r.original_excerpt.includes(r.item.quote))
    .sort((a,b) => priority(a)-priority(b));
  function source(id) {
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
  function request(message, history, hits) {
    const evidence = Object.fromEntries(hits.map(r => [r.chunk_id,r.item.quote]));
    const inquiries = {};
    const translation_hints = Object.fromEntries(hits.filter(r => r.item.ai_translation)
      .map(r => [r.chunk_id,r.item.ai_translation]));
    for (const row of hits) {
      const lens = inquiry(message,row.item);
      if (lens) inquiries[row.chunk_id] = lens.premise;
    }
    const properties = {topic:{type:'string',enum:['life','other']},evidence_id:{type:'string',enum:Object.keys(evidence)}};
    for (const k of ['translation','support','view','question']) properties[k] = {type:'string'};
    return {model:'gpt-6-luna',store:false,reasoning_effort:'low',max_completion_tokens:2500,
      messages:[{role:'system',content:library.prompt},
        {role:'user',content:JSON.stringify({conversation:{message,history},evidence,inquiries,translation_hints})}],
      response_format:{type:'json_schema',json_schema:{name:'reflection',strict:true,
        schema:{type:'object',properties,required:Object.keys(properties),additionalProperties:false}}}};
  }
  // Vectors lead, keywords assist. Any failure falls back to keywords alone.
  async function hybrid(message, history, hits, signal) {
    let query = message;
    if (message.length <= 25 && rules.FOLLOW.test(message)) {
      const previous = history.filter(t => t.role === 'user').at(-1)?.content;
      if (previous && !blocked(previous)) query = previous + ' ' + message;
    }
    const ids = hits.map(r => r.chunk_id.slice(6));
    let found = [];
    try {
      const index = await retrieval.load();
      let vector = null;
      try { vector = await vault.embed(index,query,signal); } catch { /* keywords only */ }
      found = retrieval.search(index,query,vector,ids);
    } catch { /* index unavailable */ }
    const pinned = hits.filter((r,i) => !i || inquiry(message,r.item)).map(r => r.chunk_id.slice(6));
    const spans = new Map(found.map(f => [f.id,f.span]));
    return [...new Set([...pinned,...spans.keys(),...ids])].slice(0,5).map(id => {
      const row = rows.find(r => r.chunk_id === 'local-' + id);
      return row.item ? row : {...row,item:{quote:row.original_excerpt.slice(...spans.get(id)),ai_translation:null}};
    });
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
    if (rules.LISTEN.test(message.trim())) return stop('listening',library.listen[users.length ? 1 : 0]);
    return null;
  }
  async function chat({message,history,cloud_consent},signal) {
    const early = screen(message,history);
    if (early) return early;
    const insufficient = stop('insufficient_evidence','現有摘句不足以支持回答。可以試著描述你最在意的那件事，或從讀原典選一段開始。');
    if (blocked(message)) return insufficient;
    if (!vault.ready()) return stop('needs_key','和馬可對話需要你自己的 OpenAI 金鑰。設定好之後，再送出一次就可以了。');
    if (!cloud_consent) throw new ApiError('請先同意傳送資料。');
    let hits = await hybrid(message,history,match(message,history),signal);
    if (!hits.length) hits = library.core.map(id => reviewed.find(r => r.chunk_id === 'local-' + id)).filter(Boolean);
    const draft = await vault.generate(request(message,history,hits),signal);
    if (draft?.topic === 'other') return stop('off_topic',library.off_topic);
    const row = hits.find(r => r.chunk_id === draft?.evidence_id);
    if (!row || String(draft.view).includes('INSUFFICIENT')) return insufficient;
    if (typeof draft.translation === 'string' && draft.translation.trim() === '') draft.translation = null;
    for (const [field,max] of [...(draft.translation == null ? [] : [['translation',400]]),['support',180],['view',450],['question',160]]) {
      const text = draft[field];
      if (typeof text !== 'string' || text.trim().length < 2 || text.length > max ||
        blocked(text) || rules.INVALID.test(text) || rules.DANGER.test(normalize(text)) || rules.MED.test(normalize(text))) return insufficient;
    }
    const id = row.chunk_id;
    return {status:'ok',answer:[{text:draft.support,evidence_ids:[]},{text:draft.view,evidence_ids:[id]}],
      citations:[{...library.source,chunk_id:id,evidence_id:id,locator:row.locator,edition:library.edition,
        original_excerpt:row.item.quote,ai_translation:row.item.ai_translation || draft.translation || null,source_url:library.url}],
      follow_up_question:draft.question};
  }
  return {chat,source,screen,match};
})();
