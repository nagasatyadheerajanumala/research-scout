const $=id=>document.getElementById(id), API='/api/research-scout', STORAGE='research-scout-session-v1';
let session=null,current=null,busy=false,available=false,generation=0;
const stageLabels={plan:'Breaking the question into a research plan.',search:'Searching for original sources.',read:'Reading source documents and selecting relevant passages.',draft:'Drafting claims from the evidence.',verify:'Checking each claim against the source text.',reflect:'Looking for gaps, exceptions, and counterevidence.',done:'The research trail is ready.'};
const node=(tag,content,cls)=>{const e=document.createElement(tag);if(content!==undefined)e.textContent=content;if(cls)e.className=cls;return e;};
function link(href,label){const a=node('a',label);const u=new URL(href,location.origin);if(!['http:','https:'].includes(u.protocol))return node('span',label);a.href=u.href;a.rel='noopener noreferrer';a.target='_blank';return a;}
function notice(message){$('service-notice').textContent=message;$('service-notice').hidden=!message;}
function saveSession(){try{if(session)sessionStorage.setItem(STORAGE,JSON.stringify(session));else sessionStorage.removeItem(STORAGE);}catch{notice('Session storage is unavailable. Keep this tab open; refreshing will lose access to this report.');}}
async function request(path,method='GET',body,version){
  const headers={'Content-Type':'application/json'};
  if(session)headers['X-Scout-Token']=session.token;
  if(version!==undefined)headers['X-Scout-Version']=String(version);
  const response=await fetch(API+path,{method,headers,body:body?JSON.stringify(body):undefined,cache:'no-store',signal:AbortSignal.timeout(105000)});
  const data=await response.json();
  if(!response.ok && !(response.status===409 && data.id)){const error=new Error(data.error||'Research is temporarily unavailable.');error.status=response.status;throw error;}
  return data;
}
function setBusy(value){busy=value;$('start').disabled=value||!available;$('question').disabled=value;document.querySelectorAll('[data-question]').forEach(b=>b.disabled=value);}
function render(data){
  current=data;const r=data.report;if(!r)return;
  $('progress-section').hidden=false;
  const running=data.status==='running',done=data.status==='complete';
  $('progress-heading').textContent=done?'An answer you can inspect.':running?'Building a source trail.':'The investigation stopped early.';
  $('progress-status').textContent=running?`Round ${r.round} of 2 · ${stageLabels[r.stage]||'Working…'}`:done?'Search, follow-up, and claim checks are complete.':'Available findings are preserved below. Review the limits encountered.';
  $('running-note').hidden=!running;$('resume').hidden=true;$('delete').textContent=running?'Stop & delete':'Delete this session';
  const first={plan:4,search:12,read:24,draft:33,verify:41,reflect:48},second={search:57,read:68,draft:80,verify:91,done:100};
  $('progress').value=done?100:(r.round===1?first[r.stage]:second[r.stage])||0;
  const active=done?'report':r.round===2||r.stage==='reflect'?'followup':r.stage==='plan'?'plan':['draft','verify'].includes(r.stage)?'verify':'search';
  for(const id of ['plan','search','verify','followup','report'])$('step-'+id).classList.toggle('active',id===active);
  $('report-section').hidden=running||(!r.claims.length&&!r.sources.length&&!r.errors.length);
  if(running)return;
  $('report-heading').textContent=r.question;$('report-label').textContent=done?'Completed investigation':r.sources.length||r.claims.length?'Partial report':'No findings yet';
  $('report-meta').textContent=`${new Date(r.created_at).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})} · Access expires ${new Date(data.expires_at).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}`;
  $('stats').replaceChildren();
  for(const [value,label] of [[r.sources.length,'sources read'],[r.claims.filter(c=>c.verdict==='supported').length,'claims supported'],[r.searches.length,'search rounds']]){const d=node('div',undefined,'stat');d.append(node('strong',value),node('span',label));$('stats').append(d);}
  renderClaims();$('gaps').replaceChildren(...r.gaps.map(g=>node('li',g)));$('gaps-panel').hidden=!r.gaps.length;
  $('errors').replaceChildren(...r.errors.map(e=>node('li',e.message+(e.url?' — '+new URL(e.url).hostname:''))));$('errors-panel').hidden=!r.errors.length;
  $('sources').replaceChildren(...r.sources.map(s=>{const d=node('div',undefined,'source');d.id='source-'+s.id;d.append(node('span',s.id,'source-id'),link(s.url,s.title),node('small',new URL(s.url).hostname),node('small',s.published?'Published '+new Date(s.published).toLocaleDateString():'Publication date unavailable'));return d;}));
  $('search-trail').replaceChildren(...r.searches.map(s=>node('li',`Round ${s.round}: ${s.executed_queries?.length?s.executed_queries.join(' · '):'Exact query not returned by provider. Requested: '+s.query}`)));
  $('report-limits').textContent=r.limitation;
}
function renderClaims(){
  const r=current.report,filter=$('claim-filter').value;
  const claims=r.claims.filter(c=>filter==='all'||(c.verdict||'insufficient')===filter);
  $('claims').replaceChildren(...claims.map(c=>{
    const d=node('article',undefined,'claim'),verdict=c.verdict||'pending';
    d.append(node('span',{supported:'Supported',contradicted:'Contradicted',insufficient:'Not verified',pending:'Not yet checked'}[verdict],'badge '+verdict),node('h4',c.claim),node('p',c.reason||'Research stopped before this claim could be checked.','reason'));
    const cites=node('div',undefined,'citations'),seen=new Set();
    for(const e of c.evidence||[]){if(e.quote)d.append(node('blockquote','“'+e.quote+'”'));if(!seen.has(e.source_id)){seen.add(e.source_id);const s=r.sources.find(s=>s.id===e.source_id);if(s)cites.append(link(s.url,'Source '+s.id+' ↗'));}}
    d.append(cites);return d;
  }));
  if(!claims.length)$('claims').append(node('p','No claims in this category.','small'));
}
async function run(){
  const mine=++generation;setBusy(true);$('resume').hidden=true;notice('');
  try{
    if(!current){
      try{current=await request('/jobs','POST',{id:session.id,question:session.question});render(current);}
      catch(e){
        // A rejected start never created a resumable report. Don't persist a
        // phantom session that turns the real error into a 404 after refresh.
        if(e.status && e.status<500){session=null;saveSession();$('progress-section').hidden=true;}
        throw e;
      }
    }
    while(current.status==='running'&&generation===mine){
      const result=await request(`/jobs/${session.id}/step`,'POST',undefined,current.version);
      if(generation!==mine)return;render(result);
      if(result.status==='running')await new Promise(r=>setTimeout(r,result.busy?2200:250));
    }
    if(generation===mine&&current.status!=='running'){$('report-heading').focus({preventScroll:true});}
  }catch(e){if(generation===mine){notice(e.name==='TimeoutError'?'The connection timed out. Resume to check the saved step; it will not be submitted twice.':e.message);$('resume').hidden=!session;}}
  finally{if(generation===mine)setBusy(false);}
}
$('question').addEventListener('input',()=>$('char-count').textContent=$('question').value.length+' / 800');
document.querySelectorAll('[data-question]').forEach(b=>b.addEventListener('click',()=>{$('question').value=b.dataset.question;$('question').dispatchEvent(new Event('input'));$('question').focus();}));
$('question-form').addEventListener('submit',async e=>{
  e.preventDefault();if(busy||!available)return;
  if(session&&current){notice('Delete this session or choose “Ask another question” before starting a new investigation.');return;}
  const bytes=crypto.getRandomValues(new Uint8Array(32));
  session={id:crypto.randomUUID(),token:[...bytes].map(b=>b.toString(16).padStart(2,'0')).join(''),question:$('question').value.trim()};saveSession();current=null;
  $('progress-section').hidden=false;$('progress-heading').focus();await run();
});
$('resume').addEventListener('click',async()=>{
  try{if(session){try{render(await request(`/jobs/${session.id}`));}catch(e){if(e.status!==404)throw e;current=null;}await run();}}catch(e){notice(e.message);}
});
async function clearSession(){
  generation++;setBusy(true);
  try{if(session){try{await request(`/jobs/${session.id}`,'DELETE');}catch(e){if(e.status!==404)throw e;}}session=null;current=null;saveSession();$('report-section').hidden=true;$('progress-section').hidden=true;notice('');$('question').disabled=false;$('question').focus();}
  catch(e){notice(e.message);}finally{setBusy(false);}
}
$('delete').addEventListener('click',clearSession);$('new-research').addEventListener('click',clearSession);$('claim-filter').addEventListener('change',renderClaims);
const escapeHTML=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function markdown(r){return `# ${r.question}\n\nResearch Scout · ${current.status==='complete'?'Complete':'Partial'} · ${r.created_at}\n\n`+r.claims.map(c=>`## ${c.verdict||'Not checked'}: ${c.claim}\n\n${c.reason||'Not checked.'}\n\n`+(c.evidence||[]).map(e=>(e.quote?`> ${e.quote}\n\n`:'')+`Source: ${e.source_id}\n`).join('')).join('\n')+`\n## Open questions\n\n${r.gaps.map(g=>'- '+g).join('\n')}\n\n## Sources\n\n${r.sources.map(s=>`${s.id}: ${s.title}\n${s.url}\nPublished: ${s.published||'Unknown'}\n`).join('\n')}\n## Search trail\n\n${r.searches.map(s=>`Round ${s.round}: ${(s.executed_queries||[s.query]).join(' · ')}`).join('\n')}\n\n## Limits\n\n${r.limitation}\n${r.errors.map(e=>e.message).join('\n')}`;}
function download(kind){const r=current.report;let content,mime;
  if(kind==='json'){content=JSON.stringify({status:current.status,...r},null,2);mime='application/json';}
  else if(kind==='md'){content=markdown(r);mime='text/markdown';}
  else{content=`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Research Scout report</title><style>body{max-width:850px;margin:40px auto;padding:0 24px;background:#f8f5ef;color:#292f29;font:16px/1.75 system-ui}pre{white-space:pre-wrap;font:inherit;overflow-wrap:anywhere}a{color:#42604d}</style><h1>Research Scout</h1><pre>${escapeHTML(markdown(r))}</pre><h2>Open the sources</h2><ul>${r.sources.map(s=>`<li><a href="${escapeHTML(s.url)}" rel="noreferrer">${escapeHTML(s.id+': '+s.title)}</a></li>`).join('')}</ul></html>`;mime='text/html';}
  const url=URL.createObjectURL(new Blob([content],{type:mime})),a=node('a');a.href=url;a.download=`research-scout-${r.created_at.slice(0,10)}.${kind}`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
for(const kind of ['html','md','json'])$('download-'+kind).addEventListener('click',()=>download(kind));
async function init(){
  try{const cfg=await request('/config');available=cfg.available;$('availability').textContent=available?'Ready to investigate':'Temporarily unavailable';if(!available)notice('Live research is being configured or has been paused. You can explore the saved example on the project page.');}
  catch{notice('The research service could not be reached. Please try again later.');$('availability').textContent='Unavailable';}
  try{session=JSON.parse(sessionStorage.getItem(STORAGE));}catch{}
  if(session){
    $('question').value=session.question;$('question').dispatchEvent(new Event('input'));
    try{render(await request(`/jobs/${session.id}`));if(current.status==='running')await run();else if(current.status==='deleted'){session=null;current=null;saveSession();}}
    catch(e){
      if(e.status===404){session=null;current=null;saveSession();notice('Your previous session is no longer available. Your question is still here—start a new investigation below.');}
      else{notice(e.message);$('progress-section').hidden=false;$('resume').hidden=false;}
    }
  }
  setBusy(false);
}
init();
