// 3D 동작 그림 그리기(three.js). 뼈대 위치는 rig.js가 계산하고, 여기서는 둥근 막대·공·타원으로 몸을 만든다.
// 근육을 자세히 그리지 않고, 빛과 그림자로 입체감만 준다. 주로 쓰는 부위는 초록색으로 칠한다.
import * as THREE from 'https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js';
import { L, solve, sample, bounds } from './rig.js';

const SKIN = 0xE7E2DD;
const TARGET = 0x32B291; // 팔레트 03 틸

// [이름, 시작 관절, 끝 관절, 굵기(반지름), 부위]
const SEGMENTS = [];
for (const s of ['R', 'L']) {
  SEGMENTS.push(
    ['upperArm' + s, 'shoulder' + s, 'elbow' + s, 0.048, 'upperArms'],
    ['forearm' + s, 'elbow' + s, 'wrist' + s, 0.04, 'forearms'],
    ['thigh' + s, 'hip' + s, 'knee' + s, 0.07, 'thighs'],
    ['shin' + s, 'knee' + s, 'ankle' + s, 0.05, 'shins'],
    ['foot' + s, 'heel' + s, 'toe' + s, 0.04, 'feet'],
  );
}
SEGMENTS.push(['neck', 'neckBase', 'head', 0.045, 'neck']);

// [이름, 관절, 반지름, 부위]
const BALLS = [['head', 'head', L.head, 'head']];
for (const s of ['R', 'L']) {
  BALLS.push(
    ['delt' + s, 'shoulder' + s, 0.064, 'shoulders'],
    ['elbowBall' + s, 'elbow' + s, 0.042, 'upperArms'],
    ['knee' + s, 'knee' + s, 0.056, 'thighs'],
    ['hand' + s, 'wrist' + s, 0.042, 'hands'],
  );
}

// 몸통 타원 [이름, 골반에서 몸통 방향으로 떨어진 거리, 앞뒤로 민 거리, 반지름(앞뒤, 위아래, 좌우), 부위]
const TORSO = [
  ['pelvisShape', 0.02, -0.005, [0.105, 0.13, 0.16], 'glutes'],
  ['waist', 0.2, 0.0, [0.097, 0.16, 0.138], 'abs'],
  ['chest', 0.36, 0.01, [0.118, 0.175, 0.175], 'chest'],
];
const ALIAS = { back: 'chest' }; // 등은 가슴 타원과 같은 덩어리

const UP = new THREE.Vector3(0, 1, 0);
const v3 = (p) => new THREE.Vector3(p[0], p[1], p[2]);

export function createFigure(host, demo, { label = '', still = false } = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const canvas = renderer.domElement;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', label);
  host.appendChild(canvas);

  const scene = new THREE.Scene();
  scene.add(new THREE.HemisphereLight(0xffffff, 0xcfc8c2, 1.5));
  const key = new THREE.DirectionalLight(0xffffff, 2.4);
  key.position.set(1.6, 4, 2.6);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  Object.assign(key.shadow.camera, { left: -2, right: 2, top: 2, bottom: -2, near: 0.5, far: 10 });
  key.shadow.radius = 4;
  scene.add(key);
  const rim = new THREE.DirectionalLight(0xffffff, 0.9);
  rim.position.set(-2.5, 1.5, -2);
  scene.add(rim);

  const floor = new THREE.Mesh(new THREE.PlaneGeometry(10, 10), new THREE.ShadowMaterial({ opacity: 0.14 }));
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  // 소품(벽·의자): { min: [x, y, z], max: [x, y, z] } 상자
  const propMat = new THREE.MeshStandardMaterial({ color: 0xD8D1CB, roughness: 0.85, metalness: 0 });
  const propGeos = [];
  for (const pr of demo.props || []) {
    const size = pr.max.map((v, i) => v - pr.min[i]);
    const g = new THREE.BoxGeometry(size[0], size[1], size[2]);
    propGeos.push(g);
    const m = new THREE.Mesh(g, propMat);
    m.position.set(...pr.min.map((v, i) => v + size[i] / 2));
    m.castShadow = true; m.receiveShadow = true;
    scene.add(m);
  }

  const target = new Set((demo.target || []).map((t) => ALIAS[t] || t));
  const skin = new THREE.MeshStandardMaterial({ color: SKIN, roughness: 0.62, metalness: 0 });
  const hi = new THREE.MeshStandardMaterial({ color: TARGET, roughness: 0.5, metalness: 0 });
  const mat = (part) => (target.has(part) ? hi : skin);
  const geos = [];
  const mesh = (geo, part) => {
    geos.push(geo);
    const m = new THREE.Mesh(geo, mat(part));
    m.castShadow = true;
    scene.add(m);
    return m;
  };

  const segs = SEGMENTS.map(([name, a, b, r, part]) => {
    // 길이 1짜리 원기둥 + 양 끝 공 = 캡슐. 원기둥만 길이에 맞춰 늘린다(뼈 길이는 늘 같지만 발 등은 다를 수 있어서).
    const body = mesh(new THREE.CylinderGeometry(r, r, 1, 20, 1, true), part);
    const capA = mesh(new THREE.SphereGeometry(r, 20, 14), part);
    const capB = mesh(new THREE.SphereGeometry(r, 20, 14), part);
    return { a, b, body, capA, capB };
  });
  const balls = BALLS.map(([name, j, r, part]) => ({ j, m: mesh(new THREE.SphereGeometry(r, 28, 20), part) }));
  const torso = TORSO.map(([name, along, fwd, radii, part]) => ({ along, fwd, radii, m: mesh(new THREE.SphereGeometry(1, 36, 24), part) }));

  const tmp = new THREE.Vector3();
  const basis = new THREE.Matrix4();
  function pose(p) {
    const { joints: J, axis, front, lateral } = solve(p);
    for (const s of segs) {
      const A = v3(J[s.a]), B = v3(J[s.b]);
      const d = tmp.subVectors(B, A);
      const l = d.length();
      s.body.position.copy(A).addScaledVector(d, 0.5);
      s.body.scale.set(1, Math.max(l, 1e-3), 1);
      s.body.quaternion.setFromUnitVectors(UP, d.normalize());
      s.capA.position.copy(A);
      s.capB.position.copy(B);
    }
    for (const b of balls) b.m.position.copy(v3(J[b.j]));
    // 손은 손목보다 조금 더 아래팔 방향으로
    for (const s of ['R', 'L']) {
      const hand = balls.find((b) => b.j === 'wrist' + s).m;
      const dir = v3(J['wrist' + s]).sub(v3(J['elbow' + s])).normalize();
      hand.position.addScaledVector(dir, 0.035);
    }
    const ax = v3(axis), fr = v3(front), la = v3(lateral);
    basis.makeBasis(fr, ax, la);
    for (const t of torso) {
      t.m.position.copy(v3(J.pelvis)).addScaledVector(ax, t.along).addScaledVector(fr, t.fwd);
      t.m.quaternion.setFromRotationMatrix(basis);
      t.m.scale.set(t.radii[0], t.radii[1], t.radii[2]);
    }
  }

  // 카메라: 옆에서 조금 앞으로 돈 곳(view.az)에서 살짝 내려다본다(view.el). 한 바퀴 동안의 몸 범위에 맞춘다.
  const camera = new THREE.PerspectiveCamera(26, 1, 0.1, 50);
  const box = bounds(demo);
  for (const pr of demo.props || []) { // 소품이 너무 멀리 있으면 화면이 작아지므로 몸 근처 0.3m까지만 넣는다
    box.lo[0] = Math.min(box.lo[0], Math.max(pr.min[0], box.lo[0] - 0.3));
    box.hi[0] = Math.max(box.hi[0], Math.min(pr.max[0], box.hi[0] + 0.3));
  }
  // 관절 범위에 몸 두께(0.13m)를 더하고 바닥(y=0)까지 넣은 상자를 화면에 다 들어오게 한다.
  const pad = 0.13;
  const bLo = [box.lo[0] - pad, 0, box.lo[2] - pad], bHi = [box.hi[0] + pad, Math.max(box.hi[1] + pad, 0.5), box.hi[2] + pad];
  const center = new THREE.Vector3((bLo[0] + bHi[0]) / 2, (bLo[1] + bHi[1]) / 2, (bLo[2] + bHi[2]) / 2);
  const az = THREE.MathUtils.degToRad(demo.view?.az ?? 26);
  const el = THREE.MathUtils.degToRad(demo.view?.el ?? 10);
  const viewDir = new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el));
  const right = new THREE.Vector3().crossVectors(UP, viewDir).normalize();
  const camUp = new THREE.Vector3().crossVectors(viewDir, right);
  const corners = [];
  for (const x of [bLo[0], bHi[0]]) for (const y of [bLo[1], bHi[1]]) for (const z of [bLo[2], bHi[2]]) corners.push(new THREE.Vector3(x, y, z).sub(center));
  function fit() {
    const w = host.clientWidth || 320, h = host.clientHeight || 200;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const half = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    // 모서리마다 "이 거리보다 멀어야 화면 안에 들어온다"를 구해 가장 큰 값을 쓴다
    let dist = 0;
    for (const c of corners) {
      const toward = c.dot(viewDir); // 카메라 쪽으로 나온 만큼 더 가깝다
      dist = Math.max(dist, toward + Math.abs(c.dot(right)) / (half * camera.aspect), toward + Math.abs(c.dot(camUp)) / half);
    }
    camera.position.copy(center).addScaledVector(viewDir, dist * 1.04);
    camera.lookAt(center);
    camera.updateProjectionMatrix();
  }

  let running = false, raf = 0, last = 0, t = 0;
  const frame = (now) => {
    if (!running) return;
    t += Math.min(0.1, (now - (last || now)) / 1000);
    last = now;
    pose(sample(demo, t));
    renderer.render(scene, camera);
    raf = requestAnimationFrame(frame);
  };
  const ro = new ResizeObserver(() => { fit(); renderer.render(scene, camera); });
  ro.observe(host);
  fit();
  // 움직임 줄이기 설정이면 일하는 자세(두 번째 장면)로 멈춰 둔다.
  pose(still ? demo.frames[Math.min(1, demo.frames.length - 1)].pose : sample(demo, 0));
  renderer.render(scene, camera);

  return {
    canvas,
    get running() { return running; },
    start() { if (running) return; running = true; last = 0; raf = requestAnimationFrame(frame); },
    stop() { running = false; cancelAnimationFrame(raf); },
    /** 멈춘 채 t초 장면을 그린다(검사·미리보기용). */
    seek(sec) { t = sec; pose(sample(demo, t)); renderer.render(scene, camera); },
    dispose() {
      running = false;
      cancelAnimationFrame(raf);
      ro.disconnect();
      geos.forEach((g) => g.dispose());
      propGeos.forEach((g) => g.dispose()); propMat.dispose();
      skin.dispose(); hi.dispose(); floor.geometry.dispose(); floor.material.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.remove();
    },
  };
}
