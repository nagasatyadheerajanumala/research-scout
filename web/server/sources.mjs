import {ScoutError, publicURL, limitedBody, normalized, hash} from './common.mjs';

function entities(value) {
  return value.replace(/&#(x[0-9a-f]+|[0-9]+);/gi,(_,v)=>{const n=v[0].toLowerCase()==='x'?parseInt(v.slice(1),16):Number(v);return n>0&&n<=0x10ffff?String.fromCodePoint(n):' ';})
    .replace(/&(amp|lt|gt|quot|apos|nbsp);/g,(_,v)=>({amp:'&',lt:'<',gt:'>',quot:'"',apos:"'",nbsp:' '})[v]);
}
export function extractHTML(html) {
  const title=entities(html.match(/<title\b[^>]*>([\s\S]*?)<\/title>/i)?.[1] || 'Source document');
  const dates=[...html.matchAll(/<meta\b[^>]*(?:property|name)=["'](?:article:published_time|datePublished)["'][^>]*content=["']([^"']+)["']/gi)].map(m=>m[1]);
  let published=null;
  if (dates.length && dates.every(x=>x===dates[0]) && Number.isFinite(Date.parse(dates[0]))) published=new Date(dates[0]).toISOString();
  const body=html.replace(/<!--[^]*?-->/g,' ').replace(/<(script|style|noscript|nav|footer|header|svg)\b[^>]*>[^]*?<\/\1\s*>/gi,' ').replace(/<[^>]*>/g,' ');
  return {title:normalized(title).slice(0,300),text:normalized(entities(body)),published};
}
export function selectPassages(body, question, sourceId) {
  const terms=[...new Set(question.toLowerCase().match(/[a-z0-9_]{3,}/g) || [])];
  const chunks=[];
  for(let start=0;start<body.length;) {
    let end=Math.min(start+1000,body.length);
    if(end<body.length) {const space=body.lastIndexOf(' ',end);if(space>start+600)end=space;}
    const content=body.slice(start,end);
    chunks.push({id:`${sourceId}:P${chunks.length+1}`,start,end,text:content,score:terms.filter(t=>content.toLowerCase().includes(t)).length});
    if(end===body.length)break;
    const next=body.indexOf(' ',Math.max(start+1,end-120));start=next<0?end:next+1;
  }
  return chunks.sort((a,b)=>b.score-a.score).slice(0,2).sort((a,b)=>a.start-b.start).map(({score,...p})=>p);
}
export async function readSource(source, id, question, request=fetch) {
  const original=publicURL(source.url);let url=original;
  const github=new URL(original);
  if(github.hostname==='github.com' && /^\/[^/]+\/[^/]+\/blob\//.test(github.pathname)) url='https://raw.githubusercontent.com'+github.pathname.replace('/blob/','/');
  const signal=AbortSignal.timeout(18000);let response;
  for(let hop=0;hop<4;hop++) {
    publicURL(url);
    response=await request(url,{redirect:'manual',signal,headers:{Accept:'text/html, text/plain;q=0.9','User-Agent':'ResearchScout/0.3 (public research)'}});
    if([301,302,303,307,308].includes(response.status)) {
      const location=response.headers.get('location');await response.body?.cancel();
      if(!location)throw new ScoutError('The source returned an empty redirect.');
      url=publicURL(new URL(location,url).href);response=null;continue;
    }
    break;
  }
  if(!response?.ok)throw new ScoutError('The source could not be read.');
  const mime=response.headers.get('content-type') || '';
  if(!/text\/(html|plain|markdown)|application\/(json|xhtml\+xml)/i.test(mime))throw new ScoutError('This demo reads HTML and text documents; this source uses another format.');
  const raw=await limitedBody(response);
  const parsed=/html/i.test(mime)?extractHTML(raw):{title:source.title,text:normalized(raw),published:null};
  if(parsed.text.length<80 || parsed.text.length>500000)throw new ScoutError('The source did not contain usable bounded text.');
  if(parsed.published && Date.parse(parsed.published)>Date.now())throw new ScoutError('The source has a future publication date.');
  return {id,url:original,retrieved_url:url,title:String(parsed.title && parsed.title!=='Source document'?parsed.title:source.title||new URL(original).hostname).slice(0,300),published:parsed.published,
    text_sha256:await hash(parsed.text),passages:selectPassages(parsed.text,question,id),retrieved_at:new Date().toISOString()};
}
