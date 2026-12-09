// 보스 화면에서 보스를 누르면 찡그리며 흔들린다(장식용, 피해·기록 없음).
for (const el of document.querySelectorAll('[data-boss-poke]')) {
  let t = null;
  const poke = () => {
    if (el.classList.contains('is-ko')) return;
    el.classList.remove('is-hit'); void el.offsetWidth; el.classList.add('is-hit');
    clearTimeout(t); t = setTimeout(() => el.classList.remove('is-hit'), 450);
  };
  el.addEventListener('click', poke);
  el.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); poke(); } });
}
