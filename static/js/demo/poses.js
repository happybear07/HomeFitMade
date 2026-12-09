// 운동별 3D 동작 그림의 자세 목록. 좌표와 각도 규칙은 rig.js 맨 위 설명을 보세요.
// - frames를 차례로 지나 처음으로 돌아온다. hold = 그 자세로 멈춰 있는 시간, move = 다음 자세까지 가는 시간(초).
// - target = 초록색으로 칠할 부위: chest, back, abs, glutes, shoulders, upperArms, forearms, thighs, shins
// - props = 벽·의자 같은 상자 { min: [x, y, z], max: [x, y, z] }
// - view = 카메라 방향 { az: 옆에서 앞쪽으로 돈 각도(음수면 뒤쪽), el: 내려다보는 각도 }
// 자세는 data/exercises.json의 description을 그대로 따랐다.
import { L, ANKLE_H } from './rig.js';

const deg = (r) => (r * 180) / Math.PI;
const rad = (d) => (d * Math.PI) / 180;
const dir = (a) => [Math.cos(rad(a)), Math.sin(rad(a))];
const LEG = L.thigh + L.shin;
const LINE = LEG + L.hipBack + L.shoulderAlong; // 발목→어깨 직선 길이
const WRIST_ON_FLOOR = 0.09; // 손바닥을 바닥에 짚었을 때 손목 높이
const LIE = 0.125; // 바닥에 누웠을 때 골반 중심 높이

// ---------- 자주 쓰는 자세 조각 ----------

/** 발끝을 바닥(toeX)에 세우고 몸을 일직선으로 편 엎드린 자세. 발목 높이는 발끝이 바닥에 닿도록 몇 번 고쳐 맞춘다. */
function plankLine(toeX, shoulderY) {
  let ankleY = 0.18, a = 0;
  for (let i = 0; i < 8; i++) {
    a = Math.asin((shoulderY - ankleY) / LINE);
    ankleY = L.footDrop + L.footLen * Math.cos(a) + L.footDrop * Math.sin(a);
  }
  const ankleX = toeX - (L.footLen * Math.sin(a) - L.footDrop * Math.cos(a));
  const k = LEG + L.hipBack;
  return {
    pelvis: [ankleX + Math.cos(a) * k, ankleY + Math.sin(a) * k],
    torso: deg(a),
    ankle: [ankleX, ankleY],
    shoulder: [ankleX + Math.cos(a) * LINE, shoulderY],
  };
}

/** 손으로 바닥을 짚은 푸시업 자세(어깨 높이 shoulderY). hand = [손목 높이, 바깥쪽 거리] */
function pushup(shoulderY, handX, hand = [WRIST_ON_FLOOR, 0.1]) {
  const b = plankLine(0, shoulderY);
  return {
    pelvis: b.pelvis, torso: b.torso,
    arms: { ik: [handX, hand[0], hand[1]], pole: [-1, 0.2, 0.8] },
    legs: { ik: [b.ankle[0], b.ankle[1], 0.02], pole: [0, -1, 0] },
  };
}
const PUSH_TOP = 0.625; // 팔을 편 위 자세의 어깨 높이
const PUSH_BOTTOM = 0.34; // 가슴이 바닥 가까이 내려간 아래 자세
const PUSH_HAND_X = plankLine(0, PUSH_TOP).shoulder[0] - 0.07; // 손은 어깨보다 살짝 가슴 쪽, 어깨보다 조금 넓게

/** 무릎을 바닥(0, 0.06)에 대고 무릎부터 어깨까지 일직선. */
const KNEE = [0, 0.06];
function kneeLine(shoulderY) {
  const len = L.thigh + L.hipBack + L.shoulderAlong;
  const a = Math.asin((shoulderY - KNEE[1]) / len);
  const k = L.thigh + L.hipBack;
  return { pelvis: [KNEE[0] + Math.cos(a) * k, KNEE[1] + Math.sin(a) * k], torso: deg(a), shoulderX: KNEE[0] + Math.cos(a) * len };
}

/** 발목(0, 발목 높이)에서 몸을 a도로 기울인 일직선(벽 푸시업). */
function leanLine(a) {
  const t = dir(a), k = LEG + L.hipBack;
  return { pelvis: [t[0] * k, ANKLE_H + t[1] * k], torso: a };
}

const HANG = { fk: [-92, -88], out: 6 }; // 팔을 옆에 내린 모습
const STAND_LEGS = { ik: [0, ANKLE_H, 0.06], pole: [1, 0, 0.3], foot: 0 };
const STAND = { pelvis: [-0.02, 0.935], torso: 88, neck: 90, arms: HANG, legs: STAND_LEGS };

/** 등을 대고 누운 자세의 바탕(머리가 -x 쪽). */
const SUPINE = { pelvis: [0, LIE], torso: 180, neck: 180 };
/** 배를 대고 엎드린 자세의 바탕(머리가 +x 쪽). */
const PRONE = { pelvis: [0, LIE], torso: 0, neck: -3, legs: { fk: [180, 180], foot: 180 } };
/** 누워서 무릎을 세운 다리(발바닥이 바닥에). */
const KNEES_UP = { ik: [0.48, ANKLE_H, 0.06], pole: [0, 1, 0], foot: 0 };

/** 몸통 위의 한 점(골반에서 along만큼 위, 가슴 쪽으로 fwd만큼). */
function onTorso(pelvis, torso, along, fwd) {
  const t = dir(torso), f = [t[1], -t[0]];
  return [pelvis[0] + t[0] * along + f[0] * fwd, pelvis[1] + t[1] * along + f[1] * fwd];
}

/** 어깨를 바닥에 둔 채 골반을 들어 올린 브릿지(lift: 어깨→골반이 바닥과 이루는 각도). */
function bridge(lift) {
  const shoulder = [SUPINE.pelvis[0] - L.shoulderAlong, LIE];
  const p = [shoulder[0] + L.shoulderAlong * Math.cos(rad(lift)), shoulder[1] + L.shoulderAlong * Math.sin(rad(lift))];
  return { pelvis: p, torso: 180 + lift, neck: 180 - lift * 0.1 };
}

/** 한 발 브릿지: 오른쪽 무릎을 가슴 쪽으로 당겨 두 손으로 허벅지 뒤를 잡는다. */
function oneLegBridge(lift) {
  const b = bridge(lift);
  const thigh = 112 + lift, shin = 8 + lift;
  const t = dir(b.torso);
  const hip = [b.pelvis[0] - t[0] * L.hipBack, b.pelvis[1] - t[1] * L.hipBack];
  const along = dir(thigh), back = dir(thigh - 90);
  const grab = [hip[0] + along[0] * 0.3 + back[0] * 0.07, hip[1] + along[1] * 0.3 + back[1] * 0.07];
  return {
    ...b,
    legR: { fk: [thigh, shin] },
    legL: KNEES_UP,
    armR: { ik: [grab[0], grab[1], -0.02], pole: [0, -1, 1] },
    armL: { ik: [grab[0], grab[1], -0.2], pole: [0, -1, 1] },
  };
}

/** 런지 자세: 앞발은 바닥에, 뒷발은 발끝으로(뒷무릎이 바닥 가까이). */
const lungeFront = (x) => ({ ik: [x, ANKLE_H, 0.06], pole: [1, 0, 0.3], foot: 0 });
const lungeBack = (x) => ({ ik: [x, 0.17, 0.06], pole: [0, -1, 0], foot: -75 });

/** 왼쪽과 오른쪽 팔다리를 맞바꾼다(좌우 번갈아 하는 운동). */
const swap = (pose) => {
  const out = { ...pose };
  for (const [a, b] of [['armR', 'armL'], ['legR', 'legL']]) { out[a] = pose[b]; out[b] = pose[a]; }
  for (const k of Object.keys(out)) if (out[k] === undefined) delete out[k];
  return out;
};
/** 양쪽 다리를 따로 적을 때 legs를 뺀다. */
const legsApart = (pose, legR, legL) => {
  const out = { ...pose, legR, legL };
  delete out.legs;
  return out;
};

// ---------- 운동별 자세 재료 ----------

const pushTop = pushup(PUSH_TOP, PUSH_HAND_X);
const pushBottom = pushup(PUSH_BOTTOM, PUSH_HAND_X);

const KNEE_TOP = 0.62;
const KNEE_HAND_X = kneeLine(KNEE_TOP).shoulderX - 0.07;
const kneePush = (y) => {
  const k = kneeLine(y);
  return {
    pelvis: k.pelvis, torso: k.torso,
    arms: { ik: [KNEE_HAND_X, WRIST_ON_FLOOR, 0.1], pole: [-1, 0.2, 0.8] },
    legs: { ik: [KNEE[0] + dir(160)[0] * L.shin, KNEE[1] + dir(160)[1] * L.shin, 0.03], pole: [0, -1, 0] },
  };
};

const wallPush = (a) => ({
  ...leanLine(a),
  arms: { ik: [1.07, 1.18, 0.08], pole: [-0.5, -1, 0.8] },
  legs: { ik: [0, ANKLE_H, 0.08], pole: [1, 0, 0], foot: 0 },
});

const dip = (pelvis, torso) => ({
  pelvis, torso, neck: 90,
  arms: { ik: [-0.05, 0.49, 0], pole: [-1, 0, 0] },
  legs: { ik: [0.65, ANKLE_H, 0.06], pole: [0.3, 1, 0], foot: 0 },
});

const pike = (pelvis, torso, neck) => ({
  pelvis, torso, neck,
  arms: { ik: [0.98, WRIST_ON_FLOOR, 0.08], pole: [-1, 0, 0.8] },
  legs: { ik: [0, 0.155, 0.03], pole: [1, 0, 0] },
});

const yt = (arm, lift = 0) => ({ ...PRONE, torso: lift, arms: arm });

/** 벽 짚고 카프 레이즈. 발끝(0.15, 0.035)은 그대로, 발뒤꿈치를 들면 발목이 (0.047, 0.15)로 올라간다. */
const calf = (raise) => {
  const ankle = raise ? [0.047, 0.15] : [0, ANKLE_H];
  return {
    pelvis: [-0.03 + ankle[0], 0.935 + (ankle[1] - ANKLE_H)], torso: 86, neck: 90,
    arms: { ik: [0.323, 1.2, 0.05], pole: [-0.3, -1, 0.8] },
    legs: { ik: [ankle[0], ankle[1], 0.06], pole: [1, 0, 0], foot: raise ? -35 : 0 },
  };
};

/** 팔꿈치를 어깨 아래에 둔 플랭크. dy만큼 골반을 들썩여 숨 쉬는 느낌을 낸다. */
const plankBase = plankLine(0, 0.33);
const forearmPlank = (dy) => ({
  pelvis: [plankBase.pelvis[0], plankBase.pelvis[1] + dy], torso: plankBase.torso,
  arms: { ik: [plankBase.shoulder[0] + L.forearm, 0.045, 0.02], pole: [0, -1, 0] },
  legs: { ik: [plankBase.ankle[0], plankBase.ankle[1], 0.02], pole: [0, -1, 0] },
});

/** 사이드 플랭크: 몸 방향(15.5도)을 축으로 -90도 굴려 왼쪽 팔꿈치와 발 옆면이 바닥에 닿게 한다. */
const SIDE_T = 15.5;
const sidePlank = (dy) => ({
  pelvis: [0.85, 0.374 + dy], torso: SIDE_T, roll: -90,
  legs: { fk: [SIDE_T + 180, SIDE_T + 180] },
  armL: { fk: [0, SIDE_T - 90], out: [90, 0] }, // 위팔은 바닥으로, 아래팔은 가슴 쪽 바닥에
  armR: { fk: [0, 0], out: [90, 90] }, // 위쪽 팔은 천장으로
});

/** 네발 기기 자세(손은 어깨 아래, 무릎은 골반 아래). */
const QUAD = { pelvis: [0, 0.49], torso: 15, arms: { fk: [-90, -90] }, legs: { fk: [-90, -180], foot: 190 } };

const climb = plankLine(0, PUSH_TOP);
const climberLeg = (inward) => ({
  ik: inward ? [climb.ankle[0] + 0.52, 0.34, 0.02] : [climb.ankle[0], climb.ankle[1], 0.02],
  pole: [1, -0.6, 0],
});

const lungeMid = { pelvis: [-0.2, 0.82], torso: 89, neck: 90, arms: HANG, legL: lungeFront(0), legR: { ik: [-0.45, 0.2, 0.06], pole: [0.5, -1, 0], foot: -30 } };
const lungeLow = { pelvis: [-0.43, 0.51], torso: 89, neck: 90, arms: HANG, legL: lungeFront(0), legR: lungeBack(-0.84) };
const lungeStand = legsApart(STAND, STAND_LEGS, STAND_LEGS);

const jumpLungeA = {
  pelvis: [0, 0.52], torso: 90, neck: 90,
  legL: lungeFront(0.4), legR: lungeBack(-0.42),
  armR: { fk: [-50, -10], out: 6 }, armL: { fk: [-120, -80], out: 6 },
};
const jumpLungeAir = {
  pelvis: [0, 1.0], torso: 90, neck: 90,
  legL: { ik: [0.15, 0.32, 0.06], pole: [1, 0, 0.3], foot: -30 }, legR: { ik: [-0.15, 0.32, 0.06], pole: [1, 0, 0.3], foot: -30 },
  armR: { fk: [-90, -60], out: 6 }, armL: { fk: [-90, -60], out: 6 },
};

const bulgarianRear = { ik: [-0.8, 0.5, 0], pole: [0, -1, 0], foot: 190 }; // 발등을 의자 위에

const deadBug = { ...SUPINE, arms: { fk: [90, 90] }, legs: { fk: [90, 0] } };
const deadBugA = { ...deadBug, armR: { fk: [172, 172] }, legL: { fk: [12, 12] } };

const crunch = (torso, neck) => {
  // 손끝을 귀 옆에 가볍게 댄다(팔꿈치는 옆으로)
  const nb = onTorso(SUPINE.pelvis, torso, L.torso, 0), n = dir(neck);
  const ear = [nb[0] + n[0] * 0.17, nb[1] + n[1] * 0.17];
  return { pelvis: SUPINE.pelvis, torso, neck, legs: KNEES_UP, arms: { ik: [ear[0], ear[1], -0.04], pole: [0.3, 0.2, 1] } };
};

const birdDogA = { ...QUAD, armR: { fk: [12, 12] }, legL: { fk: [-176, -176], foot: 270 } };

const proneReach = { ...PRONE, arms: { fk: [2, 2], out: 12 } };
const proneReachA = { ...proneReach, armR: { fk: [16, 16], out: 12 }, legL: { fk: [168, 168], foot: 180 } };

// ---------- 운동별 ----------

export const DEMOS = {
  // ----- 상체 -----
  wall_push_up: {
    label: '가슴 · 어깨 · 팔 뒤쪽', target: ['chest', 'shoulders', 'upperArms'], move: 1.0,
    view: { az: -32, el: 8 },
    props: [{ min: [1.12, 0, -0.7], max: [1.18, 1.9, 0.7] }],
    frames: [{ pose: wallPush(66), hold: 0.4, move: 1.2 }, { pose: wallPush(53), hold: 1.0, move: 1.0 }],
  },
  knee_push_up: {
    label: '가슴 · 어깨 · 팔 뒤쪽', target: ['chest', 'shoulders', 'upperArms'], move: 1.0,
    frames: [{ pose: kneePush(KNEE_TOP), hold: 0.35, move: 1.1 }, { pose: kneePush(0.3), hold: 0.15, move: 0.8 }],
  },
  push_up: {
    label: '가슴 · 어깨 · 팔 뒤쪽', target: ['chest', 'shoulders', 'upperArms'], move: 1.0,
    frames: [{ pose: pushTop, hold: 0.35, move: 1.1 }, { pose: pushBottom, hold: 0.15, move: 0.8 }],
  },
  chair_dip: {
    label: '팔 뒤쪽 · 어깨', target: ['upperArms', 'shoulders'], move: 1.0,
    props: [{ min: [-0.5, 0, -0.28], max: [-0.02, 0.45, 0.28] }],
    frames: [{ pose: dip([0.09, 0.565], 96), hold: 0.3, move: 1.2 }, { pose: dip([0.1, 0.32], 94), hold: 0.2, move: 0.9 }],
  },
  pike_push_up: {
    label: '어깨 · 팔 뒤쪽', target: ['shoulders', 'upperArms'], move: 1.0, view: { az: 10, el: 10 },
    frames: [{ pose: pike([0.37, 0.86], -52, -52), hold: 0.3, move: 1.2 }, { pose: pike([0.55, 0.74], -80, -45), hold: 0.2, move: 0.9 }],
  },
  clap_push_up: {
    label: '가슴 · 어깨 · 팔 뒤쪽', target: ['chest', 'shoulders', 'upperArms'], move: 0.4,
    frames: [
      { pose: pushTop, hold: 0.25, move: 0.7 },
      { pose: pushBottom, hold: 0.05, move: 0.22 },
      { pose: pushup(0.78, PUSH_HAND_X + 0.05, [0.32, -0.14]), hold: 0.12, move: 0.25 }, // 손이 떠서 손뼉
    ],
  },
  prone_y_t_raise: {
    label: '등 위쪽 · 어깨', target: ['back', 'shoulders'], move: 0.6, view: { az: 18, el: 50 },
    frames: [
      { pose: yt({ fk: [2, 2], out: 38 }), hold: 0.2 },
      { pose: yt({ fk: [14, 14], out: 38 }, 3), hold: 0.8 }, // Y
      { pose: yt({ fk: [2, 2], out: 38 }), hold: 0.1, move: 0.5 },
      { pose: yt({ fk: [0, 0], out: 88 }), hold: 0.1 },
      { pose: yt({ fk: [90, 90], out: 72 }, 3), hold: 0.8 }, // T
      { pose: yt({ fk: [0, 0], out: 88 }), hold: 0.1, move: 0.5 },
    ],
  },

  // ----- 하체 -----
  bodyweight_squat: {
    label: '허벅지 · 엉덩이', target: ['thighs', 'glutes'], move: 1.0,
    frames: [
      { pose: { ...STAND, arms: { fk: [-93, -88], out: 6 } }, hold: 0.35, move: 1.1 },
      { pose: { pelvis: [-0.3, 0.5], torso: 50, neck: 72, arms: { fk: [6, 6], out: 4 }, legs: STAND_LEGS }, hold: 0.2, move: 0.9 },
    ],
  },
  glute_bridge: {
    label: '엉덩이 · 허벅지 뒤쪽', target: ['glutes'], move: 1.0, view: { az: 24, el: 16 },
    frames: [
      { pose: { ...bridge(0), arms: { fk: [-4, -2], out: 10 }, legs: KNEES_UP }, hold: 0.3, move: 1.0 },
      { pose: { ...bridge(38), arms: { fk: [-4, -2], out: 10 }, legs: KNEES_UP }, hold: 0.8, move: 1.2 },
    ],
  },
  reverse_lunge: {
    label: '허벅지 · 엉덩이', target: ['thighs', 'glutes'], move: 0.5,
    frames: [
      { pose: lungeStand, hold: 0.3 }, { pose: lungeMid, move: 0.55 }, { pose: lungeLow, hold: 0.3 }, { pose: lungeMid },
      { pose: lungeStand, hold: 0.3 }, { pose: swap(lungeMid), move: 0.55 }, { pose: swap(lungeLow), hold: 0.3 }, { pose: swap(lungeMid) },
    ],
  },
  wall_sit: {
    label: '허벅지 · 엉덩이', target: ['thighs', 'glutes'], move: 1.0,
    props: [{ min: [-0.18, 0, -0.7], max: [-0.115, 1.9, 0.7] }],
    frames: [
      { pose: { pelvis: [0, 0.8], torso: 90, neck: 90, arms: { fk: [-90, -90], out: 10 }, legs: { ik: [0.43, ANKLE_H, 0.06], pole: [1, 0, 0.3], foot: 0 } }, hold: 0.4, move: 1.2 },
      { pose: { pelvis: [0, 0.51], torso: 90, neck: 90, arms: { fk: [-90, -90], out: 10 }, legs: { ik: [0.43, ANKLE_H, 0.06], pole: [1, 0, 0.3], foot: 0 } }, hold: 2.5, move: 1.0 },
    ],
  },
  jump_squat: {
    label: '허벅지 · 엉덩이', target: ['thighs', 'glutes'], move: 0.5,
    frames: [
      { pose: { ...STAND, arms: { fk: [-93, -88], out: 6 } }, hold: 0.2, move: 0.6 },
      { pose: { pelvis: [-0.26, 0.56], torso: 55, neck: 75, arms: { fk: [-140, -130], out: 6 }, legs: STAND_LEGS }, hold: 0.05, move: 0.25 },
      { pose: { pelvis: [-0.02, 1.13], torso: 88, neck: 90, arms: { fk: [100, 100], out: 8 }, legs: { ik: [0, 0.28, 0.06], pole: [1, 0, 0.3], foot: -45 } }, hold: 0.12, move: 0.25 },
      { pose: { pelvis: [-0.18, 0.7], torso: 65, neck: 80, arms: { fk: [0, 5], out: 6 }, legs: STAND_LEGS }, hold: 0.15, move: 0.5 },
    ],
  },
  bulgarian_split_squat: {
    label: '허벅지 · 엉덩이', target: ['thighs', 'glutes'], move: 1.0,
    props: [{ min: [-1.25, 0, -0.25], max: [-0.84, 0.46, 0.25] }],
    frames: [
      { pose: { pelvis: [-0.25, 0.89], torso: 88, neck: 90, arms: HANG, legL: lungeFront(0), legR: bulgarianRear }, hold: 0.3, move: 1.1 },
      { pose: { pelvis: [-0.3, 0.5], torso: 84, neck: 88, arms: HANG, legL: lungeFront(0), legR: bulgarianRear }, hold: 0.3, move: 1.0 },
    ],
  },
  split_squat_jump: {
    label: '허벅지 · 엉덩이', target: ['thighs', 'glutes'], move: 0.3,
    frames: [{ pose: jumpLungeA, hold: 0.12 }, { pose: jumpLungeAir, hold: 0.08 }, { pose: swap(jumpLungeA), hold: 0.12 }, { pose: swap(jumpLungeAir), hold: 0.08 }],
  },
  wall_calf_raise: {
    label: '종아리', target: ['shins'], move: 1.0, view: { az: -35, el: 8 },
    props: [{ min: [0.4, 0, -0.7], max: [0.46, 1.9, 0.7] }],
    frames: [{ pose: calf(false), hold: 0.3, move: 0.8 }, { pose: calf(true), hold: 1.0, move: 1.0 }],
  },
  single_leg_glute_bridge: {
    label: '엉덩이 · 허벅지 뒤쪽', target: ['glutes'], move: 1.0, view: { az: 24, el: 16 },
    frames: [{ pose: oneLegBridge(0), hold: 0.3, move: 1.0 }, { pose: oneLegBridge(36), hold: 0.8, move: 1.2 }],
  },
  single_leg_rdl: {
    label: '엉덩이 · 허벅지 뒤쪽', target: ['glutes', 'thighs'], move: 1.0,
    frames: [
      { pose: { pelvis: [-0.02, 0.925], torso: 90, neck: 90, arms: { fk: [-90, -90], out: 4 }, legL: STAND_LEGS, legR: { fk: [-100, -110] } }, hold: 0.3, move: 1.3 },
      { pose: { pelvis: [-0.14, 0.86], torso: 12, neck: 14, arms: { fk: [-90, -90], out: 4 }, legL: STAND_LEGS, legR: { fk: [-168, -168] } }, hold: 0.4, move: 1.1 },
    ],
  },

  // ----- 코어 -----
  dead_bug: {
    label: '복부', target: ['abs'], move: 0.9, view: { az: 30, el: 24 },
    frames: [{ pose: deadBug, hold: 0.3 }, { pose: deadBugA, hold: 0.4 }, { pose: deadBug, hold: 0.3 }, { pose: swap(deadBugA), hold: 0.4 }],
  },
  crunch: {
    label: '복부', target: ['abs'], move: 0.9, view: { az: 26, el: 16 },
    frames: [{ pose: crunch(180, 180), hold: 0.3, move: 0.8 }, { pose: crunch(148, 135), hold: 0.5, move: 0.9 }],
  },
  plank: {
    label: '복부 · 몸통', target: ['abs'], move: 1.2,
    frames: [{ pose: forearmPlank(0), hold: 1.0 }, { pose: forearmPlank(0.008), hold: 1.0 }],
  },
  side_plank: {
    label: '옆구리 · 복부', target: ['abs'], move: 1.2,
    frames: [{ pose: sidePlank(0), hold: 1.0 }, { pose: sidePlank(0.008), hold: 1.0 }],
  },
  bird_dog: {
    label: '등 · 엉덩이', target: ['back', 'glutes'], move: 0.95, view: { az: 30, el: 18 },
    frames: [{ pose: QUAD, hold: 0.3 }, { pose: birdDogA, hold: 0.6 }, { pose: QUAD, hold: 0.3 }, { pose: swap(birdDogA), hold: 0.6 }],
  },
  mountain_climber: {
    label: '복부 · 어깨', target: ['abs', 'shoulders'], move: 0.32,
    frames: [
      { pose: legsApart(pushTop, climberLeg(true), climberLeg(false)), hold: 0.05 },
      { pose: legsApart(pushTop, climberLeg(false), climberLeg(true)), hold: 0.05 },
    ],
  },
  v_up: {
    label: '복부', target: ['abs'], move: 0.85, view: { az: 26, el: 14 },
    frames: [
      { pose: { ...SUPINE, arms: { fk: [180, 180] }, legs: { fk: [0, 0] } }, hold: 0.3, move: 0.8 },
      { pose: { pelvis: SUPINE.pelvis, torso: 118, neck: 112, arms: { fk: [28, 28] }, legs: { fk: [62, 62] } }, hold: 0.3, move: 0.9 },
    ],
  },
  prone_arm_leg_raise: {
    label: '등 · 엉덩이', target: ['back', 'glutes'], move: 0.7, view: { az: 34, el: 22 },
    frames: [{ pose: proneReach, hold: 0.3 }, { pose: proneReachA, hold: 1.2 }, { pose: proneReach, hold: 0.3 }, { pose: swap(proneReachA), hold: 1.2 }],
  },
  lying_leg_raise: {
    label: '복부', target: ['abs'], move: 1.0, view: { az: 26, el: 16 },
    frames: [
      { pose: { ...SUPINE, arms: { fk: [-3, -3], out: 12 }, legs: { fk: [8, 8] } }, hold: 0.3, move: 1.0 },
      { pose: { ...SUPINE, arms: { fk: [-3, -3], out: 12 }, legs: { fk: [88, 88] } }, hold: 0.3, move: 1.4 },
    ],
  },
};
