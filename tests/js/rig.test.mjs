// 3D 동작 그림 뼈대 검사: 뼈 길이가 늘 같고, 바닥을 짚은 손·발이 미끄러지지 않고, 몸이 바닥을 뚫지 않는지.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { L, solve, sample, cycleLength, dist, normalize } from '../../static/js/demo/rig.js';
import { readFileSync } from 'node:fs';
import { DEMOS } from '../../static/js/demo/poses.js';

const BONES = [];
for (const s of ['R', 'L']) {
  BONES.push(['shoulder' + s, 'elbow' + s, L.upperArm], ['elbow' + s, 'wrist' + s, L.forearm],
    ['hip' + s, 'knee' + s, L.thigh], ['knee' + s, 'ankle' + s, L.shin]);
}
const times = (demo, n = 40) => Array.from({ length: n }, (_, i) => (cycleLength(demo) * i) / n);

for (const [id, demo] of Object.entries(DEMOS)) {
  test(`${id}: 뼈 길이가 움직이는 내내 같다`, () => {
    for (const t of times(demo)) {
      const J = solve(sample(demo, t)).joints;
      for (const [a, b, l] of BONES) assert.ok(Math.abs(dist(J[a], J[b]) - l) < 1e-6, `${a}-${b} at ${t}`);
    }
  });
  test(`${id}: 몸이 바닥 아래로 내려가지 않는다`, () => {
    for (const t of times(demo)) {
      for (const [k, p] of Object.entries(solve(sample(demo, t)).joints)) assert.ok(p[1] > -0.01, `${k} y=${p[1]} at ${t}`);
    }
  });
  test(`${id}: 정보가 다 있고, 팔다리마다 ik/fk 방식이 장면 내내 같다`, () => {
    assert.ok(demo.label && demo.target.length && demo.frames.length >= 2);
    for (const limb of ['armR', 'armL', 'legR', 'legL']) {
      const modes = new Set(demo.frames.map((f) => ('ik' in normalize(f.pose)[limb] ? 'ik' : 'fk')));
      assert.equal(modes.size, 1, `${limb}: ${[...modes]}`);
    }
  });
  test(`${id}: 장면 사이가 끊기지 않는다(관절이 한 번에 크게 튀지 않음)`, () => {
    const T = cycleLength(demo), n = 400;
    let prev = solve(sample(demo, 0)).joints;
    for (let i = 1; i <= n; i++) {
      const J = solve(sample(demo, (T * i) / n)).joints;
      for (const k of Object.keys(J)) assert.ok(dist(J[k], prev[k]) < 0.12, `${k} at ${((T * i) / n).toFixed(2)}s: ${dist(J[k], prev[k]).toFixed(3)}`);
      prev = J;
    }
  });
}

test('푸시업: 손과 발끝이 바닥에 붙은 채 미끄러지지 않는다', () => {
  const demo = DEMOS.push_up;
  const first = solve(sample(demo, 0)).joints;
  for (const t of times(demo)) {
    const J = solve(sample(demo, t)).joints;
    assert.ok(dist(J.wristR, first.wristR) < 0.01, `손 ${t}`);
    assert.ok(Math.abs(J.toeR[1] - L.footDrop) < 0.02, `발끝 높이 ${J.toeR[1]}`);
    assert.ok(Math.abs(J.toeR[0] - first.toeR[0]) < 0.02, `발끝 위치 ${t}`);
  }
});

test('푸시업: 내려가면 팔꿈치가 90도 안팎까지 굽고, 올라오면 거의 펴진다', () => {
  const elbow = (J) => {
    const a = J.shoulderR.map((v, i) => v - J.elbowR[i]), b = J.wristR.map((v, i) => v - J.elbowR[i]);
    const c = a.reduce((s, v, i) => s + v * b[i], 0) / (Math.hypot(...a) * Math.hypot(...b));
    return (Math.acos(c) * 180) / Math.PI;
  };
  const [up, down] = DEMOS.push_up.frames.map((f) => elbow(solve(f.pose).joints));
  assert.ok(up > 155, `위 ${up}`);
  assert.ok(down > 60 && down < 110, `아래 ${down}`);
});

test('스쿼트: 발은 바닥에 그대로, 앉으면 허벅지가 바닥과 거의 나란하다', () => {
  const demo = DEMOS.bodyweight_squat;
  const first = solve(sample(demo, 0)).joints;
  for (const t of times(demo)) assert.ok(dist(solve(sample(demo, t)).joints.ankleR, first.ankleR) < 0.01);
  const J = solve(demo.frames[1].pose).joints;
  const thigh = (Math.atan2(J.kneeR[1] - J.hipR[1], J.kneeR[0] - J.hipR[0]) * 180) / Math.PI;
  assert.ok(Math.abs(thigh) < 20, `허벅지 각도 ${thigh}`);
  assert.ok(J.kneeR[0] > J.hipR[0], '무릎이 앞쪽');
});

test('운동 26개 모두 3D 동작 그림이 있다', () => {
  const raw = JSON.parse(readFileSync(new URL('../../data/exercises.json', import.meta.url), 'utf8'));
  const ids = (raw.exercises || raw).map((e) => e.id);
  assert.equal(ids.length, 26);
  assert.deepEqual(ids.filter((id) => !DEMOS[id]), []);
});
