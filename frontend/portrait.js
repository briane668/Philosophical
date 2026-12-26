// The portrait reacts like a character in a role-playing game. One sheet holds every face.
const portrait = (() => {
  const image = document.getElementById('portrait'), state = document.getElementById('mood');
  const faces = ['calm','warm','stern','glad','think'];
  const labels = {calm:'平靜', warm:'關切', stern:'嚴肅', glad:'欣慰', think:'沉思'};
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let mood = 'calm', timer, finish = null;
  // The second row holds open mouths, and closed eyes in the last column.
  const show = (face, open) => { image.style.backgroundPosition = faces.indexOf(face)*25 + '% ' + (open ? 100 : 0) + '%'; };
  function blink() {
    if (still.matches || mood !== 'calm' || finish || document.hidden) return;
    show('think',true);
    setTimeout(() => { if (!finish) show(mood,false); },130);
  }
  setInterval(blink,4600);
  function face(next) {
    finish?.();
    mood = faces.includes(next) ? next : 'calm';
    show(mood,false);
    image.dataset.mood = mood;
    image.setAttribute('aria-label','馬可・奧理略，神情' + labels[mood] + '，AI 插畫');
    state.textContent = mood === 'think' ? '沉思中…' : '';
  }
  // Reveal text already on the page, so layout and screen readers get all of it at once.
  function speak(parent, lines, next) {
    face(next);
    if (still.matches || !lines.length) return;
    const parts = lines.map(line => {
      const chars = Array.from(line.textContent), said = document.createElement('span'), rest = document.createElement('span');
      rest.className = 'unsaid';
      rest.textContent = line.textContent;
      line.replaceChildren(said,rest);
      return {line,chars,said,rest,at:0};
    });
    parent.classList.add('speaking');
    state.textContent = '說話中…';
    let n = 0;
    finish = () => {
      clearTimeout(timer);
      finish = null;
      for (const {line,chars} of parts) line.textContent = chars.join('');
      parent.classList.remove('speaking');
      state.textContent = '';
      show(mood,false);
    };
    (function step() {
      const part = parts.find(p => p.at < p.chars.length);
      if (!part) return finish();
      const char = part.chars[part.at++], pause = /[，。；：？！…、\n]/.test(char);
      part.said.textContent = part.chars.slice(0,part.at).join('');
      part.rest.textContent = part.chars.slice(part.at).join('');
      // Lips close at every pause and alternate every few characters.
      show(mood,!pause && n++ % 4 < 2);
      timer = setTimeout(step,!pause ? 45 : /[。？！…]/.test(char) ? 340 : 170);
    })();
    parent.addEventListener('click',() => finish?.(),{once:true});
  }
  document.addEventListener('visibilitychange',() => { if (document.hidden) finish?.(); });
  face('calm');
  return {face,speak};
})();
