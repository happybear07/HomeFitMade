// 3D 동작 그림의 뼈대 계산. three.js 없이 숫자만 다루므로 node 테스트로 검사할 수 있다.
//
// 좌표: x = 사람이 바라보는 앞쪽, y = 위, z = 사람의 오른쪽(카메라 쪽). 단위는 m.
// 각도: 옆에서 본 평면(x-y)에서 +x 방향이 0도, 위(+y)가 90도, 아래가 -90도.
//
// 자세(pose) 하나는 이렇게 적는다.
//   pelvis: [x, y]        골반 중심 위치
//   torso:  각도          골반→목 방향 (똑바로 서면 90, 엎드려 수평이면 0 근처)
//   neck:   각도(선택)    목→머리 방향, 없으면 torso와 같다
//   roll:   각도(선택)    몸 전체를 몸통 방향을 축으로 굴린다(옆으로 눕는 사이드 플랭크용).
//                         -90이면 오른쪽이 위, 가슴이 카메라 쪽을 본다.
//   armR/armL/legR/legL (또는 양쪽 같으면 arms/legs):
//     { ik: [x, y, z], pole: [x, y, z] }  손·발목을 이 위치에 고정(바닥 짚기). pole은 팔꿈치·무릎이 굽는 쪽.
//     { fk: [위팔 각도,아래팔 각도], out: 각도 또는 [위, 아래] }  각도로 직접. out은 몸 바깥쪽으로 벌린 정도(90이면 옆으로 똑바로).
//     foot: 각도(다리만, 선택)  발이 향하는 방향. 없으면 정강이에 직각(발끝 세우기).
// ik와 pole의 z는 몸 바깥쪽이 +인 값이다(오른쪽·왼쪽에 똑같이 적으면 좌우 대칭).

export const L = {
  torso: 0.50, shoulderAlong: 0.46, hipBack: 0.02, shoulderHalf: 0.18, hipHalf: 0.095,
  neck: 0.10, head: 0.11, upperArm: 0.29, forearm: 0.26, thigh: 0.43, shin: 0.42,
  footLen: 0.15, footBack: 0.04, footDrop: 0.035,
};
/** 발목이 바닥 위 이 높이에 있으면 발바닥이 바닥에 닿는다(발이 수평일 때). */
export const ANKLE_H = L.footDrop * 2;

const rad = (d) => (d * Math.PI) / 180;
const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const len = (a) => Math.hypot(a[0], a[1], a[2]);
const unit = (a) => { const n = len(a) || 1; return mul(a, 1 / n); };
export const dist = (a, b) => len(sub(a, b));

/** 두 마디(위팔+아래팔, 허벅지+정강이)를 끝점이 target에 닿게 굽힌다. 길이는 늘 그대로다. */
function twoBone(root, target, a, b, pole) {
  const to = sub(target, root);
  const d = Math.min(Math.max(len(to), Math.abs(a - b) + 1e-4), a + b - 1e-4);
  const u = unit(to);
  let p = sub(pole, mul(u, dot(pole, u)));
  if (len(p) < 1e-6) p = Math.abs(u[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0];
  p = unit(sub(p, mul(u, dot(p, u))));
  const cos = (a * a + d * d - b * b) / (2 * a * d);
  const ang = Math.acos(Math.min(1, Math.max(-1, cos)));
  const mid = add(root, add(mul(u, a * Math.cos(ang)), mul(p, a * Math.sin(ang))));
  return [mid, add(root, mul(u, d))];
}

function limb(root, side, spec, a, b) {
  if (spec.ik) {
    const t = spec.ik, q = spec.pole || [0, 0, 0];
    return twoBone(root, [t[0], t[1], root[2] + side * (t[2] || 0)], a, b, [q[0], q[1], side * (q[2] || 0)]);
  }
  const out = Array.isArray(spec.out) ? spec.out : [spec.out || 0, spec.out || 0];
  const step = (from, deg, l, o) => [
    from[0] + l * Math.cos(rad(deg)) * Math.cos(rad(o)),
    from[1] + l * Math.sin(rad(deg)) * Math.cos(rad(o)),
    from[2] + side * l * Math.sin(rad(o)),
  ];
  const mid = step(root, spec.fk[0], a, out[0]);
  return [mid, step(mid, spec.fk[1], b, out[1])];
}

const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
/** 벡터 v를 단위 축 k 둘레로 deg만큼 돌린다(로드리게스 공식). */
function turn(v, k, deg) {
  const r = rad(deg), c = Math.cos(r), s = Math.sin(r);
  return add(add(mul(v, c), mul(cross(k, v), s)), mul(k, dot(k, v) * (1 - c)));
}

/** 자세 하나를 관절 위치로 바꾼다. 오른쪽(R)은 z+, 왼쪽(L)은 z-. */
export function solve(pose) {
  const P = [pose.pelvis[0], pose.pelvis[1], 0];
  const t = [Math.cos(rad(pose.torso)), Math.sin(rad(pose.torso)), 0];
  const front = [t[1], -t[0], 0];
  const lat = [0, 0, 1];
  const j = { pelvis: P };
  j.neckBase = add(P, mul(t, L.torso));
  const n = pose.neck ?? pose.torso;
  j.head = add(j.neckBase, mul([Math.cos(rad(n)), Math.sin(rad(n)), 0], L.neck + L.head * 0.9));
  const sBase = add(P, mul(t, L.shoulderAlong));
  const hBase = sub(P, mul(t, L.hipBack));
  for (const [s, side] of [['R', 1], ['L', -1]]) {
    const arm = pose['arm' + s] || pose.arms, leg = pose['leg' + s] || pose.legs;
    const sh = add(sBase, mul(lat, side * L.shoulderHalf));
    const hip = add(hBase, mul(lat, side * L.hipHalf));
    const [el, wr] = limb(sh, side, arm, L.upperArm, L.forearm);
    const [kn, an] = limb(hip, side, leg, L.thigh, L.shin);
    let u;
    if (leg.foot !== undefined) u = [Math.cos(rad(leg.foot)), Math.sin(rad(leg.foot)), 0];
    else { const sh2 = unit(sub(an, kn)); u = unit([-sh2[1], sh2[0], 0]); }
    const down = [u[1], -u[0], 0];
    Object.assign(j, {
      ['shoulder' + s]: sh, ['elbow' + s]: el, ['wrist' + s]: wr,
      ['hip' + s]: hip, ['knee' + s]: kn, ['ankle' + s]: an,
      ['heel' + s]: add(an, add(mul(u, -L.footBack), mul(down, L.footDrop))),
      ['toe' + s]: add(an, add(mul(u, L.footLen), mul(down, L.footDrop))),
    });
  }
  const roll = pose.roll || 0;
  if (!roll) return { joints: j, axis: t, front, lateral: lat };
  for (const k of Object.keys(j)) j[k] = add(P, turn(sub(j[k], P), t, roll));
  return { joints: j, axis: t, front: turn(front, t, roll), lateral: turn(lat, t, roll) };
}

/** 두 자세 사이 값을 섞는다(같은 모양의 숫자·배열·객체). */
export function lerpPose(a, b, k) {
  if (typeof a === 'number' && typeof b === 'number') return a + (b - a) * k;
  if (Array.isArray(a) && Array.isArray(b)) return a.map((v, i) => lerpPose(v, b[i] ?? v, k));
  if (a && b && typeof a === 'object') {
    const out = {};
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) {
      out[key] = key in a && key in b ? lerpPose(a[key], b[key], k) : (key in a ? a[key] : b[key]);
    }
    return out;
  }
  return k < 0.5 ? a : b;
}

const ease = (x) => 0.5 - 0.5 * Math.cos(Math.PI * x);

/** arms/legs(양쪽 같음)를 armR·armL·legR·legL로 풀어 쓴다. 섞기 전에 두 자세의 모양을 맞추려는 것. */
export function normalize(pose) {
  const out = { ...pose };
  for (const s of ['R', 'L']) {
    out['arm' + s] = pose['arm' + s] || pose.arms;
    out['leg' + s] = pose['leg' + s] || pose.legs;
  }
  delete out.arms; delete out.legs;
  return out;
}

/** 한 바퀴 길이(초). frames의 hold와 move를 모두 더한 값. */
export function cycleLength(demo) {
  return demo.frames.reduce((s, f) => s + (f.hold || 0) + (f.move ?? demo.move), 0);
}

/** 시간 t(초)의 자세. frames를 차례로 지나 처음으로 돌아온다. */
export function sample(demo, t) {
  const fr = demo.frames;
  let x = ((t % cycleLength(demo)) + cycleLength(demo)) % cycleLength(demo);
  for (let i = 0; i < fr.length; i++) {
    const hold = fr[i].hold || 0, move = fr[i].move ?? demo.move;
    if (x < hold) return fr[i].pose;
    x -= hold;
    if (x < move) return lerpPose(normalize(fr[i].pose), normalize(fr[(i + 1) % fr.length].pose), ease(x / move));
    x -= move;
  }
  return fr[0].pose;
}

/** 한 바퀴 동안 몸이 차지하는 범위(카메라 맞추기용). */
export function bounds(demo, steps = 24) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  const T = cycleLength(demo);
  for (let i = 0; i < steps; i++) {
    for (const p of Object.values(solve(sample(demo, (T * i) / steps)).joints)) {
      for (let k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], p[k]); hi[k] = Math.max(hi[k], p[k]); }
    }
  }
  return { lo, hi };
}
