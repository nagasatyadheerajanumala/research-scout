import {createServer} from 'node:http';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {makeHandler} from './server/handler.mjs';
import {database,fixtureProvider,fixtureSource} from './tests/helpers.mjs';
const db=database(),handler=makeHandler({provider:fixtureProvider(),sourceReader:fixtureSource});
const env={SCOUT_DB:db,OPENAI_API_KEY:'local-fixture-only',SCOUT_DAILY_LIMIT_USD:'5',SCOUT_LOCAL_TEST:'1'};
const port=Number(process.env.PORT||4173);
createServer(async(req,res)=>{try{
  const url=new URL(req.url,`http://127.0.0.1:${port}`);
  if(url.pathname.startsWith('/api/')){const chunks=[];for await(const c of req)chunks.push(c);const method=req.method;
    const response=await handler({env,request:new Request(url,{method,headers:req.headers,body:['GET','HEAD'].includes(method)?undefined:Buffer.concat(chunks)})});
    res.writeHead(response.status,Object.fromEntries(response.headers));res.end(Buffer.from(await response.arrayBuffer()));return;}
  const name=url.pathname.endsWith('app.js')?'app.js':url.pathname.endsWith('app.css')?'app.css':'index.html';
  let data=await readFile(new URL('./public/'+name,import.meta.url));
  if(name==='index.html')data=Buffer.from(data.toString().replace('Live research beta','Local fixture preview').replace('<body>','<body><p class="notice">LOCAL TEST FIXTURES — no live search or model calls.</p>'));
  res.writeHead(200,{'Content-Type':name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':'text/html'});res.end(data);
}catch{res.writeHead(500);res.end('Local preview error');}}).listen(port,'127.0.0.1',()=>console.log(`Local fixture preview: http://127.0.0.1:${port}/research-scout/app/`));
