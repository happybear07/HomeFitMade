import {strike,special} from './damage.mjs';
const root=document.querySelector('[data-raid-battle]');
if(root){
 const $=id=>document.getElementById(id);
 const target=Number(root.dataset.target), total=Number(root.dataset.delta), small=Number(root.dataset.small), hp=Number(root.dataset.hp)*100;
 const bar=$('raid-hp'), label=$('raid-hp-label'), art=$('raid-art'), popup=$('raid-popup'), status=$('raid-status');
 let count=0, spent=0, locked=false, started=false, tick=null, calm=null;
 const fmt=n=>Number((n/100).toFixed(2)).toString();
 function render(){bar.value=Math.max(0,hp-spent)/100;art.querySelector('.boss-stage')?.classList.toggle('is-ko',hp-spent<=0);label.textContent=`${fmt(Math.max(0,hp-spent))} / ${bar.max} HP`;$('raid-count').textContent=`${count} / ${target}`;}
 function hit(value,big=false,critical=false){if(value<=0){status.textContent='보스 체력이 0이에요.';return;}
   popup.textContent=`−${fmt(value)}${big?'  SPECIAL!':critical?'  CRITICAL!':''}`;popup.className='raid-pop';art.classList.remove('raid-hit','raid-special','raid-critical');
   void art.offsetWidth;art.classList.add(big?'raid-special':critical?'raid-critical':'raid-hit');popup.classList.add(big||critical?'raid-big':'raid-float');clearTimeout(calm);calm=setTimeout(()=>art.classList.remove('raid-hit','raid-special','raid-critical'),big?800:450);
   status.textContent=big?root.dataset.technique+'!':critical?`CRITICAL! · COMBO × ${count}`:root.dataset.weak==='1'?'WEAK POINT! · 약점 공격':'HIT! · 일반 공격';
 }
 function advance(n){if(locked)return; n=Math.max(count,Math.min(target,n));if(n===count)return;const next=strike(total,small,target,n,root.dataset.unit==='회');const damage=next-spent;count=n;spent=next;render();hit(damage,false,count%5===0&&root.dataset.unit==='회');if(count===target&&$('raid-manual-save'))$('raid-manual-save').disabled=false;}
 function reset(){if(locked)return;count=0;spent=0;render();popup.textContent='';status.textContent='새 세트 준비 · 아직 확정되지 않은 피해';}
 root.addEventListener('click',e=>{if(locked){e.preventDefault();e.stopImmediatePropagation();}},true);
 const pose=$('pose-root');
 if(pose){pose.addEventListener('pose:start',reset);pose.addEventListener('raid:progress',e=>advance(e.detail.goodReps));pose.addEventListener('raid:reset',reset);pose.addEventListener('raid:goal',()=>{$('pose-result').requestSubmit();});}
 $('raid-manual-rep')?.addEventListener('click',()=>advance(count+1));
 $('raid-hold')?.addEventListener('click',()=>{if(started||locked)return;started=true;$('raid-hold').disabled=true;const begin=performance.now();tick=setInterval(()=>{advance(Math.min(target,Math.floor((performance.now()-begin)/1000)));if(count>=target){clearInterval(tick);tick=null;}},100);});
 for(const f of root.querySelectorAll('[data-raid-submit]')) f.addEventListener('submit',e=>{
   if(locked){e.preventDefault();return;}if(count!==target){e.preventDefault();return;}
   e.preventDefault();locked=true;const final=special(total,small);spent=total*100;render();hit(final,true);
   for(const b of root.querySelectorAll('button'))b.disabled=true;
   if(tick)clearInterval(tick);
   // Submit directly after the animation: server recomputes from completed sets.
   setTimeout(()=>HTMLFormElement.prototype.submit.call(f),matchMedia('(prefers-reduced-motion: reduce)').matches?80:850);
 });
 render();
}
