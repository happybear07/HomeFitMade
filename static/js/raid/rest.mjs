const el=document.getElementById('raid-rest-timer');
if(el){const end=performance.now()+Number(el.dataset.seconds)*1000;const id=setInterval(()=>{const left=Math.max(0,Math.ceil((end-performance.now())/1000));el.textContent=left?`${left}초`:'휴식 완료';if(!left)clearInterval(id);},200);}
