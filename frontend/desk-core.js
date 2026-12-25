// Shared by the chat page and the desk: local storage access and quote cards.
const desk = (() => {
  const base = new URL('.', location.href);
  const key = 'agora-desk-v1:' + base.pathname;
  const empty = () => ({decisions:[], daily:{}, weeks:{}});
  const isText = (v, max) => typeof v === 'string' && v.length <= max;
  const isDay = v => /^\d{4}-\d\d-\d\d$/.test(v);
  const pad = n => String(n).padStart(2,'0');
  const day = (offset = 0) => {
    const d = new Date();
    d.setDate(d.getDate() + offset);
    return d.getFullYear() + '-' + pad(d.getMonth()+1) + '-' + pad(d.getDate());
  };
  const validReview = r => r === null || (r && isDay(r.date) && ['no','partly','yes'].includes(r.worry) &&
    ['yes','no','unsure'].includes(r.again) && isText(r.learned,2000));
  const validDecision = d => d && isText(d.id,60) && d.id && isText(d.title,200) && d.title && isText(d.choice,500) &&
    ['reason','challenge','answer','worry','change'].every(k => isText(d[k],2000)) && isDay(d.created) && isDay(d.review) &&
    Number.isInteger(d.confidence) && d.confidence >= 0 && d.confidence <= 100 && Number.isFinite(d.time) &&
    validReview(d.outcome) && (d.passage === null || isText(d.passage,10));
  function check(data) {
    if (!data || !Array.isArray(data.decisions) || !data.decisions.every(validDecision)) throw new Error('decisions');
    for (const [date,entry] of Object.entries(data.daily))
      if (!isDay(date) || !isText(entry.passage,10) || !isText(entry.text,2000) || !Number.isFinite(entry.time)) throw new Error('daily');
    for (const [id,week] of Object.entries(data.weeks))
      if (!isText(id,30) || !Array.isArray(week.notes) || week.notes.length > 7 || !week.notes.every(n => isText(n,2000)) ||
        !Number.isFinite(week.time)) throw new Error('weeks');
    return {decisions:data.decisions, daily:data.daily, weeks:data.weeks};
  }
  function load() {
    const raw = localStorage.getItem(key);
    return raw === null ? empty() : check(JSON.parse(raw));
  }
  // Always re-read so that another open tab is not overwritten.
  function update(change) {
    const data = load();
    change(data);
    localStorage.setItem(key, JSON.stringify(check(data)));
    return data;
  }
  function merge(incoming) {
    const other = check(incoming);
    return update(data => {
      for (const d of other.decisions) {
        const i = data.decisions.findIndex(x => x.id === d.id);
        if (i < 0) data.decisions.push(d);
        else if (d.time > data.decisions[i].time) data.decisions[i] = d;
      }
      for (const part of ['daily','weeks'])
        for (const [id,entry] of Object.entries(other[part]))
          if (!Object.hasOwn(data[part],id) || entry.time > data[part][id].time) data[part][id] = entry;
    });
  }
  const due = data => data.decisions.filter(d => !d.outcome && d.review <= day());

  function download(name, blob) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }
  function wrap(ctx, text, width) {
    const lines = [];
    let line = '';
    for (const token of text.match(/[\x21-\x7e\u00c0-\u024f\u2018-\u201d]+|\s+|./gu) || []) {
      // Keep closing punctuation with the previous line.
      if (line && ctx.measureText(line + token).width > width && !/^[，。、；：？！）]/.test(token)) {
        lines.push(line.trim());
        line = '';
      }
      line += token;
    }
    if (line.trim()) lines.push(line.trim());
    return lines;
  }
  function fit(ctx, text, font, sizes, width, height) {
    let result;
    for (const size of sizes) {
      ctx.font = font.replace('SIZE', size);
      result = {size, lines:wrap(ctx,text,width), step:size*1.6};
      if (result.lines.length * result.step <= height) return result;
    }
    const max = Math.floor(height / result.step);
    result.lines = result.lines.slice(0,max);
    result.lines[max-1] = result.lines[max-1].replace(/.{2}$/u,'') + '…';
    return result;
  }
  async function card({quote, translation, book, paragraph}) {
    const canvas = document.createElement('canvas');
    canvas.width = 1080;
    canvas.height = 1350;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#141614';
    ctx.fillRect(0,0,1080,1350);
    ctx.strokeStyle = '#6b583a';
    ctx.lineWidth = 2;
    ctx.strokeRect(44,44,992,1262);
    const picture = new Image();
    picture.src = 'marcus.png';
    await picture.decode();
    const side = Math.min(picture.width, picture.height);
    ctx.save();
    ctx.beginPath();
    ctx.arc(540,190,88,0,7);
    ctx.clip();
    ctx.drawImage(picture,(picture.width-side)/2,0,side,side,452,102,176,176);
    ctx.restore();
    ctx.textAlign = 'center';
    let y = 370;
    function block(text, font, sizes, height, color) {
      const {size,lines,step} = fit(ctx,text,font,sizes,820,height);
      ctx.fillStyle = color;
      ctx.font = font.replace('SIZE',size);
      for (const line of lines) { ctx.fillText(line,540,y+size); y += step; }
    }
    if (translation) {
      block(translation,'SIZEpx Georgia, "Noto Serif TC", "PMingLiU", serif',[62,54,46,40],400,'#f3ead8');
      y += 50;
    }
    block(quote,'italic SIZEpx Georgia, serif',translation ? [36,32,28,24] : [46,40,34,28],Math.max(120,1120-y),'#dfbd86');
    ctx.fillStyle = '#b4afa6';
    ctx.font = '27px system-ui, sans-serif';
    ctx.fillText('馬可・奧理略《沉思錄》第 ' + book + ' 卷 · 本版第 ' + paragraph + ' 段',540,1205);
    ctx.font = '23px system-ui, sans-serif';
    ctx.fillText('George Long 英譯' + (translation ? ' · 中文為 AI 譯意' : '') + ' · 哲人殿堂',540,1250);
    return new Promise((resolve,reject) => canvas.toBlob(b => b ? resolve(b) : reject(new Error()),'image/png'));
  }
  async function share(passage) {
    const blob = await card(passage);
    const name = 'meditations-' + passage.book + '-' + passage.paragraph + '.png';
    const file = new File([blob],name,{type:'image/png'});
    if (matchMedia('(pointer: coarse)').matches && navigator.canShare?.({files:[file]})) {
      try { await navigator.share({files:[file]}); return; }
      catch (e) { if (e.name === 'AbortError') return; }
    }
    download(name,blob);
  }
  return {base,day,load,update,merge,due,download,card,share,empty};
})();
