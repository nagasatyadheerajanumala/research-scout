import test from 'node:test';
import assert from 'node:assert/strict';
import {makeHandler} from '../server/handler.mjs';
import {Store,dayKey} from '../server/store.mjs';
import {initialState,validateVerdicts,publicReport} from '../server/agent.mjs';
import {hash,publicURL,ScoutError} from '../server/common.mjs';
import {readSource} from '../server/sources.mjs';
import {OpenAIProvider} from '../server/provider.mjs';
import {database,fixtureProvider,fixtureSource,sourceText} from './helpers.mjs';
const token='a'.repeat(64);
function setup(options={}) {
  const db=database(),provider=options.provider||fixtureProvider();
  const handler=makeHandler({provider,sourceReader:fixtureSource,clock:options.clock});
  const env={SCOUT_DB:db,OPENAI_API_KEY:'fixture-secret',SCOUT_DAILY_LIMIT_USD:'5',...options.env};
  const id=crypto.randomUUID();
  async function call(path,method='GET',body,extra={}) {
    const r=await handler({env,request:new Request(`https://dheerajanumala.com/api/research-scout${path}`,{method,headers:{'Content-Type':'application/json','X-Scout-Token':token,'CF-Connecting-IP':'203.0.113.7',...extra},body:body?JSON.stringify(body):undefined})});
    return {status:r.status,data:await r.json(),headers:r.headers};
  }
  return {db,provider,call,id,env};
}
test('full API: real state machine performs search, read, verification and follow-up',async()=>{
  const {call,id,provider,db}=setup();let {data}=await call('/jobs','POST',{id,question:'Are MCP output schemas required?'});
  for(let i=0;data.status==='running' && i<24;i++) ({data}=await call(`/jobs/${id}/step`,'POST',null,{'X-Scout-Version':String(data.version)}));
  assert.equal(data.status,'complete');assert.equal(data.report.round,2);assert.equal(data.report.sources.length,2);assert.equal(data.report.claims[0].verdict,'supported');
  assert.deepEqual(provider.calls.map(c=>c.stage),['plan','search','draft','verify','reflect','search','draft','verify']);
  assert.equal(JSON.stringify(data).includes(sourceText),false);assert.equal(JSON.stringify(data).includes('fixture-secret'),false);
  assert.equal(db.sql.prepare('SELECT COUNT(*) AS n FROM scout_usage WHERE settled=1').get().n,8);
  assert.equal((await call(`/jobs/${id}`)).headers.get('cache-control'),'no-store, private');
});
test('sessions cannot read another report; creation is idempotent; stale steps do not run',async()=>{
  const {call,id,provider}=setup();const body={id,question:'Are MCP output schemas required?'};
  await call('/jobs','POST',body);assert.equal((await call('/jobs','POST',body)).data.version,0);
  assert.equal((await call(`/jobs/${id}`,'GET',null,{'X-Scout-Token':'b'.repeat(64)})).status,404);
  await call(`/jobs/${id}/step`,'POST',null,{'X-Scout-Version':'0'});
  assert.equal((await call(`/jobs/${id}/step`,'POST',null,{'X-Scout-Version':'0'})).status,409);assert.equal(provider.calls.length,1);
});
test('concurrent steps call the provider once',async()=>{
  let release;const provider=fixtureProvider(),complete=provider.complete;
  provider.complete=async(...args)=>{await new Promise(r=>release=r);return complete(...args);};
  const {call,id}=setup({provider});await call('/jobs','POST',{id,question:'Are MCP output schemas required?'});
  const a=call(`/jobs/${id}/step`,'POST',null,{'X-Scout-Version':'0'});
  while(!release)await new Promise(r=>setTimeout(r,1));
  assert.equal((await call(`/jobs/${id}/step`,'POST',null,{'X-Scout-Version':'0'})).status,202);release();await a;assert.equal(provider.calls.length,1);
});
test('budget reservations are atomic, refunds are bounded, unknown failures retain reserve',async()=>{
  const db=database(),s=new Store(db);const r=await Promise.allSettled([s.reserve('a',50000,50000),s.reserve('b',50000,50000)]);
  assert.equal(r.filter(x=>x.status==='fulfilled').length,1);
  await assert.rejects(s.settle('a',50001,50000));await s.settle('a',1000,50000);
  assert.equal(db.sql.prepare('SELECT SUM(amount) AS n FROM scout_usage').get().n,1000);
  const provider={async complete(){throw new Error('private upstream detail');}},t=setup({provider});
  await t.call('/jobs','POST',{id:t.id,question:'A sufficiently long question?'});
  const response=await t.call(`/jobs/${t.id}/step`,'POST',null,{'X-Scout-Version':'0'});
  assert.equal(response.data.status,'failed');assert.equal(JSON.stringify(response).includes('private upstream'),false);
  assert.equal(t.db.sql.prepare('SELECT amount FROM scout_usage').get().amount,50000);
});
test('disabled funding and budget exhaustion cause no model calls',async()=>{
  const a=setup({env:{SCOUT_DAILY_LIMIT_USD:'0'}});assert.equal((await a.call('/config')).data.available,false);
  assert.equal((await a.call('/jobs','POST',{id:a.id,question:'A sufficiently long question?'})).status,503);
  const b=setup({env:{SCOUT_DAILY_LIMIT_USD:'0.01'}});await b.call('/jobs','POST',{id:b.id,question:'A sufficiently long question?'});
  assert.equal((await b.call(`/jobs/${b.id}/step`,'POST',null,{'X-Scout-Version':'0'})).data.status,'failed');assert.equal(b.provider.calls.length,0);
});
test('expired lease fails closed and expired report is inaccessible',async()=>{
  let now=Date.now();const {call,id,db,provider}=setup({clock:()=>now});await call('/jobs','POST',{id,question:'A sufficiently long question?'});
  db.sql.prepare('UPDATE scout_jobs SET lease=?,lease_until=? WHERE id=?').run('lost',now-1,id);
  assert.equal((await call(`/jobs/${id}/step`,'POST',null,{'X-Scout-Version':'0'})).status,409);
  assert.equal((await call(`/jobs/${id}`)).data.status,'failed');assert.equal(provider.calls.length,0);
  now+=86400001;assert.equal((await call(`/jobs/${id}`)).status,404);
});
test('deleting a report cannot be undone by an in-flight completion',async()=>{
  const db=database(),s=new Store(db),hashed=await hash(token),id=crypto.randomUUID();
  const row=await s.create(id,hashed,'ip',initialState('A sufficiently long question?'));const lease=await s.acquire(row);
  await s.cancel(id,hashed);await s.finish(row,lease,row.state,'complete');
  const final=await s.get(id,hashed);assert.equal(final.status,'deleted');assert.deepEqual(final.state,{});
});
test('rate limit survives deletion and uses New York calendar days',async()=>{
  const {call,id}=setup();await call('/jobs','POST',{id,question:'A sufficiently long question?'});await call(`/jobs/${id}`,'DELETE');
  for(let i=0;i<2;i++)assert.equal((await call('/jobs','POST',{id:crypto.randomUUID(),question:'A sufficiently long question?'})).status,201);
  assert.equal((await call('/jobs','POST',{id:crypto.randomUUID(),question:'A sufficiently long question?'})).status,429);
  assert.equal(dayKey(Date.parse('2026-11-27T03:00:00Z')),'2026-11-26');
});
test('quote validation rejects fabricated evidence and missing verdicts',async()=>{
  const src=await fixtureSource({url:'https://example.com'},'S1'),claims=[{id:'C1',claim:'Optional'}];
  const raw=[{claim_id:'C1',verdict:'supported',reason:'It says so.',evidence:[{passage_id:'S1:P1',quote:'This sentence was never written in the source.'}]}];
  assert.equal(validateVerdicts(claims,raw,[src])[0].verdict,'insufficient');
  raw[0].evidence[0].passage_id='S999:P1';assert.equal(validateVerdicts(claims,raw,[src])[0].verdict,'insufficient');
  assert.equal(validateVerdicts(claims,[],[src])[0].verdict,'insufficient');
});
test('public URL validation and redirect validation block private network targets',async()=>{
  for(const url of ['http://example.com','https://localhost','https://localhost.','https://foo.local.','https://127.0.0.1','https://2130706433','https://[::1]','https://secret@a.com','https://foo.local','https://x.127.0.0.1.nip.io'])assert.throws(()=>publicURL(url));
  let calls=0;await assert.rejects(readSource({url:'https://example.com'},'S1','test',async()=>{calls++;return new Response(null,{status:302,headers:{location:'http://169.254.169.254'}});}));assert.equal(calls,1);
});
test('provider uses constrained tools and rejects invented search URLs',async()=>{
  let body;const p=new OpenAIProvider('private-test-key',async(_,opts)=>{body=JSON.parse(opts.body);return Response.json({status:'completed',usage:{input_tokens:100,output_tokens:100},output:[{type:'web_search_call',status:'completed',action:{type:'search',query:'test',sources:[{url:'https://example.com/real'}]}},{type:'message',content:[{type:'output_text',text:JSON.stringify({selected_urls:['https://example.com/invented']})}]}]});});
  const result=await p.complete('search','search',{query:'test'});
  assert.deepEqual(result.data.sources.map(s=>s.url),['https://example.com/real']);
  assert.equal(result.data.selection.fallback,1);assert.equal(body.max_tool_calls,1);assert.equal(body.store,false);assert.equal(body.tools.length,1);
});
test('cross-origin calls and malformed input are rejected',async()=>{
  const {call}=setup();assert.equal((await call('/config','GET',null,{Origin:'https://evil.com'})).status,403);
  assert.equal((await call('/jobs','POST',{id:crypto.randomUUID(),question:'short'})).status,400);
});
test('provider invokes the platform fetch without binding its own instance',async()=>{
  let receiver;
  const request=async function(){receiver=this;return Response.json({status:'completed',usage:{input_tokens:100,output_tokens:100},output:[{type:'message',content:[{type:'output_text',text:'{"subquestions":[],"query":"test"}'}]}]});};
  const p=new OpenAIProvider('fixture',request);await p.complete('plan','plan',{question:'test'});assert.equal(receiver,undefined);
});
test('provider uses Workers-compatible manual redirects without forwarding credentials',async()=>{
  let calls=0;const p=new OpenAIProvider('fixture-key',async(url,opts)=>{calls++;assert.equal(url,'https://api.openai.com/v1/responses');assert.equal(opts.redirect,'manual');return new Response(null,{status:302,headers:{location:'https://other.example.com/'}});});
  await assert.rejects(p.complete('plan','plan',{question:'test'}),/could not complete/);assert.equal(calls,1);
});
test('search accepts completed events without inventing missing query metadata',async()=>{
  const events=[{type:'web_search_call',status:'completed',action:{type:'search',sources:[{url:'https://example.com/real'}]}},{type:'web_search_call',status:'incomplete',action:{type:'search',query:'never executed',sources:[{url:'https://example.com/unexecuted'}]}}];
  const p=new OpenAIProvider('fixture',async()=>Response.json({status:'completed',usage:{input_tokens:100,output_tokens:100},output:[...events,{type:'message',content:[{type:'output_text',text:'{"selected_urls":["https://example.com/real","https://example.com/unexecuted"]}'}]}]}));
  const result=await p.complete('search','search',{query:'requested query'});
  assert.equal(result.usage.search_calls,1);assert.deepEqual(result.data.queries,[]);assert.equal(result.data.sources.length,1);
});
test('search accounts for two completed search events, rejecting a third',async()=>{
  const events=[1,2].map(n=>({type:'web_search_call',status:'completed',action:{type:'search',query:'query '+n,sources:[{url:'https://example.com/real'}]}}));
  const p=new OpenAIProvider('fixture',async()=>Response.json({status:'completed',usage:{input_tokens:100,output_tokens:100},output:[...events,{type:'message',content:[{type:'output_text',text:'{"selected_urls":["https://example.com/real"]}'}]}]}));
  assert.equal((await p.complete('search','search',{query:'requested'})).usage.search_calls,2);
  events.push(events[0]);await assert.rejects(p.complete('search','search',{query:'requested'}),/bounded search/);
});
