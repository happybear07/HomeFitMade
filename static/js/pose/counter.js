/* 자세 분석 + 횟수 세기 (순수 로직)
 *
 * - DOM도 MediaPipe도 쓰지 않는다. 랜드마크 배열만 받아서 계산하므로 Node에서 바로 테스트할 수 있다.
 *   (테스트: node --test "tests/js/*.test.mjs")
 * - 화면/카메라/모델 연결은 app.js가 맡는다.
 *
 * 동작 요약
 * 1) 왼쪽/오른쪽 중 더 잘 보이는 쪽 관절만 쓴다(옆에서 찍는다고 가정).
 * 2) 관절 각도(팔꿈치 또는 무릎)를 EMA로 부드럽게 만든다 → 떨림 때문에 두 번 세는 일을 막는다.
 * 3) 각도로 'up'/'down' 단계를 판단하고, down → up 으로 돌아올 때 1회로 센다.
 * 4) 한 번 내려갔다 올라오는 동안의 최저 각도·자세를 기록해서 좋은 자세인지, 덜 내려갔는지 판단한다.
 * 5) 센 시각을 모아서 평균 템포(1회에 몇 초)와 리듬이 얼마나 일정한지(표준편차)를 낸다.
 */

// 피드백 문장 (키는 issues 집계에 쓰는 이유 코드)
export const FEEDBACK = {
  shallowPushup: '팔을 더 굽혀 내려가세요',
  sag: '허리가 처졌어요',
  pike: '엉덩이가 너무 높아요',
  shallowSquat: '더 깊이 앉으세요',
  lean: '상체를 조금 더 세우세요',
  shallowBridge: '엉덩이를 더 높이 올리세요',
  feetFar: '발을 엉덩이 쪽으로 조금 당기세요',
  feetNear: '발을 엉덩이에서 조금 멀리 두세요',
  shallowLegRaise: '다리를 더 높이 올리세요',
  bentLegs: '무릎을 펴고 다리를 올리세요',
  framing: '몸 전체가 화면에 보이게 옆에서 찍어 주세요',
};

// MediaPipe Pose 랜드마크 번호 (왼쪽 / 오른쪽)
const LEFT = { shoulder: 11, elbow: 13, wrist: 15, hip: 23, knee: 25, ankle: 27 };
const RIGHT = { shoulder: 12, elbow: 14, wrist: 16, hip: 24, knee: 26, ankle: 28 };

// 운동별 기준값 (단위: 도). 근거와 고른 이유는 docs/battle-scoring.md 3장.
//   joint  : 횟수를 세는 관절 각 [a, 꼭짓점, c]
//   keys   : 꼭 보여야 하는 관절
//   up     : 쉬는(시작) 자세 경계. down: 끝까지 움직인 경계. partial: 이만큼은 움직였지만 down에 못 미침 → 덜 움직임
//   invert : 브릿지처럼 각도가 '커지는' 쪽이 운동 방향이면 true (쉬는 자세 = up보다 작음, 끝까지 = down보다 큼)
//   form   : 정자세 판정에 쓰는 값 → line(몸 일직선 [어깨, 엉덩이, lineEnd]), lean(상체 기울기), knee(무릎 각)
//   setup  : 시작 자세 확인 방식 → plank(엎드려 팔 폄), stand(선 자세), lying(바닥에 누움)
//   minRepMs: 이보다 빨리 끝난 반복은 무시(사람이 정자세로 낼 수 없는 속도). 서버 challenge.py의 MIN_REP_SEC와 같다
const RULES = {
  pushup: {
    joint: ['shoulder', 'elbow', 'wrist'], // 팔꿈치 각도
    keys: ['shoulder', 'elbow', 'wrist', 'hip', 'ankle'],
    up: 155, down: 95, partial: 130,
    shallowIssue: 'shallowPushup', form: 'line', lineEnd: 'ankle', setup: 'plank', startHint: 'startPushup',
    minRepMs: 600,
  },
  knee_pushup: {
    joint: ['shoulder', 'elbow', 'wrist'],
    keys: ['shoulder', 'elbow', 'wrist', 'hip', 'knee'], // 무릎을 대므로 몸 일직선은 어깨-엉덩이-무릎
    up: 155, down: 95, partial: 130,
    shallowIssue: 'shallowPushup', form: 'line', lineEnd: 'knee', setup: 'plank', startHint: 'startKneePushup',
    minRepMs: 500,
  },
  squat: {
    joint: ['hip', 'knee', 'ankle'], // 무릎 각도
    keys: ['shoulder', 'hip', 'knee', 'ankle'],
    up: 160, down: 100, partial: 130,
    shallowIssue: 'shallowSquat', form: 'lean', setup: 'stand', startHint: 'startSquat',
    minRepMs: 700,
  },
  bridge: {
    joint: ['shoulder', 'hip', 'knee'], // 엉덩이 각도: 누우면 약 130도, 다 올리면 170도 이상
    keys: ['shoulder', 'hip', 'knee', 'ankle'],
    invert: true, up: 145, down: 165, partial: 155,
    shallowIssue: 'shallowBridge', form: 'knee', setup: 'lying', startHint: 'startBridge',
    minRepMs: 700,
  },
  leg_raise: {
    joint: ['shoulder', 'hip', 'ankle'], // 엉덩이 각도: 다리를 내리면 180도, 올리면 작아진다
    keys: ['shoulder', 'hip', 'knee', 'ankle'],
    up: 160, down: 100, partial: 130,
    shallowIssue: 'shallowLegRaise', form: 'knee', setup: 'lying', startHint: 'startLegRaise',
    minRepMs: 1000,
  },
};

/** 개수를 셀 수 있는 운동 키 (화면의 운동 선택과 서버 목록이 이것과 같아야 한다) */
export const EXERCISES = Object.keys(RULES);

const MIN_BODY_LINE = 155; // 푸시업류: 어깨-엉덩이-발목(무릎)이 이 각도보다 꺾이면 몸이 일직선이 아님
const SQUAT_MAX_LEAN = 50; // 앉은 자세에서 상체가 수직에서 이 각도보다 기울면 감점
const BRIDGE_KNEE = [70, 110]; // 브릿지 정점에서 무릎 각이 이 범위 밖이면 발 위치가 나쁨
const LEG_RAISE_MIN_KNEE = 150; // 레그 레이즈 정점에서 무릎이 이보다 굽으면 다리를 편 게 아님

/** b를 꼭짓점으로 하는 각 abc (0~180도). 점은 {x, y}. */
export function angle(a, b, c) {
  const v1x = a.x - b.x, v1y = a.y - b.y;
  const v2x = c.x - b.x, v2y = c.y - b.y;
  const cross = v1x * v2y - v1y * v2x;
  const dot = v1x * v2x + v1y * v2y;
  return Math.abs((Math.atan2(cross, dot) * 180) / Math.PI);
}

/** 상체(엉덩이→어깨)가 수직에서 얼마나 기울었는지 (도). y는 아래로 커진다. */
function torsoLean(shoulder, hip) {
  const dx = shoulder.x - hip.x;
  const dy = hip.y - shoulder.y; // 위쪽이 +가 되도록 뒤집음
  return Math.abs((Math.atan2(dx, dy) * 180) / Math.PI);
}

/** 엉덩이가 어깨→발목 직선보다 아래(y가 더 큼)에 있으면 true = 허리 처짐 */
function hipBelowLine(shoulder, hip, ankle) {
  const dx = ankle.x - shoulder.x;
  if (Math.abs(dx) < 1e-9) return false; // 몸이 수직이면 판단 불가 → 처짐 아님으로 본다
  const lineY = shoulder.y + ((ankle.y - shoulder.y) * (hip.x - shoulder.x)) / dx;
  return hip.y > lineY;
}

// ---------- 촬영 위치 확인 (횟수 세기 전에 '잘 보이는 각도'인지 본다) ----------

export const SETUP_HINT = {
  noPerson: '화면에 사람이 보이지 않아요. 카메라 앞으로 와 주세요',
  body: '머리부터 발끝까지 화면에 들어오게 조금 더 멀리 가 주세요',
  edge: '몸이 화면 가장자리에 걸렸어요. 가운데로 와 주세요',
  far: '몸이 너무 작게 보여요. 조금 더 가까이 와 주세요',
  front: '옆모습이 보이게 카메라 쪽에서 몸을 90도 돌려 주세요',
  startPushup: '팔을 쭉 펴고 엎드린 자세로 준비해 주세요',
  startKneePushup: '무릎을 바닥에 대고 팔을 쭉 편 자세로 준비해 주세요',
  startSquat: '똑바로 서서 준비해 주세요',
  startBridge: '무릎을 세우고 바닥에 등을 대고 누워 주세요',
  startLegRaise: '다리를 쭉 펴고 바닥에 등을 대고 누워 주세요',
};

const EDGE = 0.02; // 화면 가장자리 여유 (정규화 좌표)
const MIN_SPAN = 0.3; // 몸이 화면의 이 비율보다 작으면 너무 멀다
const MAX_SIDE_RATIO = 0.5; // (어깨 폭 또는 골반 폭) ÷ 상체 길이. 이보다 크면 정면에 가깝다

/** 왼쪽/오른쪽 중 더 잘 보이는 쪽의 관절 번호 묶음 */
function betterSide(landmarks) {
  const avg = (side) => {
    const ids = Object.values(side);
    return ids.reduce((sum, i) => sum + (landmarks[i]?.visibility ?? 0), 0) / ids.length;
  };
  return avg(LEFT) >= avg(RIGHT) ? LEFT : RIGHT;
}

/**
 * 횟수를 세기 전에 촬영 위치가 괜찮은지 본다.
 * 순서대로 검사해서 처음 걸린 문제 하나만 알려 준다(사용자가 한 번에 하나씩 고치게).
 * @returns {{ok: boolean, code: string|null, hint: string|null}}
 */
export function checkSetup(landmarks, exercise, opts = {}) {
  const rule = RULES[exercise];
  if (!rule) throw new Error(`알 수 없는 운동: ${exercise}`);
  const minVisibility = opts.minVisibility ?? 0.5;
  const aspect = opts.aspect ?? 1;
  const fail = (code) => ({ ok: false, code, hint: SETUP_HINT[code] });

  if (!Array.isArray(landmarks) || landmarks.length < 33) return fail('noPerson');
  const side = betterSide(landmarks);
  const raw = rule.keys.map((k) => landmarks[side[k]]);

  // 1) 필요한 관절이 다 보이는가
  if (raw.some((lm) => !lm || (lm.visibility ?? 0) < minVisibility)) return fail('body');
  // 2) 가장자리에 걸리지 않았는가
  if (raw.some((lm) => lm.x < EDGE || lm.x > 1 - EDGE || lm.y < EDGE || lm.y > 1 - EDGE)) return fail('edge');
  // 3) 너무 멀지 않은가 (가로·세로 중 더 긴 쪽 기준)
  const xs = raw.map((lm) => lm.x), ys = raw.map((lm) => lm.y);
  const span = Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  if (span < MIN_SPAN) return fail('far');

  // 4) 옆모습인가: 옆에서 보면 양쪽 어깨(골반)가 겹쳐 보여서 폭이 상체 길이보다 훨씬 짧다
  const pt = (i) => ({ x: landmarks[i].x * aspect, y: landmarks[i].y });
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
  const ls = pt(LEFT.shoulder), rs = pt(RIGHT.shoulder), lh = pt(LEFT.hip), rh = pt(RIGHT.hip);
  const torso = dist(mid(ls, rs), mid(lh, rh));
  if (torso < 1e-6 || Math.max(dist(ls, rs), dist(lh, rh)) / torso > MAX_SIDE_RATIO) return fail('front');

  // 5) 시작 자세인가 (푸시업류: 팔 펴고 엎드림, 스쿼트: 선 자세, 브릿지·레그 레이즈: 누운 쉬는 자세)
  const p = {};
  for (const key of rule.keys) p[key] = pt(side[key]);
  const [a, b, c] = rule.joint.map((k) => p[k]);
  const jointAngle = angle(a, b, c);
  const lean = torsoLean(p.shoulder, p.hip); // 수직에서 기운 각도
  const resting = rule.invert ? jointAngle < rule.up : jointAngle >= rule.up;
  const posture = { plank: lean >= 50, stand: lean <= 30, lying: lean >= 60 }[rule.setup];
  if (!resting || !posture) return fail(rule.startHint);
  return { ok: true, code: null, hint: null };
}

const round2 = (v) => Math.round(v * 100) / 100;

/**
 * 템포: 연속한 두 반복 사이 간격(초)의 평균과 표준편차.
 * 첫 반복은 언제 시작했는지 알 수 없어서 간격은 2회째부터 잰다. 간격이 없으면 null.
 * @param {number[]} times 1회로 센 시각(ms), 오름차순
 */
export function tempo(times) {
  const gaps = times.slice(1).map((t, i) => (t - times[i]) / 1000);
  if (gaps.length === 0) return { avgRepSec: null, tempoSd: null };
  const avg = gaps.reduce((a, b) => a + b, 0) / gaps.length;
  const sd = Math.sqrt(gaps.reduce((a, g) => a + (g - avg) ** 2, 0) / gaps.length);
  return { avgRepSec: round2(avg), tempoSd: gaps.length >= 2 ? round2(sd) : null };
}

/** 지수이동평균: 이전 값이 없으면 새 값을 그대로 쓴다. */
function ema(prev, value, alpha) {
  return prev === null ? value : alpha * value + (1 - alpha) * prev;
}

/**
 * 횟수 카운터를 만든다.
 * @param {'pushup'|'knee_pushup'|'squat'|'bridge'|'leg_raise'} exercise
 * @param {object} opts
 *   - minRepMs: 직전 1회 이후 이 시간(ms) 안에 끝난 반복은 무시 (기본: 운동별 RULES.minRepMs)
 *   - alpha: EMA 계수 (기본 0.5)
 *   - minVisibility: 관절 가시성 기준 (기본 0.5)
 *   - aspect: 영상 가로/세로 비율. 정규화 좌표의 x를 보정해서 각도가 찌그러지지 않게 한다 (기본 1)
 */
export function createCounter(exercise, opts = {}) {
  const rule = RULES[exercise];
  if (!rule) throw new Error(`알 수 없는 운동: ${exercise}`);
  const minRepMs = opts.minRepMs ?? rule.minRepMs;
  // 각도를 '깊이'로 바꿔서 같은 규칙으로 센다: 깊이가 작을수록 많이 움직인 것.
  // 보통은 깊이 = 각도, invert(브릿지)면 깊이 = -각도라서 '각도가 커질수록 많이 움직임'이 된다.
  const sign = rule.invert ? -1 : 1;
  const T = { up: sign * rule.up, down: sign * rule.down, partial: sign * rule.partial };
  const alpha = opts.alpha ?? 0.5;
  const minVisibility = opts.minVisibility ?? 0.5;
  const aspect = opts.aspect ?? 1;

  // 누적 결과
  let reps = 0, goodReps = 0, partialReps = 0;
  const issues = {};
  let lastRepT = -Infinity;
  const repTimes = []; // 1회로 센 시각(ms) → 템포 계산

  // 현재 상태
  let phase = 'unknown';
  let visible = false;
  let feedback = null;
  let smoothAngle = null; // 부드럽게 만든 관절 각도
  let smoothForm = null; // 부드럽게 만든 자세 값 (푸시업류: 몸 일직선 각도, 스쿼트: 상체 기울기, 브릿지·레그 레이즈: 무릎 각)
  let rep = null; // 지금 진행 중인 한 번의 반복 기록

  function addIssue(code) {
    issues[code] = (issues[code] || 0) + 1;
  }

  /** 더 잘 보이는 쪽 관절 좌표를 고른다. 안 보이면 null. */
  function pickSide(landmarks) {
    if (!Array.isArray(landmarks) || landmarks.length < 33) return null;
    const avg = (side) => {
      const ids = Object.values(side);
      return ids.reduce((sum, i) => sum + (landmarks[i]?.visibility ?? 0), 0) / ids.length;
    };
    const side = avg(LEFT) >= avg(RIGHT) ? LEFT : RIGHT;
    const pts = {};
    for (const key of rule.keys) {
      const lm = landmarks[side[key]];
      if (!lm || (lm.visibility ?? 0) < minVisibility) return null;
      pts[key] = { x: lm.x * aspect, y: lm.y };
    }
    return pts;
  }

  function state() {
    return {
      reps, goodReps, partialReps, phase, visible, feedback,
      angle: smoothAngle === null ? null : Math.round(smoothAngle * 10) / 10,
    };
  }

  /** 반복 하나가 끝났을 때(다시 up으로 올라왔을 때) 판정 */
  function finishRep(tMs) {
    if (phase === 'down') {
      // 너무 빨리 끝난 반복은 잡음/편법으로 보고 무시
      if (tMs - lastRepT < minRepMs) return;
      reps += 1;
      lastRepT = tMs;
      repTimes.push(tMs);
      const problems = formProblems(rep);
      if (problems.length === 0) {
        goodReps += 1;
        feedback = null;
      } else {
        problems.forEach(addIssue);
        feedback = FEEDBACK[problems[0]];
      }
    } else if (rep.startPhase === 'up' && rep.minAngle < T.partial) {
      // 내려가다 말고 올라옴 → 세지 않고 덜 내려간 반복으로 기록
      partialReps += 1;
      addIssue(rule.shallowIssue);
      feedback = FEEDBACK[rule.shallowIssue];
    }
  }

  function update(landmarks, tMs) {
    const p = pickSide(landmarks);

    // 1) 관절이 잘 안 보이면 계산하지 않고 촬영 안내만 한다
    if (!p) {
      // 안 보이게 된 '순간'에만 framing 이유를 1번 센다 (프레임마다 세지 않음)
      if (feedback !== FEEDBACK.framing) addIssue('framing');
      visible = false;
      feedback = FEEDBACK.framing;
      smoothAngle = null; // 다시 보일 때 옛 값과 섞이지 않게 초기화
      smoothForm = null;
      return state();
    }
    if (!visible) {
      visible = true;
      if (feedback === FEEDBACK.framing) feedback = null;
    }

    // 2) 관절 각도와 자세 값을 부드럽게 갱신
    const [a, b, c] = rule.joint.map((k) => p[k]);
    smoothAngle = ema(smoothAngle, angle(a, b, c), alpha);
    const formRaw = rule.form === 'line' ? angle(p.shoulder, p.hip, p[rule.lineEnd])
      : rule.form === 'lean' ? torsoLean(p.shoulder, p.hip)
        : angle(p.hip, p.knee, p.ankle);
    smoothForm = ema(smoothForm, formRaw, alpha);
    const depth = sign * smoothAngle;

    // 3) 쉬는 자세를 벗어나면 반복 진행 중 → 가장 깊은 지점과 자세 기록
    if (depth < T.up) {
      if (!rep) {
        rep = { startPhase: phase, minAngle: Infinity, worstBody: Infinity, worstBodySag: false, formAtPeak: 0 };
      }
      if (depth < rep.minAngle) {
        rep.minAngle = depth;
        rep.formAtPeak = smoothForm; // 가장 깊은 순간의 자세 값 (스쿼트 상체 기울기, 브릿지·레그 레이즈 무릎 각)
      }
      if (rule.form === 'line' && smoothForm < rep.worstBody) {
        rep.worstBody = smoothForm;
        rep.worstBodySag = hipBelowLine(p.shoulder, p.hip, p[rule.lineEnd]);
      }
    }

    // 4) 단계 전환
    if (depth < T.down) {
      phase = 'down';
    } else if (depth > T.up) {
      if (rep) finishRep(tMs);
      rep = null;
      phase = 'up';
    }
    return state();
  }

  /** 한 번의 반복이 정자세인지: 문제 코드 목록(없으면 정자세) */
  function formProblems(r) {
    if (rule.form === 'line') return r.worstBody < MIN_BODY_LINE ? [r.worstBodySag ? 'sag' : 'pike'] : [];
    if (exercise === 'squat') return r.formAtPeak > SQUAT_MAX_LEAN ? ['lean'] : [];
    if (exercise === 'bridge') {
      if (r.formAtPeak > BRIDGE_KNEE[1]) return ['feetFar'];
      if (r.formAtPeak < BRIDGE_KNEE[0]) return ['feetNear'];
      return [];
    }
    if (exercise === 'leg_raise') return r.formAtPeak < LEG_RAISE_MIN_KNEE ? ['bentLegs'] : [];
    return [];
  }

  function summary() {
    return {
      reps,
      goodReps,
      partialReps,
      formScore: reps === 0 ? 0 : Math.round((100 * goodReps) / reps),
      issues: { ...issues },
      ...tempo(repTimes),
    };
  }

  return { update, summary };
}
