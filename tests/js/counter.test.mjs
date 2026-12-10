// counter.js 테스트: node --test tests/js
// 관절 각도를 정해 주면 실제 기하로 랜드마크를 배치하는 도우미로 가짜 영상 프레임을 만든다.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { angle, checkSetup, createCounter, EXERCISES, FEEDBACK, SETUP_HINT, tempo } from '../../static/js/pose/counter.js';

const LEFT = { shoulder: 11, elbow: 13, wrist: 15, hip: 23, knee: 25, ankle: 27 };
const RIGHT = { shoulder: 12, elbow: 14, wrist: 16, hip: 24, knee: 26, ankle: 28 };
const rad = (d) => (d * Math.PI) / 180;

// 벡터 v를 deg만큼 회전
function rot(v, deg) {
  const c = Math.cos(rad(deg)), s = Math.sin(rad(deg));
  return { x: v.x * c - v.y * s, y: v.x * s + v.y * c };
}
const add = (p, v, len) => ({ x: p.x + v.x * len, y: p.y + v.y * len });

// p에서 시작해 방향 u로 len만큼 간 점 b를 만들고, b에서 꺾인 각이 jointDeg가 되도록 다음 점을 만든다.
// (b→p 와 b→다음점 사이 각 = jointDeg)
function bend(b, u, jointDeg, len, sign = 1) {
  return add(b, rot(u, sign * (180 - jointDeg)), len);
}

// 33개 랜드마크를 만든다. side 쪽은 vis, 반대쪽은 vis*0.4 가시성.
function makeLandmarks(joints, { vis = 0.95, side = 'left' } = {}) {
  const lm = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, z: 0, visibility: vis * 0.4 }));
  const main = side === 'left' ? LEFT : RIGHT;
  const other = side === 'left' ? RIGHT : LEFT;
  for (const [key, p] of Object.entries(joints)) {
    lm[other[key]] = { x: p.x, y: p.y, z: 0, visibility: vis * 0.4 };
    lm[main[key]] = { x: p.x, y: p.y, z: 0, visibility: vis };
  }
  return lm;
}

/** 옆에서 본 푸시업 자세. elbow: 팔꿈치 각, body: 어깨-엉덩이-발목 각, bendDir: 'sag'|'pike' */
function pushupPose(elbow, { body = 180, bendDir = 'sag', ...rest } = {}) {
  const shoulder = { x: 0.3, y: 0.45 };
  const down = { x: 0, y: 1 };
  const elbowPt = add(shoulder, down, 0.15);
  const wrist = bend(elbowPt, down, elbow, 0.15);
  const right = { x: 1, y: 0 };
  const hip = add(shoulder, right, 0.25);
  // 화면 좌표(y 아래로 증가)에서 -회전이면 발목이 위로 → 엉덩이가 선보다 아래 = 처짐
  const legDir = rot(right, (bendDir === 'sag' ? -1 : 1) * (180 - body));
  const knee = add(hip, legDir, 0.13);
  const ankle = add(hip, legDir, 0.26);
  return makeLandmarks({ shoulder, elbow: elbowPt, wrist, hip, knee, ankle }, rest);
}

/** 옆에서 본 스쿼트 자세. knee: 무릎 각, lean: 상체가 수직에서 기운 각 */
function squatPose(knee, { lean = 20, ...rest } = {}) {
  const ankle = { x: 0.5, y: 0.9 };
  const shinDir = rot({ x: 0, y: -1 }, 15); // 정강이: 발목에서 위쪽, 약간 앞으로
  const kneePt = add(ankle, shinDir, 0.22);
  const hip = bend(kneePt, shinDir, knee, 0.22, -1);
  const shoulder = add(hip, { x: Math.sin(rad(lean)), y: -Math.cos(rad(lean)) }, 0.3);
  const elbow = add(shoulder, { x: 0.3, y: 0.95 }, 0.12);
  const wrist = add(elbow, { x: 0.3, y: 0.95 }, 0.12);
  return makeLandmarks({ shoulder, elbow, wrist, hip, knee: kneePt, ankle }, rest);
}

/** 프레임을 차례로 넣어 주는 간단한 시뮬레이터 */
function simulate(counter, dt = 33) {
  let t = 0, last = null;
  const feed = (lm) => { t += dt; last = counter.update(lm, t); return last; };
  return {
    // from → to 로 n프레임에 걸쳐 각도를 바꾸며 pose(각도, 진행률)를 넣는다
    move(from, to, n, pose) {
      for (let i = 1; i <= n; i++) {
        const k = i / n;
        feed(pose(from + (to - from) * k, k));
      }
      return last;
    },
    hold(value, n, pose) { return this.move(value, value, n, pose); },
    // 한 번 내려갔다 올라오기 (top → bottom → top)
    rep(top, bottom, pose, { frames = 10, holdFrames = 4 } = {}) {
      this.move(top, bottom, frames, (a, k) => pose(a, k));
      this.hold(bottom, holdFrames, (a) => pose(a, 1));
      this.move(bottom, top, frames, (a, k) => pose(a, 1 - k));
      return this.hold(top, holdFrames, (a) => pose(a, 0));
    },
    get last() { return last; },
  };
}

// ---------- angle ----------

test('angle(): 직각, 일직선, 같은 방향, 45도', () => {
  const b = { x: 0, y: 0 };
  assert.equal(Math.round(angle({ x: 1, y: 0 }, b, { x: 0, y: 1 })), 90);
  assert.equal(Math.round(angle({ x: -1, y: 0 }, b, { x: 1, y: 0 })), 180);
  assert.equal(Math.round(angle({ x: 1, y: 0 }, b, { x: 2, y: 0 })), 0);
  assert.equal(Math.round(angle({ x: 1, y: 0 }, b, { x: 1, y: -1 })), 45);
  // 순서를 바꿔도 같은 값, 항상 0..180
  assert.equal(Math.round(angle({ x: 1, y: -1 }, b, { x: 1, y: 0 })), 45);
});

test('도우미가 만든 랜드마크의 각도가 실제로 맞다', () => {
  const lm = pushupPose(80, { body: 140 });
  const P = (i) => lm[i];
  assert.equal(Math.round(angle(P(11), P(13), P(15))), 80);
  assert.equal(Math.round(angle(P(11), P(23), P(27))), 140);
  const sq = squatPose(90, { lean: 30 });
  assert.equal(Math.round(angle(sq[23], sq[25], sq[27])), 90);
});

// ---------- 푸시업 ----------

test('푸시업: 깨끗한 3회 → reps 3, goodReps 3, formScore 100', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  const pose = (a) => pushupPose(a);
  sim.hold(170, 5, pose);
  assert.equal(sim.last.phase, 'up');
  for (let i = 0; i < 3; i++) sim.rep(170, 75, pose);
  const s = c.summary();
  assert.equal(s.reps, 3);
  assert.equal(s.goodReps, 3);
  assert.equal(s.partialReps, 0);
  assert.equal(s.formScore, 100);
  assert.deepEqual(s.issues, {});
  assert.equal(sim.last.feedback, null);
  assert.equal(sim.last.visible, true);
});

test('푸시업: 내려가는 중 down 단계가 된다', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  sim.hold(170, 5, (a) => pushupPose(a));
  const st = sim.move(170, 75, 10, (a) => pushupPose(a));
  assert.equal(st.phase, 'down');
  assert.ok(st.angle < 95);
});

test('푸시업: 허리가 처지면 횟수는 세지만 좋은 자세가 아니다', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  sim.hold(170, 5, (a) => pushupPose(a));
  // 내려갈수록 허리가 처짐 (180 → 135도)
  const st = sim.rep(170, 75, (a, k) => pushupPose(a, { body: 180 - 45 * k, bendDir: 'sag' }));
  const s = c.summary();
  assert.equal(s.reps, 1);
  assert.equal(s.goodReps, 0);
  assert.equal(s.formScore, 0);
  assert.equal(s.issues.sag, 1);
  assert.equal(st.feedback, FEEDBACK.sag);
  assert.equal(st.feedback, '허리가 처졌어요');
});

test('푸시업: 엉덩이가 들리면 pike 피드백', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  sim.hold(170, 5, (a) => pushupPose(a));
  const st = sim.rep(170, 75, (a, k) => pushupPose(a, { body: 180 - 45 * k, bendDir: 'pike' }));
  assert.equal(c.summary().reps, 1);
  assert.equal(c.summary().goodReps, 0);
  assert.equal(c.summary().issues.pike, 1);
  assert.equal(st.feedback, '엉덩이가 너무 높아요');
});

test('푸시업: 좋은 2회 + 처진 1회 → formScore 67', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  sim.hold(170, 5, (a) => pushupPose(a));
  sim.rep(170, 75, (a) => pushupPose(a));
  sim.rep(170, 75, (a) => pushupPose(a));
  sim.rep(170, 75, (a, k) => pushupPose(a, { body: 180 - 45 * k }));
  assert.equal(c.summary().formScore, 67);
});

test('푸시업: 덜 내려간 반복은 세지 않고 partialReps로 기록', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  sim.hold(170, 5, (a) => pushupPose(a));
  const st = sim.rep(170, 115, (a) => pushupPose(a));
  const s = c.summary();
  assert.equal(s.reps, 0);
  assert.equal(s.partialReps, 1);
  assert.equal(s.issues.shallowPushup, 1);
  assert.equal(st.feedback, '팔을 더 굽혀 내려가세요');
  // 살짝(130도 위까지만) 굽혔다 펴는 건 partial도 아님
  sim.rep(170, 140, (a) => pushupPose(a));
  assert.equal(c.summary().partialReps, 1);
});

test('오른쪽이 더 잘 보이면 오른쪽 관절로 센다', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  const pose = (a) => pushupPose(a, { side: 'right' });
  sim.hold(170, 5, pose);
  sim.rep(170, 75, pose);
  sim.rep(170, 75, pose);
  assert.equal(c.summary().reps, 2);
});

// ---------- 가시성 ----------

test('관절이 잘 안 보이면 visible=false, 촬영 안내, 횟수 없음', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  const pose = (a) => pushupPose(a, { vis: 0.3 });
  sim.hold(170, 5, pose);
  const st = sim.rep(170, 75, pose);
  assert.equal(st.visible, false);
  assert.equal(st.angle, null);
  assert.equal(st.feedback, '몸 전체가 화면에 보이게 옆에서 찍어 주세요');
  assert.equal(c.summary().reps, 0);
  assert.equal(c.summary().issues.framing, 1); // 프레임마다가 아니라 한 번만
});

test('사람이 없으면(빈 배열/undefined) 안 보임 처리, 다시 보이면 정상 카운트', () => {
  const c = createCounter('squat');
  assert.equal(c.update([], 0).visible, false);
  assert.equal(c.update(undefined, 33).feedback, FEEDBACK.framing);
  const sim = simulate(c);
  sim.hold(175, 5, (a) => squatPose(a));
  assert.equal(sim.last.visible, true);
  assert.equal(sim.last.feedback, null);
  sim.rep(175, 80, (a) => squatPose(a));
  assert.equal(c.summary().reps, 1);
});

// ---------- 스쿼트 ----------

test('스쿼트: 2회 + 덜 앉은 1회', () => {
  const c = createCounter('squat');
  const sim = simulate(c);
  const pose = (a) => squatPose(a, { lean: 25 });
  sim.hold(175, 5, pose);
  sim.rep(175, 80, pose);
  sim.rep(175, 80, pose);
  const st = sim.rep(175, 115, pose);
  const s = c.summary();
  assert.equal(s.reps, 2);
  assert.equal(s.goodReps, 2);
  assert.equal(s.partialReps, 1);
  assert.equal(s.issues.shallowSquat, 1);
  assert.equal(st.feedback, '더 깊이 앉으세요');
  assert.equal(s.formScore, 100);
});

test('스쿼트: 상체가 너무 숙여지면 세지만 좋은 자세가 아니다', () => {
  const c = createCounter('squat');
  const sim = simulate(c);
  sim.hold(175, 5, (a) => squatPose(a, { lean: 10 }));
  // 앉을수록 상체가 60도까지 숙여짐
  const st = sim.rep(175, 80, (a, k) => squatPose(a, { lean: 10 + 50 * k }));
  assert.equal(c.summary().reps, 1);
  assert.equal(c.summary().goodReps, 0);
  assert.equal(c.summary().issues.lean, 1);
  assert.equal(st.feedback, '상체를 조금 더 세우세요');
});

// ---------- 최소 간격 ----------

test('직전 반복 후 500ms 안에 끝난 반복은 무시 (minRepMs로 조절 가능)', () => {
  const fast = (counter) => {
    const sim = simulate(counter, 10); // 10ms 간격 프레임 → 1회에 약 200ms
    const pose = (a) => pushupPose(a);
    sim.hold(170, 3, pose);
    sim.rep(170, 70, pose, { frames: 8, holdFrames: 2 });
    sim.rep(170, 70, pose, { frames: 8, holdFrames: 2 });
    return counter.summary().reps;
  };
  assert.equal(fast(createCounter('pushup')), 1);
  assert.equal(fast(createCounter('pushup', { minRepMs: 0 })), 2);
  assert.equal(fast(createCounter('pushup', { minRepMs: 150 })), 2);
});

// ---------- 기타 ----------

test('EMA 덕분에 한 프레임 튀는 값으로는 두 번 세지 않는다', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  const pose = (a) => pushupPose(a);
  sim.hold(170, 5, pose);
  sim.move(170, 75, 10, pose);
  sim.hold(75, 3, pose);
  // 바닥에서 한 프레임만 170도로 튐 → EMA로 약 122도라 up(155) 못 넘음
  sim.hold(170, 1, pose);
  sim.hold(75, 4, pose);
  sim.move(75, 170, 10, pose);
  sim.hold(170, 4, pose);
  assert.equal(c.summary().reps, 1);
});

test('summary(): 0회일 때 formScore 0, issues는 복사본', () => {
  const c = createCounter('squat');
  const s = c.summary();
  assert.deepEqual(s, { reps: 0, goodReps: 0, partialReps: 0, formScore: 0, issues: {}, avgRepSec: null, tempoSd: null });
  s.issues.x = 1;
  assert.deepEqual(c.summary().issues, {});
});

test('알 수 없는 운동이면 에러', () => {
  assert.throws(() => createCounter('plank'));
});

// ---------- 촬영 위치 확인 ----------
const transform = (lm, f) => lm.map((p) => ({ ...p, ...f(p) }));

test('촬영 위치: 옆모습 + 시작 자세면 통과', () => {
  assert.equal(checkSetup(pushupPose(175), 'pushup').ok, true);
  assert.equal(checkSetup(squatPose(175, { lean: 10 }), 'squat').ok, true);
});

test('촬영 위치: 사람 없음 / 관절 안 보임 / 가장자리 / 너무 멂', () => {
  assert.equal(checkSetup(null, 'pushup').code, 'noPerson');
  assert.equal(checkSetup(pushupPose(175, { vis: 0.3 }), 'pushup').code, 'body');
  const shifted = transform(pushupPose(175), (p) => ({ x: p.x - 0.29 }));
  assert.equal(checkSetup(shifted, 'pushup').code, 'edge');
  const tiny = transform(pushupPose(175), (p) => ({ x: 0.5 + (p.x - 0.5) * 0.3, y: 0.5 + (p.y - 0.5) * 0.3 }));
  assert.equal(checkSetup(tiny, 'pushup').code, 'far');
});

test('촬영 위치: 정면이면 옆으로 돌라고 안내', () => {
  const front = squatPose(175, { lean: 10 });
  front[12] = { ...front[12], x: front[11].x + 0.2 }; // 오른쪽 어깨가 멀리 떨어져 보임 = 정면
  front[24] = { ...front[24], x: front[23].x + 0.15 };
  const r = checkSetup(front, 'squat');
  assert.equal(r.code, 'front');
  assert.equal(r.hint, SETUP_HINT.front);
});

test('촬영 위치: 시작 자세가 아니면 준비 안내', () => {
  assert.equal(checkSetup(pushupPose(90), 'pushup').code, 'startPushup');
  assert.equal(checkSetup(squatPose(90), 'squat').code, 'startSquat');
  assert.equal(checkSetup(squatPose(175, { lean: 10 }), 'pushup').code, 'startPushup'); // 서 있으면 푸시업 준비 아님
});

// ---------- 템포 ----------

test('tempo(): 간격 평균과 표준편차, 2회 미만이면 null', () => {
  assert.deepEqual(tempo([]), { avgRepSec: null, tempoSd: null });
  assert.deepEqual(tempo([1000]), { avgRepSec: null, tempoSd: null });
  assert.deepEqual(tempo([1000, 3000]), { avgRepSec: 2, tempoSd: null });
  assert.deepEqual(tempo([0, 2000, 4000, 6000]), { avgRepSec: 2, tempoSd: 0 });
  assert.deepEqual(tempo([0, 1000, 4000]), { avgRepSec: 2, tempoSd: 1 });
});

test('푸시업 3회: summary에 평균 템포가 들어간다 (프레임 간격 33ms × 28프레임)', () => {
  const c = createCounter('pushup');
  const sim = simulate(c);
  const pose = (a) => pushupPose(a);
  sim.hold(170, 5, pose);
  for (let i = 0; i < 3; i++) sim.rep(170, 75, pose);
  const s = c.summary();
  assert.equal(s.reps, 3);
  assert.equal(s.avgRepSec, 0.92); // 한 번에 10+4+10+4 = 28프레임 × 33ms
  assert.equal(s.tempoSd, 0);
});

// ---------- 무릎 푸시업 · 글루트 브릿지 · 레그 레이즈 ----------

const unit = (p, q) => { const d = Math.hypot(q.x - p.x, q.y - p.y); return { x: (q.x - p.x) / d, y: (q.y - p.y) / d }; };

/** 옆에서 본 무릎 푸시업: 푸시업과 같고 몸 일직선 끝이 무릎 */
function kneePushupPose(elbow, { body = 180, bendDir = 'sag', ...rest } = {}) {
  const shoulder = { x: 0.3, y: 0.45 };
  const down = { x: 0, y: 1 };
  const elbowPt = add(shoulder, down, 0.15);
  const wrist = bend(elbowPt, down, elbow, 0.15);
  const right = { x: 1, y: 0 };
  const hip = add(shoulder, right, 0.25);
  const legDir = rot(right, (bendDir === 'sag' ? -1 : 1) * (180 - body));
  const knee = add(hip, legDir, 0.2);
  const ankle = add(knee, { x: 0.6, y: -0.8 }, 0.15); // 정강이는 들어 올림
  return makeLandmarks({ shoulder, elbow: elbowPt, wrist, hip, knee, ankle }, rest);
}

/** 옆에서 본 글루트 브릿지: hipDeg = 어깨-엉덩이-무릎 각, kneeDeg = 엉덩이-무릎-발목 각 */
function bridgePose(hipDeg, { knee = 90, ...rest } = {}) {
  const shoulder = { x: 0.2, y: 0.8 }, hip = { x: 0.45, y: 0.8 };
  const kneePt = bend(hip, unit(shoulder, hip), hipDeg, 0.2, -1);
  const ankle = bend(kneePt, unit(hip, kneePt), knee, 0.2, 1);
  const elbow = add(shoulder, { x: 1, y: 0 }, 0.12), wrist = add(elbow, { x: 1, y: 0 }, 0.1);
  return makeLandmarks({ shoulder, elbow, wrist, hip, knee: kneePt, ankle }, rest);
}

/** 옆에서 본 레그 레이즈: hipDeg = 어깨-엉덩이-발목 각, kneeDeg = 무릎 각(180이면 다리를 쭉 폄) */
function legRaisePose(hipDeg, { knee = 180, ...rest } = {}) {
  const shoulder = { x: 0.15, y: 0.8 }, hip = { x: 0.45, y: 0.8 };
  const L = 0.2;
  const dir = rot({ x: 1, y: 0 }, -(180 - hipDeg)); // 엉덩이에서 발목 쪽(위로 들림)
  const reach = 2 * L * Math.sin(rad(knee / 2)); // 무릎이 굽으면 엉덩이-발목 거리가 짧아진다
  const ankle = add(hip, dir, reach);
  const mid = add(hip, dir, reach / 2);
  const kneePt = add(mid, rot(dir, -90), L * Math.cos(rad(knee / 2)));
  const elbow = add(shoulder, { x: 1, y: 0 }, 0.12), wrist = add(elbow, { x: 1, y: 0 }, 0.1);
  return makeLandmarks({ shoulder, elbow, wrist, hip, knee: kneePt, ankle }, rest);
}

test('새 종목 도우미의 각도가 실제로 맞다', () => {
  const b = bridgePose(130, { knee: 95 });
  assert.equal(Math.round(angle(b[11], b[23], b[25])), 130);
  assert.equal(Math.round(angle(b[23], b[25], b[27])), 95);
  const l = legRaisePose(85, { knee: 120 });
  assert.equal(Math.round(angle(l[11], l[23], l[27])), 85);
  assert.equal(Math.round(angle(l[23], l[25], l[27])), 120);
  const k = kneePushupPose(80, { body: 140 });
  assert.equal(Math.round(angle(k[11], k[23], k[25])), 140);
});

test('EXERCISES: 다섯 종목', () => {
  assert.deepEqual(EXERCISES, ['pushup', 'knee_pushup', 'squat', 'bridge', 'leg_raise']);
});

test('무릎 푸시업: 깨끗한 3회, 허리가 처지면 세지만 정자세 아님', () => {
  const c = createCounter('knee_pushup');
  const sim = simulate(c);
  sim.hold(170, 5, (a) => kneePushupPose(a));
  for (let i = 0; i < 3; i++) sim.rep(170, 75, (a) => kneePushupPose(a));
  assert.equal(c.summary().reps, 3);
  assert.equal(c.summary().goodReps, 3);
  sim.rep(170, 75, (a, k) => kneePushupPose(a, { body: 180 - 40 * k }));
  assert.equal(c.summary().reps, 4);
  assert.equal(c.summary().goodReps, 3);
  assert.equal(c.summary().issues.sag, 1);
});

test('글루트 브릿지: 엉덩이를 올렸다 내리면 1회 (각도가 커지는 방향)', () => {
  const c = createCounter('bridge');
  const sim = simulate(c);
  const pose = (a) => bridgePose(a);
  sim.hold(130, 5, pose);
  assert.equal(sim.last.phase, 'up');
  const top = sim.move(130, 175, 10, pose);
  assert.equal(top.phase, 'down'); // '끝까지 움직인' 단계
  sim.move(175, 130, 10, pose); // 내려오면 1회
  sim.hold(130, 4, pose);
  assert.equal(c.summary().reps, 1);
  for (let i = 0; i < 2; i++) sim.rep(130, 175, pose);
  const s = c.summary();
  assert.equal(s.reps, 3);
  assert.equal(s.goodReps, 3);
  assert.deepEqual(s.issues, {});
});

test('글루트 브릿지: 덜 올리면 세지 않고, 발 위치가 나쁘면 정자세 아님', () => {
  const c = createCounter('bridge');
  const sim = simulate(c);
  sim.hold(130, 5, (a) => bridgePose(a));
  sim.rep(130, 160, (a) => bridgePose(a)); // 160도까지만: 155~165 사이 → 덜 올림
  assert.equal(c.summary().reps, 0);
  assert.equal(c.summary().partialReps, 1);
  assert.equal(sim.last.feedback, FEEDBACK.shallowBridge);
  sim.rep(130, 175, (a) => bridgePose(a, { knee: 135 })); // 발이 너무 멀다
  sim.rep(130, 175, (a) => bridgePose(a, { knee: 55 })); // 발이 너무 가깝다
  const s = c.summary();
  assert.equal(s.reps, 2);
  assert.equal(s.goodReps, 0);
  assert.equal(s.issues.feetFar, 1);
  assert.equal(s.issues.feetNear, 1);
});

test('레그 레이즈: 다리를 올렸다 내리면 1회, 1초보다 빠른 반복은 무시', () => {
  const c = createCounter('leg_raise');
  const sim = simulate(c);
  const pose = (a) => legRaisePose(a);
  sim.hold(178, 5, pose);
  for (let i = 0; i < 3; i++) sim.rep(178, 80, pose, { frames: 14 }); // 1회 36프레임 ≈ 1.2초
  assert.equal(c.summary().reps, 3);
  assert.equal(c.summary().goodReps, 3);
  sim.rep(178, 80, pose, { frames: 4, holdFrames: 2 }); // 12프레임 ≈ 0.4초: 사람이 정자세로 못 하는 속도
  assert.equal(c.summary().reps, 3);
});

test('레그 레이즈: 무릎을 굽혀 올리면 정자세 아님, 덜 올리면 partial', () => {
  const c = createCounter('leg_raise');
  const sim = simulate(c);
  sim.hold(178, 5, (a) => legRaisePose(a));
  sim.rep(178, 80, (a, k) => legRaisePose(a, { knee: 180 - 60 * k }), { frames: 14 });
  assert.equal(c.summary().reps, 1);
  assert.equal(c.summary().goodReps, 0);
  assert.equal(c.summary().issues.bentLegs, 1);
  sim.rep(178, 115, (a) => legRaisePose(a), { frames: 14 });
  assert.equal(c.summary().partialReps, 1);
  assert.equal(sim.last.feedback, FEEDBACK.shallowLegRaise);
});

test('checkSetup: 새 종목의 시작 자세', () => {
  assert.equal(checkSetup(kneePushupPose(170), 'knee_pushup').ok, true);
  assert.equal(checkSetup(kneePushupPose(90), 'knee_pushup').code, 'startKneePushup');
  assert.equal(checkSetup(bridgePose(130), 'bridge').ok, true);
  assert.equal(checkSetup(bridgePose(172), 'bridge').code, 'startBridge'); // 이미 올린 자세로 시작하지 않는다
  assert.equal(checkSetup(legRaisePose(178), 'leg_raise').ok, true);
  assert.equal(checkSetup(legRaisePose(100), 'leg_raise').code, 'startLegRaise');
  assert.equal(checkSetup(squatPose(170, { lean: 5 }), 'bridge').code, 'startBridge'); // 서 있으면 누우라고 안내
  for (const code of ['startKneePushup', 'startBridge', 'startLegRaise']) assert.ok(SETUP_HINT[code]);
});
