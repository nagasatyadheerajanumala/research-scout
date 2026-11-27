import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const code=readFileSync(new URL('../public/app.js',import.meta.url),'utf8');
async function loadUI(respond,initialSession=null){
  const elements=new Map(),storage=new Map(initialSession?[['research-scout-session-v1',JSON.stringify(initialSession)]]:[]);
  const element=id=>{if(!elements.has(id))elements.set(id,{hidden:true,value:'',listeners:{},textContent:'',classList:{toggle(){}},addEventListener(type,fn){this.listeners[type]=fn;},dispatchEvent(e){this.listeners[e.type]?.(e);},focus(){},append(){},replaceChildren(){}});return elements.get(id);};
  const sandbox={document:{getElementById:element,querySelectorAll:()=>[],createElement:()=>element('created')},sessionStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},fetch:respond,crypto,URL,Blob,AbortSignal,Event,setTimeout,clearTimeout,location:{origin:'https://dheerajanumala.com'}};
  vm.runInNewContext(code,sandbox);await new Promise(setImmediate);
  return {element,storage};
}
test('a rejected start does not leave a phantom session to restore as 404',async()=>{
  const ui=await loadUI(async(url)=>url.endsWith('/config')?Response.json({available:true}):Response.json({error:'This network has reached its daily research limit.'},{status:429}));
  ui.element('question').value='When should a startup use hybrid search?';
  await ui.element('question-form').listeners.submit({preventDefault(){}});
  assert.equal(ui.storage.size,0);assert.equal(ui.element('progress-section').hidden,true);
  assert.equal(ui.element('service-notice').textContent,'This network has reached its daily research limit.');
});
test('missing saved sessions retain the question and offer a clean new start',async()=>{
  const ui=await loadUI(async(url)=>url.endsWith('/config')?Response.json({available:true}):Response.json({error:'This research session was not found or has expired.'},{status:404}),{id:crypto.randomUUID(),token:'a'.repeat(64),question:'When should a startup use hybrid search?'});
  assert.equal(ui.storage.size,0);assert.equal(ui.element('question').value,'When should a startup use hybrid search?');
  assert.match(ui.element('service-notice').textContent,/start a new investigation/);
  assert.equal(ui.element('start').disabled,false);
});
test('a transient read failure does not discard access to an existing session',async()=>{
  const ui=await loadUI(async(url)=>url.endsWith('/config')?Response.json({available:true}):Response.json({error:'Temporary service issue.'},{status:503}),{id:crypto.randomUUID(),token:'a'.repeat(64),question:'When should a startup use hybrid search?'});
  assert.equal(ui.storage.size,1);assert.equal(ui.element('resume').hidden,false);
});
