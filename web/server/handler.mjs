import {ScoutError,hash,text,RESERVE,MODEL,limitedBody} from './common.mjs';
import {Store,dayKey} from './store.mjs';
import {initialState,advance,publicReport} from './agent.mjs';
import {OpenAIProvider} from './provider.mjs';

const PREFIX='/api/research-scout';
const headers={'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'};
const json=(data,status=200)=>new Response(JSON.stringify(data),{status,headers});
const allowedHosts=new Set(['dheerajanumala.com','www.dheerajanumala.com','dheeraj-portfolio-78o.pages.dev']);
function view(row) {
  return {id:row.id,status:row.status,version:row.version,busy:!!row.lease,expires_at:new Date(row.expires_at).toISOString(),report:row.status==='deleted'?null:publicReport(row.state)};
}
export function makeHandler({provider,sourceReader,clock}={}) {
  return async ({request,env})=>{
    try {
      const u=new URL(request.url), origin=request.headers.get('origin');
      if(!allowedHosts.has(u.hostname) && !(env.SCOUT_LOCAL_TEST==='1' && ['localhost','127.0.0.1'].includes(u.hostname)))throw new ScoutError('Research runs are available on the main website.',403,'origin');
      if(origin && origin!==u.origin)throw new ScoutError('This request must come from the same website.',403,'origin');
      if(!['GET','POST','DELETE'].includes(request.method))throw new ScoutError('Method not allowed.',405,'method');
      const cap=Math.floor(Number(env.SCOUT_DAILY_LIMIT_USD||0)*1e6);
      const configured=!!env.SCOUT_DB && !!env.OPENAI_API_KEY && Number.isSafeInteger(cap) && cap>0 && cap<=100000000;
      if(u.pathname===`${PREFIX}/config` && request.method==='GET')return json({available:configured,model:MODEL,max_question_length:800,retention_hours:24,daily_network_limit:3});
      if(!env.SCOUT_DB)throw new ScoutError('Research is not configured yet. Please check back soon.',503,'not_configured');
      const store=new Store(env.SCOUT_DB,clock);
      const token=request.headers.get('X-Scout-Token');
      if(!/^[a-f0-9]{64}$/.test(token||''))throw new ScoutError('A valid research session is required.',401,'session');
      const tokenHash=await hash(token);
      const match=u.pathname.match(/^\/api\/research-scout\/jobs\/([a-f0-9-]{36})(\/step)?$/);
      if(u.pathname===`${PREFIX}/jobs` && request.method==='POST') {
        if(!configured)throw new ScoutError('Research is temporarily unavailable. Please check back soon.',503,'not_configured');
        if(!request.headers.get('content-type')?.startsWith('application/json'))throw new ScoutError('Expected JSON.',415);
        let body;try{body=JSON.parse(await limitedBody(request,4000));}catch{throw new ScoutError('Invalid request body.');}
        if(!/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(body.id||''))throw new ScoutError('Invalid research ID.');
        const question=text(body.question,'research question',800);
        if(question.length<12)throw new ScoutError('Please ask a question with at least 12 characters.');
        const ip=request.headers.get('CF-Connecting-IP') || (env.SCOUT_LOCAL_TEST==='1'?'local-test':null);
        if(!ip)throw new ScoutError('The network could not be verified.',403,'network');
        const ipHash=await hash(`${env.OPENAI_API_KEY}:${dayKey((clock||Date.now)())}:${ip}`);
        return json(view(await store.create(body.id,tokenHash,ipHash,initialState(question))),201);
      }
      if(!match)throw new ScoutError('Not found.',404,'not_found');
      const row=await store.get(match[1],tokenHash);
      if(request.method==='DELETE' && !match[2]) {await store.cancel(row.id,tokenHash);return json({deleted:true});}
      if(request.method==='GET' && !match[2])return json(view(row));
      if(request.method!=='POST' || !match[2])throw new ScoutError('Method not allowed.',405,'method');
      if(row.status!=='running')return json(view(row));
      if(!configured)throw new ScoutError('Research is temporarily unavailable.',503,'not_configured');
      const expected=Number(request.headers.get('X-Scout-Version'));
      if(!Number.isInteger(expected) || expected!==row.version) return json(view(row),409);
      const lease=await store.acquire(row);
      if(!lease)return json(view(await store.get(row.id,tokenHash)),202);
      const state=structuredClone(row.state);
      try {
        await advance(state,async(stage,instructions,data)=>{
          const reserved=stage==='search'?RESERVE.search:RESERVE.model,id=`${row.id}:${row.version}`;
          await store.reserve(id,reserved,cap);
          const result=await (provider||new OpenAIProvider(env.OPENAI_API_KEY)).complete(stage,instructions,data);
          // Search content may be accounted separately by the provider. Keep its
          // full bounded allowance rather than refunding based on token usage alone.
          await store.settle(id,stage==='search'?Math.max(result.cost,reserved):result.cost,reserved);
          return result;
        },sourceReader);
        await store.finish(row,lease,state,state.stage==='done'?'complete':'running');
      } catch(e) {
        // Preserve only the previous committed state on a malformed/interrupted paid step.
        row.state.errors.push({stage:row.state.stage,message:e instanceof ScoutError?e.message:'This research step could not finish. It was not retried.',...(e.diagnostics?{diagnostics:e.diagnostics}:{})});
        await store.finish(row,lease,row.state,'failed');
      }
      return json(view(await store.get(row.id,tokenHash)));
    } catch(e) {return json({error:e instanceof ScoutError?e.message:'The research service is temporarily unavailable.',code:e instanceof ScoutError?e.code:'internal'},e instanceof ScoutError?e.status:503);}
  };
}
export const onRequest=makeHandler();
