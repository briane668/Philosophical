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
  // Short synthesized beeps while he speaks. On unless the user has turned them off.
  const toggle = document.getElementById('sound'), slot = 'agora-sound-v1:' + new URL('.', location.href).pathname;
  const pitch = {calm:132, warm:116, stern:98, glad:156};
  let audio, sound = true;
  try { sound = localStorage.getItem(slot) !== 'off'; } catch { /* keep the default */ }
  // Browsers only allow sound that starts from a click or key press.
  function unlock() {
    if (!sound || !window.AudioContext) return;
    try {
      audio ??= new AudioContext();
      audio.resume().catch(() => {});
    } catch { /* silent is fine */ }
  }
  function beep() {
    if (!sound || audio?.state !== 'running') return;
    const now = audio.currentTime, tone = audio.createOscillator(), soft = audio.createBiquadFilter(), gain = audio.createGain();
    tone.type = 'square';
    tone.frequency.value = pitch[mood] * (0.94 + Math.random()*0.12);
    soft.type = 'lowpass';
    soft.frequency.value = 900;
    gain.gain.setValueAtTime(0,now);
    gain.gain.linearRampToValueAtTime(0.12,now + 0.006);
    gain.gain.exponentialRampToValueAtTime(0.0005,now + 0.06);
    tone.connect(soft).connect(gain).connect(audio.destination);
    tone.start(now);
    tone.stop(now + 0.07);
  }
  function label() {
    toggle.textContent = sound ? '音效：開' : '音效：關';
    toggle.setAttribute('aria-pressed',sound);
  }
  toggle.onclick = () => {
    sound = !sound;
    try { if (sound) localStorage.removeItem(slot); else localStorage.setItem(slot,'off'); } catch { /* this visit only */ }
    label();
    unlock();
    // Let the user hear what was turned on.
    if (sound) setTimeout(beep,80);
  };
  label();
  function face(next) {
    finish?.();
    mood = faces.includes(next) ? next : 'calm';
    show(mood,false);
    if (mood === 'think') unlock();
    image.dataset.mood = mood;
    image.setAttribute('aria-label','斯多葛哲人，神情' + labels[mood] + '，AI 插畫');
    state.textContent = mood === 'think' ? '沉思中…' : '';
  }
  // One element per character, so that each can appear in its own time.
  function letters(line, name) {
    const marks = Array.from(line.textContent,char => {
      const mark = document.createElement('span');
      mark.className = name;
      mark.textContent = char;
      return mark;
    });
    line.replaceChildren(...marks);
    return marks;
  }
  // While he thinks, the words breathe from left to right.
  function ponder(line) {
    letters(line,'pondering').forEach((mark,i) => { mark.style.animationDelay = i*0.16 + 's'; });
  }
  // Each character fades in after the last. Reveal text already on the page, so layout and screen readers get all of it at once.
  function speak(parent, lines, next) {
    face(next);
    if (still.matches || !lines.length) return;
    const parts = lines.map(line => {
      const chars = Array.from(line.textContent);
      const marks = letters(line,'unsaid');
      return {line,chars,marks,at:0};
    });
    parent.classList.add('speaking');
    state.textContent = '說話中…';
    let n = 0;
    // A long answer appears faster, several characters at a time, so nobody waits minutes.
    const long = parent.classList.contains('long');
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
      if (!part) {
        // Let the last characters settle before the plain text returns.
        parent.classList.remove('speaking');
        state.textContent = '';
        show(mood,false);
        timer = setTimeout(() => finish?.(),650);
        return;
      }
      for (let i = 0; long && i < 6 && part.at < part.chars.length - 1; i++) part.marks[part.at++].className = 'ink';
      const char = part.chars[part.at++], pause = /[，。；：？！…、\n]/.test(char);
      part.marks[part.at - 1].className = 'ink';
      // Lips close at every pause and alternate every few characters.
      show(mood,!pause && n % 4 < 2);
      if (!pause && n++ % 2 === 0) beep();
      timer = setTimeout(step,!pause ? 45 : /[。？！…]/.test(char) && !long ? 340 : long ? 90 : 170);
    })();
    parent.addEventListener('click',() => finish?.(),{once:true});
  }
  document.addEventListener('visibilitychange',() => { if (document.hidden) finish?.(); });
  face('calm');
  return {face,speak,ponder};
})();
