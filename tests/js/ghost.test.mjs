import {test} from 'node:test';
import assert from 'node:assert/strict';
import {countAt,capture} from '../../static/js/pose/ghost.mjs';
test('ghost uses actual recorded timestamps',()=>{assert.equal(countAt([1000,3000,8000],2999),1);assert.equal(countAt([1000,3000,8000],3000),2);assert.equal(countAt([],30000),0);});
test('capture adds only new good repetitions',()=>{const t=[];capture(t,1,1250);capture(t,1,1500);capture(t,2,5000);assert.deepEqual(t,[1250,5000]);});
