/* 입력 중인 값만 읽는다. 요청 전송이나 사용자 정보 저장 없음. */
(() => {
  "use strict";
  const panel = document.getElementById("recommend-preview");
  if (!panel) return;
  const form = panel.closest("form");
  if (!form) return;
  const h = form.querySelector('[name="height"]');
  const w = form.querySelector('[name="weight"]');
  const status = panel.querySelector("#rp-status");
  const groups = panel.querySelectorAll(".rp-group");
  const cutoff = Number(panel.dataset.bmiCutoff);
  function refresh() {
    const height = h.valueAsNumber, weight = w.valueAsNumber;
    const level = form.querySelector('[name="level"]:checked');
    panel.dataset.level = level ? level.value : "";
    const progress = document.getElementById("progress-preview");
    const notice = document.getElementById("rp-progress-unsaved");
    if (progress && notice) {
      notice.hidden = height === Number(progress.dataset.savedHeight)
        && weight === Number(progress.dataset.savedWeight)
        && !!level && level.value === progress.dataset.savedLevel;
    }
    const valid = Number.isFinite(height) && Number.isFinite(weight)
      && height >= Number(panel.dataset.heightMin) && height <= Number(panel.dataset.heightMax)
      && weight >= Number(panel.dataset.weightMin) && weight <= Number(panel.dataset.weightMax);
    const bmi = valid ? weight / ((height / 100) ** 2) : null;
    const group = valid && bmi >= cutoff ? "high" : "normal";
    groups.forEach(el => { el.hidden = el.dataset.group !== group; });
    status.textContent = valid
      ? `현재 BMI ${bmi.toFixed(1)} · ${bmi >= cutoff ? "25 이상 (고부담 운동 대체)" : "25 미만"} · ${level ? level.value : "난이도 미선택"}`
      : "키와 몸무게를 허용 범위 내에서 입력해 주세요. 현재 표는 BMI 25 미만 예시입니다.";
  }
  form.addEventListener("input", refresh);
  form.addEventListener("change", refresh);
  panel.addEventListener("toggle", refresh);
  refresh();
})();
