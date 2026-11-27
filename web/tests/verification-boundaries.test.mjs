import test from 'node:test';
import assert from 'node:assert/strict';
import {validateVerdicts} from '../server/agent.mjs';
import {schemas} from '../server/common.mjs';
const quote='Hybrid retrieval combines lexical and semantic signals.';
const sources=[{id:'S1',passages:[{id:'S1:P1',text:quote}]}];
const claims=[{id:'C1',claim:'One'},{id:'C2',claim:'Two'}];
const good={claim_id:'C2',verdict:'supported',reason:'The passage supports it.',evidence:[{passage_id:'S1:P1',quote}]};
test('malformed or excessive evidence downgrades only that claim',()=>{
  for(const evidence of [Array(4).fill(good.evidence[0]),[null],[{passage_id:'S1:P1',quote:17}],null]){
    const result=validateVerdicts(claims,[{...good,claim_id:'C1',evidence},good],sources);
    assert.equal(result[0].verdict,'insufficient');assert.equal(result[1].verdict,'supported');
  }
});
test('missing and duplicate checks never become support',()=>{
  for(const raw of [[],null,[good,good]]){assert.equal(validateVerdicts(claims,raw,sources)[0].verdict,'insufficient');}
  assert.equal(validateVerdicts(claims,[good,good],sources)[1].verdict,'insufficient');
});
test('provider schema enforces the runtime evidence and source bounds',()=>{
  assert.equal(schemas.verify.properties.verdicts.items.properties.evidence.maxItems,3);
  assert.equal(schemas.search.properties.selected_urls.maxItems,3);
  assert.equal(schemas.draft.properties.claims.items.properties.claim.maxLength,450);
});
