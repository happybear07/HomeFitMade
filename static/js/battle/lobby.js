/* 실시간 대결 대기열: 1.5초마다 줄 서기 요청을 다시 보내고, 짝이 지어지면 대결 화면으로 간다.
 * 서버는 QUEUE_STALE(8초) 동안 요청이 없으면 나간 것으로 본다. 그래서 화면을 닫으면 자연스럽게 빠진다.
 */
const form = document.getElementById('battle-find');
if (form) setup(form);

function setup(form) {
  const $ = (id) => document.getElementById(id);
  const go = $('battle-go'), wait = $('battle-wait'), timeEl = $('battle-wait-time'), msg = $('battle-msg');
  const POLL_MS = 1500;
  let searching = false, timer = null, since = 0;

  form.addEventListener('submit', (e) => { e.preventDefault(); start(); });
  $('battle-cancel').addEventListener('click', () => stop(true));
  window.addEventListener('pagehide', () => { if (searching) stop(true); });

  function body() {
    return new URLSearchParams(new FormData(form));
  }

  function start() {
    if (searching) return;
    searching = true;
    since = Date.now();
    msg.textContent = '';
    go.hidden = true;
    wait.hidden = false;
    form.querySelectorAll('select').forEach((s) => { s.disabled = true; });
    tick();
  }

  function stop(leave) {
    const payload = body(); // select가 꺼지기 전 값이 필요 없으므로 _csrf만 있으면 된다
    searching = false;
    clearTimeout(timer);
    go.hidden = false;
    wait.hidden = true;
    form.querySelectorAll('select').forEach((s) => { s.disabled = false; });
    if (leave) navigator.sendBeacon(form.dataset.leaveUrl, payload);
  }

  async function tick() {
    if (!searching) return;
    const sec = Math.floor((Date.now() - since) / 1000);
    timeEl.textContent = `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
    try {
      // select가 disabled면 FormData에 안 들어가므로 잠깐 켜서 값을 읽는다
      form.querySelectorAll('select').forEach((s) => { s.disabled = false; });
      const data = body();
      form.querySelectorAll('select').forEach((s) => { s.disabled = true; });
      const res = await fetch(form.dataset.queueUrl, { method: 'POST', body: data, credentials: 'same-origin' });
      const json = await res.json();
      if (!searching) return;
      if (json.status === 'matched') { searching = false; location.href = json.url; return; }
      if (json.status === 'error') { stop(false); msg.textContent = json.message; return; }
    } catch (err) {
      msg.textContent = '연결이 잠깐 끊겼어요. 다시 시도하는 중…';
    }
    timer = setTimeout(tick, POLL_MS);
  }
}
