// [data-demo="운동id"] 자리에 3D 동작 그림을 붙인다. 그 운동의 자세가 poses.js에 없으면 아무것도 하지 않는다(영상 그대로).
// 화면에 보일 때만 그리고, 안 보이면 지운다(도감처럼 그림이 많은 화면에서 휴대폰 메모리를 아끼려고).
import { DEMOS } from './poses.js';

const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
let lib = null; // figure.js(three.js 포함)는 그림이 필요할 때 한 번만 받는다
const load = () => (lib ||= import('./figure.js'));

function mount(slot) {
  const demo = DEMOS[slot.dataset.demo];
  if (!demo) return;
  slot.classList.add('has-demo');
  const stage = document.createElement('div');
  stage.className = 'demo-stage';
  const tag = document.createElement('span');
  tag.className = 'demo-tag';
  tag.textContent = demo.label;
  slot.append(stage, tag);
  for (const note of document.querySelectorAll(`[data-demo-note="${slot.dataset.demo}"]`)) {
    note.textContent = '3D 동작 그림 · 초록색이 주로 쓰는 부위예요. 자세한 자세는 설명을 함께 보세요.';
  }

  let fig = null, busy = false, visible = false, paused = reduced;
  const sync = async () => {
    if (busy) return;
    if (visible && !fig) {
      busy = true;
      try {
        const { createFigure } = await load();
        fig = createFigure(stage, demo, { label: (slot.dataset.label || '') + ' 동작 그림', still: reduced });
      } catch (err) {
        // WebGL이 없거나 three.js를 못 받으면 원래 영상으로 되돌린다
        console.warn('3D 동작 그림을 그릴 수 없어요:', err);
        slot.classList.remove('has-demo');
        stage.remove(); tag.remove();
        io.disconnect();
        return;
      } finally { busy = false; }
    }
    if (!visible && fig) { fig.dispose(); fig = null; }
    if (fig) (visible && !paused && !document.hidden) ? fig.start() : fig.stop();
    if (visible !== !!fig) sync();
  };
  const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; sync(); }, { rootMargin: '120px' });
  io.observe(slot);
  document.addEventListener('visibilitychange', sync);
  stage.addEventListener('click', () => { paused = !paused; sync(); });
}

document.querySelectorAll('[data-demo]').forEach(mount);
