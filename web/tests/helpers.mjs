import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
export function database(path=':memory:') {
  const sql=new DatabaseSync(path);sql.exec(readFileSync(new URL('../schema.sql',import.meta.url),'utf8'));
  return {sql,prepare(query){return {bind(...args){return {async first(){return sql.prepare(query).get(...args)||null;},async all(){return {results:sql.prepare(query).all(...args)};},async run(){const r=sql.prepare(query).run(...args);return {meta:{changes:Number(r.changes)}};}};}};}};
}
export const sourceText='The protocol permits optional output schemas for tools. Clients should validate structured output when a schema is provided. Tool execution errors appear in results and use the isError flag.';
export function fixtureProvider() {
  const calls=[];
  return {calls,async complete(stage,instructions,data){
    calls.push({stage,data});let result;
    if(stage==='plan')result={subquestions:['Is a schema mandatory?','How are errors represented?'],query:'MCP output schema requirements'};
    if(stage==='search')result={sources:[{url:`https://example.com/${calls.length}`,title:'Fixture protocol document'}],queries:[data.query]};
    if(stage==='draft')result={claims:[{claim:'Output schemas are optional.',passage_ids:[data.sources[0].passages[0].id]}],gaps:['No additional protocol versions were checked.']};
    if(stage==='verify')result={verdicts:[{claim_id:'C1',verdict:'supported',reason:'The passage explicitly says schemas are optional.',evidence:[{passage_id:data.sources[0].passages[0].id,quote:'The protocol permits optional output schemas for tools.'}]}]};
    if(stage==='reflect')result={query:'MCP optional schemas errors exceptions',gaps:['Check error handling exceptions.']};
    return {data:result,usage:{input_tokens:100,output_tokens:100,search_calls:stage==='search'?1:0},cost:stage==='search'?10525:525};
  }};
}
export async function fixtureSource(s,id) {
  return {...s,id,published:null,retrieved_url:s.url,retrieved_at:new Date().toISOString(),text_sha256:'fixture',passages:[{id:`${id}:P1`,text:sourceText,start:0,end:sourceText.length}]};
}
