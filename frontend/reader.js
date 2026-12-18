'use strict';
const el = id => document.getElementById(id);
const rows = library.rows;
const locate = ([book, paragraph]) => '第 ' + book + ' 卷 · 本版第 ' + paragraph + ' 段';
const clean = s => s.normalize('NFKC').toLowerCase().replace(/\s+/g, ' ').trim();
const searchable = rows.map(([, , text, item]) => clean([
  text, item?.practice.title, item?.tags.join(' '), item?.ai_translation, item?.view,
  item?.support, item?.question, ...Object.values(item?.practice || {})
].join(' ')));
const requested = rows.findIndex(row => location.hash === '#' + row[0] + '-' + row[1]);
let selected = requested >= 0 ? requested : rows.findIndex(row => row[0] === 7 && row[1] === 8);
let featured = requested < 0;
let links = new Map();
el('edition').href = library.url;
el('edition').textContent = library.edition + ' ↗';
for (const n of new Set(rows.map(row => row[0]))) {
  el('book').add(new Option('第 ' + n + ' 卷', n));
}
function reflect(mode) {
  for (const button of el('tabs').children) {
    button.setAttribute('aria-pressed', String(button.dataset.mode === mode));
  }
  const practice = rows[selected][3].practice;
  el('reflection').textContent = practice[mode] + (mode === 'exercise' ? ' ' + practice.reflect : '');
}
function read(index, focus = false) {
  if (!rows[index]) return;
  links.get(selected)?.removeAttribute('aria-current');
  selected = index;
  links.get(index)?.setAttribute('aria-current','true');
  const row = rows[index], item = row[3];
  el('annotate').dataset.passage = row[0] + '-' + row[1];
  el('where').textContent = locate(row);
  el('topic').textContent = item?.practice.title || '沉思錄';
  el('prev').disabled = !index;
  el('next').disabled = index === rows.length - 1;
  el('guide').hidden = !item;
  if (item) {
    el('support').textContent = item.support;
    el('translation').textContent = item.ai_translation;
    el('view').textContent = item.view;
    el('question').textContent = item.question;
    reflect('example');
  }
  const text = row[2], offset = item ? text.indexOf(item.quote) : -1;
  el('text').textContent = text;
  if (offset >= 0) {
    const mark = document.createElement('mark');
    mark.textContent = item.quote;
    el('text').replaceChildren(text.slice(0,offset), mark, text.slice(offset + item.quote.length));
  }
  if (focus) {
    location.replace('#' + row[0] + '-' + row[1]);
    el('topic').focus({preventScroll:true});
    document.querySelector('article').scrollIntoView({block:'start'});
  }
}
function filter() {
  const query = clean(el('query').value), book = Number(el('book').value);
  links = new Map();
  el('featured').setAttribute('aria-pressed', String(featured));
  const fragment = document.createDocumentFragment();
  rows.forEach((row, index) => {
    if ((featured && !row[3]) || (book && row[0] !== book) || !searchable[index].includes(query)) return;
    const button = document.createElement('button');
    const title = document.createElement('span');
    title.textContent = row[3]?.practice.title || row[2].slice(0,70);
    button.append(title, locate(row));
    button.onclick = () => read(index,true);
    links.set(index,button);
    fragment.append(button);
  });
  el('results').replaceChildren(fragment);
  el('count').textContent = links.size ? links.size + ' 段 · 左右箭頭依全書順序翻頁' : '查無段落，請試試英文單字或其他主題。';
  document.querySelector('article').hidden = !links.size;
  if (links.size) {
    read(links.has(selected) ? selected : links.keys().next().value);
    const current = links.get(selected);
    const list = el('results');
    list.scrollTop += current.getBoundingClientRect().top - list.getBoundingClientRect().top;
  }
}
el('query').oninput = el('book').onchange = () => { featured = false; filter(); };
el('featured').onclick = () => {
  featured = !featured;
  el('query').value = '';
  el('book').value = '';
  filter();
};
el('prev').onclick = () => read(selected-1,true);
el('next').onclick = () => read(selected+1,true);
for (const button of el('tabs').children) button.onclick = () => reflect(button.dataset.mode);
filter();
if (requested >= 0 && matchMedia('(max-width: 760px)').matches) {
  document.querySelector('article').scrollIntoView();
}
window.addEventListener('hashchange', () => {
  const index = rows.findIndex(row => location.hash === '#' + row[0] + '-' + row[1]);
  if (index < 0 || selected === index) return;
  selected = index;
  if (!links.has(index)) {
    featured = false;
    el('book').value = '';
    el('query').value = '';
  }
  filter();
  document.querySelector('article').scrollIntoView();
});
