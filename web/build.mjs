import {build} from 'esbuild';
import {mkdir,readFile,writeFile,copyFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {execFileSync} from 'node:child_process';
const root=dirname(fileURLToPath(import.meta.url)),out=resolve(process.argv[2]||resolve(root,'build'));
const ui=resolve(out,'dist/research-scout/app'),server=resolve(out,'functions/api/research-scout');
await mkdir(ui,{recursive:true});await mkdir(server,{recursive:true});
await build({entryPoints:[resolve(root,'server/handler.mjs')],outfile:resolve(server,'[[path]].js'),bundle:true,format:'esm',platform:'browser',target:'es2022',legalComments:'none'});
let html=await readFile(resolve(root,'public/index.html'),'utf8');
for(const name of ['app.js','app.css']){const data=await readFile(resolve(root,'public',name));const version=createHash('sha256').update(data).digest('hex').slice(0,12);await writeFile(resolve(ui,name),data);html=html.replace('./'+name,'./'+name+'?v='+version);}
await writeFile(resolve(ui,'index.html'),html);
const sourceRevision=execFileSync('git',['rev-parse','HEAD'],{cwd:root,encoding:'utf8'}).trim();
const bundleHash=createHash('sha256').update(await readFile(resolve(server,'[[path]].js'))).digest('hex');
await writeFile(resolve(out,'research-scout-web.json'),JSON.stringify({repository:'https://github.com/nagasatyadheerajanumala/research-scout',source_revision:sourceRevision,bundle_sha256:bundleHash},null,2)+'\n');
console.log('Research Scout web bundle: '+out);
