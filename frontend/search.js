// Mirrors backend/search.py. The index is fetched only when a model will answer.
const retrieval = (() => {
  const WEIGHTS = {notes:1, english:.5, bm25:.3, tags:.3}, K = 60, DEPTH = 50, K1 = 1.2, B = .75;
  const order = scores => [...scores].sort((a,b) => b[1]-a[1]).map(x => x[0]);
  const loading = {};
  function terms(text) {
    return (text.toLowerCase().match(/[\u4e00-\u9fff]+|[a-z0-9]+/g) || []).flatMap(run =>
      /^[a-z0-9]/.test(run) ? [run] : Array.from({length:run.length-1},(_,i) => run.slice(i,i+2)));
  }
  function prepare({model,dim,passages,vectors}) {
    const raw = Int8Array.from(vectors.map(atob).join(''),c => c.charCodeAt(0));
    return {model,dim,passages,raw,...count(passages)};
  }
  // Word counts for BM25. Each passage is [id, notes].
  function count(passages) {
    const frequency = new Map();
    const documents = passages.map(([,notes]) => {
      const counts = new Map(), words = terms(notes.join(' '));
      for (const w of words) counts.set(w,(counts.get(w) || 0)+1);
      for (const w of counts.keys()) frequency.set(w,(frequency.get(w) || 0)+1);
      return {counts,length:words.length};
    });
    const average = documents.reduce((n,d) => n+d.length,0)/documents.length;
    return {passages,documents,frequency,average};
  }
  function load(file = 'search-index.json') {
    loading[file] ||= fetch(file).then(r => {
      if (!r.ok) throw new Error('index');
      return r.json();
    }).then(prepare).catch(e => { delete loading[file]; throw e; });
    return loading[file];
  }
  function bm25({passages,documents,frequency,average}, query, floor = 0) {
    const wanted = new Set(terms(query)), total = passages.length, scores = new Map();
    documents.forEach(({counts,length},i) => {
      let score = 0;
      for (const w of wanted) {
        const count = counts.get(w), n = frequency.get(w);
        if (count) score += Math.log(1+(total-n+.5)/(n+.5))*count*(K1+1)/(count+K1*(1-B+B*length/average));
      }
      if (score > floor) scores.set(passages[i][0],score);
    });
    return order(scores);
  }
  function dense({passages,raw,dim}, vector) {
    if (vector.length !== dim) throw new Error('dimension');
    const notes = new Map(), english = new Map(), best = new Map();
    let at = 0;
    const next = () => {
      let dot = 0, size = 0;
      for (const x of vector) { const y = raw[at++]; dot += x*y; size += y*y; }
      return dot/Math.sqrt(size);
    };
    for (const [id,texts,spans] of passages) {
      const top = texts.map(next).sort((a,b) => b-a).slice(0,3);
      notes.set(id,top.reduce((a,b) => a+b,0)/top.length);
      const quoted = spans.map(next), peak = Math.max(...quoted);
      english.set(id,peak);
      best.set(id,quoted.indexOf(peak));
    }
    return {notes:order(notes),english:order(english),best};
  }
  // Mean of the three closest notes of each passage. The index holds notes only.
  function similar({passages,raw,dim}, vector) {
    if (vector.length !== dim) throw new Error('dimension');
    const length = Math.hypot(...vector), scores = new Map();
    let at = 0;
    for (const [id,notes] of passages) {
      const top = notes.map(() => {
        let dot = 0, size = 0;
        for (const x of vector) { const y = raw[at++]; dot += x*y; size += y*y; }
        return dot/Math.sqrt(size)/length;
      }).sort((a,b) => b-a).slice(0,3);
      scores.set(id,top.reduce((a,b) => a+b,0)/top.length);
    }
    return scores;
  }
  function fuse(rankings) {
    const scores = new Map();
    for (const [name,ranking] of Object.entries(rankings)) {
      ranking.slice(0,DEPTH).forEach((id,i) => scores.set(id,(scores.get(id) || 0)+WEIGHTS[name]/(K+i+1)));
    }
    return order(scores);
  }
  function search(index, query, vector, tags, limit = 5) {
    const {best,...ranked} = vector ? dense(index,vector) : {best:new Map()};
    const spans = new Map(index.passages.map(p => [p[0],p[2]]));
    return fuse({...ranked,tags,bm25:bm25(index,query)}).filter(id => spans.has(id)).slice(0,limit)
      .map(id => ({id,span:spans.get(id)[best.get(id) || 0]}));
  }
  return {load,prepare,search,count,bm25,similar,fuse,order};
})();
