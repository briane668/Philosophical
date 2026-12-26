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
  function guided(item, follow, message) {
    const lens = inquiry(message,item);
    if (lens?.view) return lens;
    if (!follow) return item;
    if (message.startsWith('挑戰我的想法')) return {
      support:'讓我們把這個想法放到另一種情況下試試。',
      view:'這段話提供了一個尺度。' + item.ai_translation, question:item.challenge
    };
    if (rules.APPROVAL.test(message)) return {
      support:'我先不急著判你對或錯，回到你剛才說的事。',
      view:'馬可給自己留過這樣一句提醒。' + item.ai_translation, question:item.challenge
    };
    const p = item.practice;
    if (/不同意|不認同|不接受|不一定|換個角度|可是|但是/.test(message))
      return {support:'有保留很合理。讓我們看看這個觀點的界線。',view:p.objection,question:'這段話漏掉了你處境裡的哪個重要條件？'};
    if (/為什麼|不懂|說明/.test(message))
      return {support:'我們可以從原文的意思讀起。',view:item.ai_translation+' '+p.example,question:'這個例子和你的情況有什麼不同？'};
    if (/舉例|例子|比方/.test(message))
      return {support:'試想一個可能的場景。',view:p.example,question:p.reflect};
    return {support:'如果願意，可以先試一個小練習。',view:p.exercise,question:p.reflect};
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
    const properties = {evidence_id:{type:'string',enum:Object.keys(evidence)}};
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
  async function chat({message,history,model_id,cloud_consent},signal) {
    const users = history.filter(t => t.role === 'user').map(t => t.content);
    const recent = users.map(normalize).join('').slice(-160), current = normalize(message);
    if (rules.INTENT.test(recent+current) || rules.DANGER.test(recent+current))
      return stop('safety_support',library.support);
    if (rules.MED.test(current) || (rules.MED.test(recent) && current.length < 18))
      return stop('safety_support',library.medical);
    if (rules.LISTEN.test(message.trim())) return stop('listening',library.listen[users.length ? 1 : 0]);
    const insufficient = stop('insufficient_evidence','現有摘句不足以支持回答。可以試著描述你最在意的那件事，或從讀原典選一段開始。');
    if (blocked(message)) return insufficient;
    let hits = rank(message), follow = false;
    const approval = hits.length === 1 && rules.APPROVAL.test(message);
    if (approval || (!hits.length && rules.FOLLOW.test(message))) {
      for (const previous of users.reverse()) {
        const found = rank(previous);
        if (found.length && found.map(r => r.chunk_id).join() !== hits.map(r => r.chunk_id).join()) {
          hits = found; follow = true; break;
        }
        if (!found.length && !rules.FOLLOW.test(previous)) break;
      }
    }
    if (model_id === 'personal') {
      if (!cloud_consent) throw new ApiError('請先同意傳送資料。');
      hits = await hybrid(message,history,hits,signal);
    }
    if (!hits.length && model_id === 'personal')
      hits = library.core.map(id => reviewed.find(r => r.chunk_id === 'local-' + id)).filter(Boolean);
    if (!hits.length) return insufficient;
    let row = hits[0], draft;
    if (model_id !== 'personal') draft = guided(row.item,follow,message);
    if (model_id === 'personal') {
      draft = await vault.generate(request(message,history,hits),signal);
      row = hits.find(r => r.chunk_id === draft?.evidence_id);
      if (!row || String(draft.view).includes('INSUFFICIENT')) return insufficient;
      if (typeof draft.translation === 'string' && draft.translation.trim() === '') draft.translation = null;
      for (const [field,max] of [...(draft.translation == null ? [] : [['translation',400]]),['support',180],['view',450],['question',160]]) {
        const text = draft[field];
        if (typeof text !== 'string' || text.trim().length < 2 || text.length > max ||
          blocked(text) || rules.INVALID.test(text) || rules.DANGER.test(normalize(text)) || rules.MED.test(normalize(text))) return insufficient;
      }
    }
    const id = row.chunk_id;
    return {status:'ok',answer:[{text:draft.support,evidence_ids:[]},{text:draft.view,evidence_ids:[id]}],
      citations:[{...library.source,chunk_id:id,evidence_id:id,locator:row.locator,edition:library.edition,
        original_excerpt:row.item.quote,ai_translation:row.item.ai_translation || draft.translation || null,source_url:library.url}],
      follow_up_question:draft.question};
  }
  return {chat,source};
})();
