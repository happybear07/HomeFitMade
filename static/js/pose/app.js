/* 카메라/영상 파일로 푸시업·스쿼트 횟수 세기 (화면 연결 담당)
 *
 * - 영상은 서버로 절대 올리지 않는다. 브라우저 안에서 MediaPipe Pose Landmarker로 관절을 찾고,
 *   횟수 판정은 counter.js가 한다. 끝나면 숫자만 hidden input에 채워서 일반 form POST로 보낸다.
 * - MediaPipe는 처음 [시작]을 누를 때 jsdelivr에서 불러온다(페이지 첫 로딩을 가볍게).
 * - CSP 때문에 inline 이벤트, eval, new Function 을 쓰지 않는다. 이벤트는 전부 addEventListener.
 * - 실시간 대결(data-battle="1")에서는 화면 연결만 바꾼다. 서버와 주고받는 일은 battle/match.js가 맡고,
 *   둘은 #pose-root 위의 이벤트로만 이야기한다.
 *     app.js → match.js : pose:ready(위치 확인 통과) / pose:progress(개수 바뀜) / pose:result(끝, 최종 결과) / pose:cancel
 *     match.js → app.js : pose:go(detail.startIn초 뒤 시작, 서버가 정한 같은 시각)
 */
import { checkSetup, createCounter, EXERCISES } from './counter.js';

// 버전을 고정해 둔다 (2026-04-27 배포된 0.10.x 마지막 버전). wasm 폴더도 반드시 같은 버전이어야 한다.
import {countAt, capture} from './ghost.mjs';

export const MEDIAPIPE_VERSION = '0.10.35';
export const DEFAULT_WASM_BASE = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}/wasm`;
// 구글이 공개한 자세 인식 모델. lite 5.8MB(휴대폰용, 빠름) / full 9.4MB(PC용, 더 정확) / heavy 30MB(휴대폰엔 무거워 안 씀)
const MODEL_BASE = 'https://storage.googleapis.com/mediapipe-models/pose_landmarker';
export const MODEL_URLS = {
  lite: `${MODEL_BASE}/pose_landmarker_lite/float16/1/pose_landmarker_lite.task`,
  full: `${MODEL_BASE}/pose_landmarker_full/float16/1/pose_landmarker_full.task`,
};
export const DEFAULT_MODEL_URL = MODEL_URLS.lite;

/** 휴대폰·태블릿이면 lite, PC면 full. 휴대폰에서 full을 쓰면 프레임이 떨어져 빠른 반복을 놓친다. */
export function pickModel(env = globalThis) {
  const coarse = typeof env.matchMedia === 'function' && env.matchMedia('(pointer: coarse)').matches;
  const ua = (env.navigator && env.navigator.userAgent) || '';
  return coarse || /Android|iPhone|iPad|iPod|Mobile/i.test(ua) ? 'lite' : 'full';
}
const BUNDLE_URL = `https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@${MEDIAPIPE_VERSION}/vision_bundle.mjs`;

const NO_PERSON_MS = 5000; // 이 시간 동안 사람이 안 잡히면 안내
const READY_HOLD_MS = 700; // 준비 자세가 이만큼 유지되면 카운트다운 시작
const COUNTDOWN_MS = 3000; // 3, 2, 1
const BAD_GRACE_MS = 600; // 카운트다운 중 이만큼 넘게 자세가 무너지면 취소(한 프레임 흔들림은 봐줌)

// 그림으로 이을 관절 쌍 (MediaPipe 번호)
const BONES = [
  [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
  [11, 23], [12, 24], [23, 24],
  [23, 25], [25, 27], [27, 29], [27, 31], [29, 31],
  [24, 26], [26, 28], [28, 30], [28, 32], [30, 32],
];

const MSG = {
  loading: '자세 인식 모델을 불러오는 중이에요… (처음 한 번은 몇 초 걸려요)',
  modelFail: '자세 인식 모델을 불러오지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요.',
  cameraDenied: '카메라 권한이 거부되었어요. 주소창 옆 카메라 아이콘에서 권한을 허용한 뒤 다시 눌러 주세요.',
  cameraMissing: '사용할 수 있는 카메라를 찾지 못했어요.',
  cameraBusy: '카메라를 다른 프로그램이 쓰고 있어요. 다른 앱을 닫고 다시 시도해 주세요.',
  cameraInsecure: '카메라는 https 주소나 localhost에서만 쓸 수 있어요.',
  cameraFail: '카메라를 켜지 못했어요.',
  videoFail: '이 영상 파일은 재생할 수 없어요. mp4(H.264) 파일로 다시 시도해 주세요.',
  noPerson: '5초 동안 사람이 보이지 않아요. 몸 전체가 화면에 들어오게 2~3m 떨어져 옆모습을 찍어 주세요.',
  running: '측정 중이에요. 화면 안에서 운동해 주세요.',
  setup: '촬영 위치를 맞추는 중이에요. ',
  countdown: (n) => `좋아요! ${n}초 뒤에 시작해요. 그대로 있어요.`,
  portraitPushup: ' (휴대폰을 가로로 눕히면 몸이 더 크게 잡혀요)',
  notStarted: '측정을 시작하기 전에 멈췄어요.',
  done: {
    user: '측정을 멈췄어요.',
    timeout: '시간이 다 됐어요!',
    ended: '영상 분석이 끝났어요.',
  },
  saveHint: ' 결과를 확인하고 [저장]을 눌러 주세요.',
};

const root = document.getElementById('pose-root');
if (root) setup(root);

function setup(root) {
  const $ = (id) => document.getElementById(id);
  const el = {
    select: $('pose-exercise'),
    cameraBtn: $('pose-camera'),
    fileInput: $('pose-file'),
    stopBtn: $('pose-stop'),
    video: $('pose-video'),
    canvas: $('pose-canvas'),
    count: $('pose-count'),
    feedback: $('pose-feedback'),
    status: $('pose-status'),
    timer: $('pose-timer'),
    form: $('pose-result'),
    saveBtn: $('pose-save'),
  };
  const ctx = el.canvas.getContext('2d');

  // 설정값 (템플릿의 data-* 속성, 비어 있으면 기본값)
  const timeLimit = Number(root.dataset.timeLimit) || 0; // 초, 0이면 제한 없음
  const wasmBase = root.dataset.wasmBase || DEFAULT_WASM_BASE;
  const modelUrl = root.dataset.modelUrl || MODEL_URLS[pickModel()];
  const locked = root.dataset.lockExercise === '1'; // 챌린지면 운동 종류 고정
  const cameraCoach = root.dataset.cameraCoach === '1';
  const raidGoal = Math.max(0, Number(root.dataset.raidGoal) || 0);
  const ghostActive = cameraCoach && root.dataset.ghost === '1';
  const ghostTrace = JSON.parse(root.dataset.ghostTrace || '[]');
  let trace = [];
  let currentGood = 0;
  const battle = root.dataset.battle === '1'; // 실시간 대결: 상대와 같은 시각에 시작
  const pick = (v) => (EXERCISES.includes(v) ? v : 'pushup');
  let exercise = pick(root.dataset.exercise);

  // 실행 중 상태
  let landmarkerPromise = null; // 모델은 한 번만 만든다
  let landmarker = null;
  let counter = createCounter(exercise);
  let running = false;
  // 카메라는 setup(촬영 위치 확인) → countdown → counting 순서. 영상 파일은 바로 counting.
  let mode = 'idle';
  let readySince = null; // 준비 자세가 시작된 시각
  let badSince = null; // 카운트다운 중 자세가 무너진 시각
  let countdownEnd = 0;
  let lastBeepSec = 0;
  let countStartPerf = 0; // 실제로 세기 시작한 시각
  let lastReps = 0;
  let lastSent = { reps: 0, goodReps: 0 }; // 대결: 마지막으로 알린 개수
  let audio = null;
  let busy = false; // 모델/카메라 준비 중
  let source = null; // 'camera' | 'file'
  let stream = null;
  let objectUrl = null;
  let frameHandle = null;
  let startPerf = 0; // 카메라 시작 시각 (performance.now)
  let lastTs = -1; // 이번 측정에서 처리한 마지막 프레임 시각(ms)
  // MediaPipe 타임스탬프는 모델을 다시 만들지 않는 한 측정이 바뀌어도 계속 커져야 한다.
  // 그래서 측정마다 '이전 측정의 마지막 값 + 1'을 더해서 넘긴다.
  let mpLastTs = 0;
  let mpOffset = 0;
  let lastSeenTs = 0; // 마지막으로 사람이 보인 시각
  let noPersonShown = false;

  el.select.value = exercise;
  if (locked) el.select.disabled = true;
  el.saveBtn.disabled = true;
  el.stopBtn.disabled = true;
  renderReadouts(counter.summary(), 0);
  setStatus('');
  el.feedback.textContent = '';

  // ---------- 이벤트 연결 ----------
  el.cameraBtn.addEventListener('click', () => start('camera'));
  el.fileInput.addEventListener('change', () => {
    const file = el.fileInput.files && el.fileInput.files[0];
    el.fileInput.value = ''; // 같은 파일을 다시 골라도 change가 나도록
    if (file) start('file', file);
  });
  el.stopBtn.addEventListener('click', () => stop('user'));
  el.select.addEventListener('change', onExerciseChange);
  showGuide();
  el.video.addEventListener('ended', () => { if (running && source === 'file') stop('ended'); });
  el.video.addEventListener('error', () => {
    if (source === 'file' && (running || busy)) { setStatus(MSG.videoFail); stop('error'); }
  });
  // 실시간 대결: 서버가 정한 시작 시각(startIn초 뒤)에 맞춰 카운트다운
  root.addEventListener('pose:go', (e) => {
    if (!running || !['setup', 'waiting', 'countdown'].includes(mode)) return;
    const startIn = Number(e.detail && e.detail.startIn) || 0;
    if (startIn <= 0) { beginCounting(startIn); return; } // 늦게 받았으면 서버 시각에 맞춰 바로 시작
    mode = 'countdown';
    countdownEnd = performance.now() + startIn * 1000;
    lastBeepSec = 0;
    badSince = null;
  });
  // 페이지를 떠나면 카메라를 확실히 끈다
  window.addEventListener('pagehide', () => { if (running) stop('user'); releaseMedia(); });

  function onExerciseChange() {
    if (locked) { el.select.value = exercise; return; }
    exercise = pick(el.select.value);
    showGuide();
    if (running && source === 'camera') enterSetup(); // 운동을 바꾸면 위치 확인부터 다시
    resetCounter();
    // 이전 결과는 다른 운동 것이므로 저장하지 못하게 한다
    el.saveBtn.disabled = true;
  }

  function resetCounter() {
    counter = createCounter(exercise, { aspect: videoAspect() });
    renderReadouts(counter.summary(), running ? elapsedSec() : 0);
    el.feedback.textContent = '';
  }

  // ---------- 모델 불러오기 ----------
  function loadLandmarker() {
    if (!landmarkerPromise) {
      landmarkerPromise = (async () => {
        const vision = await import(BUNDLE_URL);
        const fileset = await vision.FilesetResolver.forVisionTasks(wasmBase);
        const make = (delegate) => vision.PoseLandmarker.createFromOptions(fileset, {
          baseOptions: { modelAssetPath: modelUrl, delegate },
          runningMode: 'VIDEO',
          numPoses: 1,
        });
        try {
          return await make('GPU');
        } catch (gpuErr) {
          console.warn('GPU 실패, CPU로 다시 시도', gpuErr);
          return await make('CPU');
        }
      })();
      // 실패하면 다음 클릭 때 다시 시도할 수 있게 비워 둔다
      landmarkerPromise.catch(() => { landmarkerPromise = null; });
    }
    return landmarkerPromise;
  }

  // ---------- 시작 ----------
  async function start(kind, file) {
    if (running || busy || ((cameraCoach || raidGoal) && kind !== 'camera')) return;
    if (raidGoal) emit('raid:reset', {});
    busy = true;
    setControls();
    el.saveBtn.disabled = true;

    try {
      setStatus(MSG.loading);
      try {
        landmarker = await loadLandmarker();
      } catch (err) {
        console.error(err);
        setStatus(MSG.modelFail);
        return;
      }

      source = kind;
      trace = []; currentGood = 0;
      if (kind === 'camera') {
        if (!(await openCamera())) return;
      } else if (!(await openFile(file))) {
        return;
      }

      // 셀카 카메라는 거울처럼 보이게 좌우 반전 (영상과 캔버스 둘 다). 판정에는 영향 없음
      const mirror = kind === 'camera' ? 'scaleX(-1)' : '';
      el.video.style.transform = mirror;
      el.canvas.style.transform = mirror;

      counter = createCounter(exercise, { aspect: videoAspect() });
      clearResultInputs();
      startPerf = performance.now();
      lastTs = -1;
      mpOffset = mpLastTs + 1;
      lastSeenTs = 0;
      noPersonShown = false;
      lastReps = 0;
      running = true;
      el.feedback.textContent = '';
      renderReadouts(counter.summary(), 0);
      if (kind === 'camera') {
        unlockAudio();
        enterSetup();
      } else {
        mode = 'counting';
        setStatus(MSG.running);
      }
      scheduleFrame();
    } finally {
      busy = false;
      setControls();
    }
  }

  async function openCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus(MSG.cameraInsecure);
      return false;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        // 앞 카메라: 화면을 보면서 자세를 맞출 수 있다. 640x480이면 인식에 충분하고 휴대폰이 덜 뜨거워진다.
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 30, max: 30 } },
        audio: false,
      });
    } catch (err) {
      console.error(err);
      const name = err && err.name;
      if (name === 'NotAllowedError' || name === 'SecurityError') setStatus(MSG.cameraDenied);
      else if (name === 'NotFoundError' || name === 'OverconstrainedError') setStatus(MSG.cameraMissing);
      else if (name === 'NotReadableError') setStatus(MSG.cameraBusy);
      else setStatus(MSG.cameraFail);
      return false;
    }
    el.video.removeAttribute('src');
    el.video.srcObject = stream;
    return playVideo(MSG.cameraFail);
  }

  async function openFile(file) {
    objectUrl = URL.createObjectURL(file); // 파일은 내 컴퓨터 안에서만 재생 (업로드 없음)
    el.video.srcObject = null;
    el.video.muted = true; // 처음부터 음소거 (자동재생 허용 조건)
    el.video.loop = false;
    el.video.src = objectUrl;
    return playVideo(MSG.videoFail);
  }

  async function playVideo(failMsg) {
    el.video.muted = true;
    el.video.playsInline = true;
    try {
      await el.video.play();
    } catch (err) {
      console.error(err);
      setStatus(failMsg);
      releaseMedia();
      return false;
    }
    // 영상 크기를 아직 모르면 잠깐 기다린다 (최대 1초, 각도 보정용 가로세로 비율에 필요)
    if (!el.video.videoWidth) await Promise.race([once(el.video, 'resize'), delay(1000)]);
    return true;
  }

  // ---------- 프레임 처리 ----------
  const hasVideoFrameCallback = 'requestVideoFrameCallback' in HTMLVideoElement.prototype;

  function scheduleFrame() {
    frameHandle = hasVideoFrameCallback
      ? el.video.requestVideoFrameCallback(onFrame)
      : requestAnimationFrame(onFrame);
  }

  function cancelFrame() {
    if (frameHandle === null) return;
    if (hasVideoFrameCallback) el.video.cancelVideoFrameCallback(frameHandle);
    else cancelAnimationFrame(frameHandle);
    frameHandle = null;
  }

  function onFrame() {
    frameHandle = null;
    if (!running) return;
    processFrame();
    if (running) scheduleFrame();
  }

  function processFrame() {
    const video = el.video;
    // 타임스탬프: 파일은 영상 시간, 카메라는 시작 후 경과 시간. 이전보다 커야만 처리
    const ts = source === 'file' ? video.currentTime * 1000 : performance.now() - startPerf;
    const elapsed = elapsedSec();

    if (mode === 'counting' && timeLimit > 0 && elapsed >= timeLimit) { stop('timeout'); return; }
    if (video.readyState < 2 || ts <= lastTs) { if (mode === 'counting') renderTimer(elapsed); return; }
    lastTs = ts;

    let landmarks = null;
    try {
      mpLastTs = mpOffset + ts;
      const result = landmarker.detectForVideo(video, mpLastTs);
      landmarks = result.landmarks && result.landmarks[0] ? result.landmarks[0] : null;
    } catch (err) {
      console.error(err); // 한 프레임 실패는 건너뛴다
    }

    if (mode !== 'counting') { setupFrame(landmarks); return; }

    // 사람 감지 여부 (5초 안내)
    if (landmarks) {
      lastSeenTs = ts;
      if (noPersonShown) { noPersonShown = false; setStatus(MSG.running); }
    } else if (!noPersonShown && ts - lastSeenTs > NO_PERSON_MS) {
      noPersonShown = true;
      setStatus(MSG.noPerson);
    }

    const countTs = source === 'file' ? ts : performance.now() - countStartPerf;
    const state = counter.update(landmarks, countTs);
    if (raidGoal) {
      emit('raid:progress', {goodReps: state.goodReps});
      if (state.goodReps >= raidGoal) { renderReadouts(state, elapsed); stop('goal'); return; }
    }
    if (cameraCoach) {
      capture(trace, state.goodReps, elapsed * 1000);
      currentGood = state.goodReps;
    }
    if (state.reps > lastReps) { lastReps = state.reps; beep(880, 0.08); }
    if (battle && (state.reps !== lastSent.reps || state.goodReps !== lastSent.goodReps)) {
      lastSent = { reps: state.reps, goodReps: state.goodReps };
      emit('pose:progress', lastSent);
    }
    draw(landmarks, state.visible);
    renderReadouts(state, elapsed);
  }

  // ---------- 촬영 위치 확인 → 카운트다운 ----------
  function enterSetup() {
    mode = 'setup';
    readySince = null;
    badSince = null;
    el.count.textContent = '–';
    renderTimer(0);
    el.feedback.textContent = '';
    setStatus(MSG.setup);
  }

  function setupFrame(landmarks) {
    const now = performance.now();
    const check = checkSetup(landmarks, exercise, { aspect: videoAspect() });
    draw(landmarks, check.ok);

    if (mode === 'waiting') {
      // 대결: 나는 준비 완료, 상대를 기다린다(자세는 풀어도 된다)
      el.feedback.textContent = '준비 완료! 상대를 기다리는 중이에요';
      return;
    }
    if (mode === 'countdown') {
      // 대결은 둘이 같은 시각에 시작해야 하므로 자세가 흐트러져도 카운트다운을 취소하지 않는다
      if (check.ok) badSince = null;
      else if (badSince === null) badSince = now;
      if (!battle && badSince !== null && now - badSince > BAD_GRACE_MS) { enterSetup(); return; }
      const left = Math.ceil((countdownEnd - now) / 1000);
      if (left <= 0) { beginCounting(); return; }
      if (left !== lastBeepSec) { lastBeepSec = left; beep(440, 0.1); }
      el.count.textContent = String(left);
      setStatus(MSG.countdown(left));
      return;
    }

    // setup: 문제를 하나씩 알려 주고, 준비 자세가 잠깐 유지되면 카운트다운
    if (!check.ok) {
      readySince = null;
      // 바닥에서 하는 운동(스쿼트 말고 전부)은 몸이 가로로 길어서 휴대폰을 눕혀야 크게 잡힌다
      const portrait = exercise !== 'squat' && videoAspect() < 1 ? MSG.portraitPushup : '';
      el.feedback.textContent = check.hint;
      setStatus(MSG.setup + portrait);
      return;
    }
    el.feedback.textContent = '좋아요, 그대로 있어요!';
    if (readySince === null) readySince = now;
    if (now - readySince >= READY_HOLD_MS) {
      if (battle) {
        mode = 'waiting';
        setStatus('위치 확인 완료. 상대가 준비되면 둘이 동시에 시작해요.');
        emit('pose:ready', {});
        return;
      }
      mode = 'countdown';
      countdownEnd = now + COUNTDOWN_MS;
      lastBeepSec = 0;
      badSince = null;
    }
  }

  // lateSec: 대결 시작 신호를 늦게 받았을 때 이미 지난 시간(음수). 타이머를 서버 시각에 맞춘다.
  function beginCounting(lateSec = 0) {
    mode = 'counting';
    countStartPerf = performance.now() + Math.min(0, lateSec) * 1000;
    counter = createCounter(exercise, { aspect: videoAspect() });
    lastReps = 0;
    lastSent = { reps: 0, goodReps: 0 };
    trace = []; currentGood = 0;
    emit('pose:start', {});
    lastSeenTs = performance.now() - startPerf;
    beep(1046, 0.25);
    if (navigator.vibrate) navigator.vibrate(150);
    el.feedback.textContent = '시작!';
    setStatus(MSG.running);
    renderReadouts(counter.summary(), 0);
  }

  // 짧은 삐 소리 (휴대폰을 멀리 두고 해도 시작·횟수를 알 수 있게). 소리 파일 없이 WebAudio로 만든다.
  function unlockAudio() {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC && !audio) audio = new AC();
      if (audio && audio.state === 'suspended') audio.resume();
    } catch (err) {
      audio = null;
    }
  }

  function beep(freq, seconds) {
    if (!audio) return;
    try {
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.15, audio.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, audio.currentTime + seconds);
      osc.connect(gain).connect(audio.destination);
      osc.start();
      osc.stop(audio.currentTime + seconds);
    } catch (err) {
      // 소리는 없어도 된다
    }
  }

  // 운동에 맞는 촬영 가이드만 보여 준다
  function showGuide() {
    document.querySelectorAll('[data-guide]').forEach((node) => {
      node.hidden = !node.dataset.guide.split(' ').includes(exercise);
    });
  }

  // ---------- 그리기 ----------
  function draw(landmarks, ok) {
    const video = el.video;
    const cw = video.clientWidth, ch = video.clientHeight;
    const dpr = window.devicePixelRatio || 1;
    // 캔버스 크기를 영상이 화면에 보이는 크기와 같게 맞춘다
    if (el.canvas.width !== Math.round(cw * dpr) || el.canvas.height !== Math.round(ch * dpr)) {
      el.canvas.width = Math.round(cw * dpr);
      el.canvas.height = Math.round(ch * dpr);
      el.canvas.style.width = cw + 'px';
      el.canvas.style.height = ch + 'px';
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cw, ch);
    if (!landmarks || !video.videoWidth) return;

    // object-fit: contain → 영상이 실제로 그려진 영역(가운데 정렬, 여백 있음)을 계산
    const scale = Math.min(cw / video.videoWidth, ch / video.videoHeight);
    const dw = video.videoWidth * scale, dh = video.videoHeight * scale;
    const ox = (cw - dw) / 2, oy = (ch - dh) / 2;
    const px = (p) => [ox + p.x * dw, oy + p.y * dh];
    const shown = (p) => p && (p.visibility ?? 1) >= 0.5;

    ctx.lineWidth = 4;
    ctx.strokeStyle = ok ? 'rgba(46, 204, 113, 0.9)' : 'rgba(241, 196, 15, 0.9)';
    ctx.beginPath();
    for (const [a, b] of BONES) {
      const p = landmarks[a], q = landmarks[b];
      if (!shown(p) || !shown(q)) continue;
      const [x1, y1] = px(p), [x2, y2] = px(q);
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
    }
    ctx.stroke();

    ctx.fillStyle = '#ffffff';
    for (let i = 11; i < landmarks.length; i++) {
      if (!shown(landmarks[i])) continue;
      const [x, y] = px(landmarks[i]);
      ctx.beginPath();
      ctx.arc(x, y, 5, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // ---------- 표시 ----------
  function renderReadouts(state, elapsed) {
    el.count.textContent = String(state.reps);
    if (state.feedback !== undefined) {
      // 피드백이 없고 1회 이상 했으면 칭찬, 아니면 비움
      el.feedback.textContent = state.feedback || (state.reps > 0 && state.visible ? '좋은 자세예요!' : '');
    }
    renderTimer(elapsed);
  }

  function renderTimer(elapsed) {
    if (cameraCoach) {
      $('ghost-current').textContent = String(currentGood);
      if (ghostActive) {
        const past = countAt(ghostTrace, Math.max(0, elapsed * 1000));
        $('ghost-past').textContent = String(past);
        const delta = currentGood - past;
        $('ghost-delta').textContent = delta === 0 ? '동점' : (delta > 0 ? '+' : '') + delta + '회 차이';
      }
    }
    const sec = timeLimit > 0 ? Math.max(0, timeLimit - elapsed) : elapsed;
    const whole = timeLimit > 0 ? Math.ceil(sec) : Math.floor(sec);
    const m = Math.floor(whole / 60), s = whole % 60;
    el.timer.textContent = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }

  function setStatus(text) {
    el.status.textContent = text;
  }

  function setControls() {
    const active = running || busy;
    el.cameraBtn.disabled = active;
    el.fileInput.disabled = active;
    el.stopBtn.disabled = !running;
  }

  // ---------- 종료 ----------
  function stop(reason) {
    if (!running) { releaseMedia(); return; }
    running = false;
    cancelFrame();
    if (mode !== 'counting') {
      // 위치 확인·카운트다운 중에 멈추면 결과가 없다
      mode = 'idle';
      emit('pose:cancel', {});
      if (raidGoal) emit('raid:reset', {});
      releaseMedia();
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, el.canvas.width, el.canvas.height);
      el.count.textContent = '0';
      el.feedback.textContent = '';
      setStatus(MSG.notStarted);
      setControls();
      return;
    }
    const duration = (raidGoal ? Math.ceil : Math.round)(Math.min(elapsedSec(), timeLimit > 0 ? timeLimit : Infinity));
    mode = 'idle';
    const usedSource = source;
    releaseMedia();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, el.canvas.width, el.canvas.height);

    // 결과 숫자만 폼에 채운다
    const s = counter.summary();
    setInput('exercise', exercise);
    setInput('reps', s.reps);
    setInput('good_reps', s.goodReps);
    setInput('partial_reps', s.partialReps);
    setInput('form_score', s.formScore);
    setInput('duration_sec', duration);
    setInput('source', usedSource);
    setInput('avg_rep_sec', s.avgRepSec ?? '');
    setInput('tempo_sd', s.tempoSd ?? '');
    if (cameraCoach) {
      setInput('trace_ms', JSON.stringify(trace));
      setInput('finish_reason', reason);
    }
    el.count.textContent = String(s.reps);
    renderTimer(duration);

    if (battle) {
      // 대결 결과는 match.js가 서버로 보낸다(폼 저장 버튼 없음)
      emit('pose:result', { ...s, durationSec: duration, source: usedSource });
      setStatus(MSG.done[reason] || MSG.done.user);
    } else if (raidGoal) {
      if (reason === 'goal' && s.goodReps === raidGoal) {
        setStatus('목표 달성! 필살기 발동!');
        el.saveBtn.disabled = false;
        emit('raid:goal', {});
      } else {
        emit('raid:reset', {});
        setStatus('세트를 중단했어요. 미완료 피해는 저장되지 않아요.');
        el.saveBtn.disabled = true;
      }
    } else if (cameraCoach && reason !== 'timeout') {
      setStatus('측정을 중단했어요. 결과는 저장되지 않아요.');
      el.saveBtn.disabled = true;
    } else if (reason !== 'error') {
      setStatus((MSG.done[reason] || MSG.done.user) + MSG.saveHint);
      el.saveBtn.disabled = false;
    }
    setControls();
  }

  // 카메라 끄기 + 파일 URL 해제
  function releaseMedia() {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    el.video.pause();
    el.video.srcObject = null;
    if (objectUrl) {
      el.video.removeAttribute('src');
      el.video.load();
      URL.revokeObjectURL(objectUrl);
      objectUrl = null;
    }
  }

  // ---------- 작은 도우미 ----------
  function elapsedSec() {
    if (source === 'file') return el.video.currentTime || 0;
    return mode === 'counting' ? (performance.now() - countStartPerf) / 1000 : 0;
  }

  function videoAspect() {
    const v = el.video;
    return v.videoWidth && v.videoHeight ? v.videoWidth / v.videoHeight : 1;
  }

  function emit(type, detail) {
    root.dispatchEvent(new CustomEvent(type, { detail }));
  }

  function setInput(name, value) {
    const input = el.form.querySelector(`input[name="${name}"]`);
    if (input) input.value = String(value);
  }

  function clearResultInputs() {
    ['reps', 'good_reps', 'partial_reps', 'form_score', 'duration_sec', 'source', 'avg_rep_sec', 'tempo_sd']
      .forEach((n) => setInput(n, ''));
  }

  function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
  }

  function once(target, type) {
    return new Promise((resolve) => target.addEventListener(type, resolve, { once: true }));
  }
}
