/* 실시간 대결 화면: 서버와 1초마다 주고받으면서 상대 개수를 보여 주고, 둘이 같은 시각에 시작하게 한다.
 *
 * - 카메라·횟수 세기는 pose/app.js가 한다. 여기서는 #pose-root 이벤트만 듣고 보낸다.
 *     pose:ready → 서버에 '준비 완료'     pose:progress → 다음 동기화 때 내 개수를 보냄
 *     pose:result → 최종 결과(평균 템포 포함)를 보냄
 *     서버가 시작 시각을 정하면 → pose:go { startIn } 을 app.js로 보낸다
 * - 시작 시각은 서버 시계 기준 '앞으로 몇 초'(start_in)로 받는다. 기기 시계가 틀려도 같은 순간에 시작한다.
 *   (요청 왕복 시간의 절반만큼 빼서 보정)
 */
const root = document.getElementById('pose-root');
if (root && root.dataset.battle === '1') setup(root);

function setup(root) {
  const $ = (id) => document.getElementById(id);
  const el = {
    status: $('battle-status'),
    meCount: $('battle-me-count'), meSub: $('battle-me-sub'),
    otherCount: $('battle-other-count'), otherSub: $('battle-other-sub'),
    barMe: $('battle-bar-me'), barOther: $('battle-bar-other'),
    result: $('battle-result'), verdict: $('battle-verdict'), change: $('battle-change'),
    controls: $('battle-controls'), stop: $('pose-stop'),
  };
  const SYNC_MS = 1000;
  let ready = false, started = false, counting = false, finished = false, over = false, shown = false;
  let mine = { reps: 0, goodReps: 0 };
  let finalResult = null; // 아직 못 보낸 최종 결과
  let timer = null, busy = false;

  root.addEventListener('pose:ready', () => { ready = true; syncNow('ready'); });
  root.addEventListener('pose:start', () => { counting = true; });
  root.addEventListener('pose:progress', (e) => { mine = e.detail; showMine(); });
  root.addEventListener('pose:result', (e) => {
    counting = false;
    finished = true;
    const s = e.detail;
    mine = { reps: s.reps, goodReps: s.goodReps };
    showMine();
    finalResult = {
      reps: s.reps, good_reps: s.goodReps, partial_reps: s.partialReps, form_score: s.formScore,
      duration_sec: s.durationSec, source: s.source,
      avg_rep_sec: s.avgRepSec ?? '', tempo_sd: s.tempoSd ?? '',
    };
    syncNow('finish');
  });
  root.addEventListener('pose:cancel', () => {
    // 준비 전에 카메라를 껐다: 다시 [카메라로 시작]을 누르면 된다
    if (!started) { ready = false; }
  });

  schedule(0);

  function schedule(ms) {
    clearTimeout(timer);
    if (!over) timer = setTimeout(() => syncNow(), ms);
  }

  async function syncNow(forced) {
    if (busy) { if (forced) setTimeout(() => syncNow(forced), 200); return; }
    busy = true;
    const action = forced || (finalResult ? 'finish' : counting ? 'tick' : '');
    const params = { _csrf: root.dataset.csrf, action };
    if (action === 'tick') Object.assign(params, { reps: mine.reps, good_reps: mine.goodReps });
    if (action === 'finish' && finalResult) Object.assign(params, finalResult);
    try {
      const t0 = performance.now();
      const res = await fetch(root.dataset.syncUrl, {
        method: 'POST', body: new URLSearchParams(params), credentials: 'same-origin',
      });
      const rtt = performance.now() - t0;
      const data = await res.json();
      if (action === 'finish') finalResult = null; // 거절돼도 다시 보내지 않는다(마지막 실시간 개수로 판정)
      render(data, rtt);
    } catch (err) {
      el.status.textContent = '연결이 잠깐 끊겼어요. 다시 연결하는 중…';
    } finally {
      busy = false;
      schedule(SYNC_MS);
    }
  }

  function render(d, rtt) {
    const other = d.other;
    el.otherCount.textContent = String(other.good_reps);
    if (!counting && !finished) { mine = { reps: d.me.reps, goodReps: d.me.good_reps }; }
    showMine();
    el.otherSub.textContent = other.final ? `끝 · 전체 ${other.reps}회` : ['ready'].includes(d.phase)
      ? (other.ready ? '준비 완료' : '준비 중') : `전체 ${other.reps}회`;
    bars(mine.goodReps, other.good_reps);

    if (d.phase === 'ready') {
      el.status.textContent = ready
        ? `상대가 준비하기를 기다리는 중… (${d.ready_left}초 남음)`
        : `[카메라로 시작]을 눌러 위치를 맞춰 주세요. ${d.ready_left}초 안에 둘 다 준비해야 해요.`;
      el.meSub.textContent = ready ? '준비 완료' : '준비 중';
    } else if (d.phase === 'countdown' || d.phase === 'live') {
      if (!started && ready) {
        started = true;
        const startIn = d.start_in - rtt / 2000;
        root.dispatchEvent(new CustomEvent('pose:go', { detail: { startIn } }));
      }
      el.status.textContent = d.phase === 'countdown' ? '곧 시작해요! 자세를 잡아 주세요.'
        : (started ? '대결 중! 정자세로 최대한 많이!' : '대결이 이미 시작됐어요. 이 기기에서는 준비를 마치지 못했어요.');
      el.meSub.textContent = `전체 ${mine.reps}회`;
    } else if (d.phase === 'finishing') {
      el.status.textContent = '시간 끝! 상대 결과를 기다리는 중…';
    }
    if (d.error && d.phase !== 'done') el.status.textContent += ` (${d.error})`;
    if (d.result) finish(d);
  }

  function showMine() {
    el.meCount.textContent = String(mine.goodReps);
  }

  function bars(a, b) {
    const total = Math.max(1, a + b);
    el.barMe.style.flexGrow = String(a + b === 0 ? 1 : a / total);
    el.barOther.style.flexGrow = String(a + b === 0 ? 1 : b / total);
  }

  function finish(d) {
    if (shown) return;
    shown = true;
    over = true;
    clearTimeout(timer);
    if (el.stop && !el.stop.disabled) el.stop.click(); // 아직 카메라가 돌면 끈다
    const r = d.result;
    const titles = { win: '승리! 🎉', lose: '아쉽게 졌어요', draw: '무승부', cancelled: '대결이 취소됐어요' };
    el.verdict.textContent = titles[r.result] || '대결 끝';
    const parts = [];
    if (r.result === 'cancelled') parts.push('둘 다 준비하지 않았거나 기록이 없어서 랭킹 점수는 그대로예요.');
    else {
      if (r.rating !== null && r.rating !== undefined) parts.push(`랭킹 점수 ${r.rating >= 0 ? '+' : ''}${r.rating}점`);
    }
    el.change.textContent = parts.join(' · ');
    const fmt = (k, v) => {
      if (v === null || v === undefined) return '–';
      if (k === 'avg_rep_sec') return `${Number(v).toFixed(1)}초/회`;
      if (k === 'tempo_sd') return `±${Number(v).toFixed(1)}초`;
      return String(v);
    };
    el.result.querySelectorAll('[data-k]').forEach((td) => {
      const [who, k] = td.dataset.k.split('.');
      td.textContent = fmt(k, d[who][k]);
    });
    el.meCount.textContent = String(d.me.good_reps);
    el.otherCount.textContent = String(d.other.good_reps);
    bars(d.me.good_reps, d.other.good_reps);
    el.status.textContent = '';
    el.controls.hidden = true;
    el.result.hidden = false;
    el.result.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}
