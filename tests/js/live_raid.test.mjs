import {test} from 'node:test';
import assert from 'node:assert/strict';
import {strike,special} from '../../static/js/raid/damage.mjs';
test('every hit and special sum exactly to set budget',()=>{
 for(const total of [1,10,15,20,45])for(const target of [1,7,10,30,60]){
  const small=Math.min(600,total*60);let prior=0,sum=0;
  for(let count=1;count<=target;count++){const next=strike(total,small,target,count);assert.ok(next>=prior);sum+=next-prior;prior=next;}
  assert.equal(sum+special(total,small),total*100);assert.ok(special(total,small)>0);
 }
});
test('cap and excess reps cannot add damage',()=>{
 assert.equal(strike(0,0,10,100),0);assert.equal(special(0,0),0);assert.equal(strike(15,900,10,11),900);assert.equal(strike(15,900,10,-2),0);
});
test('fifth repetition is a stronger critical without raising total damage',()=>{
 const normal=strike(15,900,10,4)-strike(15,900,10,3);
 const crit=strike(15,900,10,5)-strike(15,900,10,4);
 assert.ok(crit>normal);assert.equal(strike(15,900,10,10)+special(15,900),1500);
 assert.equal(strike(15,900,10,5,false),450);
});
