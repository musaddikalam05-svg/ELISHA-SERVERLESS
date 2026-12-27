import assert from 'node:assert/strict';
import {registerHooks} from 'node:module';
import {pathToFileURL} from 'node:url';
import {readFileSync} from 'node:fs';
const owner=8949872235,store=new Map(),queue=[],sent=[];
let failSend=false,failAi=false,malformed=false,library=[];
const kv={
 async get(k){return structuredClone(store.get(k) ?? null)},
 async set(k,v){assert(Buffer.byteLength(JSON.stringify(v))<=65536);store.set(k,structuredClone(v));},
 async delete(k){store.delete(k)},
 async add(k,v){if(store.has(k))return false;store.set(k,v);return true;}
};
const api=new Proxy({},{get:(_,m)=>async p=>{if(m==='sendDocument'&&failSend)throw Error('document refused');sent.push({m,p});return {message_id:sent.length};}});
const sdk={kv,api,db:{async all(){return library}},tasks:{async enqueue(name,input){assert.equal(name,'study_pdf_tick');queue.push(input);}},InputFile:class{constructor(bytes,name){this.bytes=bytes;this.name=name}}};
let serial=0;
const ai={async askElishaAi({prompt}){
 if(failAi)return null;
 if(malformed)return {text:'bad JSON'};
 if(prompt.includes('"questions"')){
  const n=Number(prompt.match(/Generate (\d+)/)[1]);
  return {text:JSON.stringify({questions:Array.from({length:n},()=>({question:'Question '+(++serial),options:['A','B','C','D'],answer:'A',explanation:'Worked answer '+serial,trap:'Avoid sign errors',round:'R2'}))})};
 }
 return {text:JSON.stringify({heading:'Core rules',lines:['Energy E = mc^2','Velocity v = displacement / time','For constant speed, distance = speed x time']})};
}};
globalThis.mock={sdk,ai,config:{async isOwner(id){return id===owner},escapeHtml:s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;'),async getEnv(k,d){return d}}};
registerHooks({resolve(s,c,n){
 if(s==='sdk')return {url:'data:text/javascript,export const {kv,api,db,tasks,InputFile}=globalThis.mock.sdk',shortCircuit:true};
 if(c.parentURL?.endsWith('/study_pdf.js') && /ai_client|config/.test(s))return {url:'data:text/javascript,'+encodeURIComponent(s.includes('ai_client')?'export const {askElishaAi}=globalThis.mock.ai':'export const {isOwner,escapeHtml,getEnv}=globalThis.mock.config'),shortCircuit:true};
 return n(s,c);
}});
const mod=await import(pathToFileURL(process.cwd()+'/tgcloud/lib/study_pdf.js'));
const msg={from:{id:owner},chat:{id:-99},message_thread_id:7};
const drain=async()=>{let i=0;while(queue.length){assert(++i<210);await mod.studyPdfTick(queue.shift());}};
const run=async(kind,arg)=>{await mod.startStudyPdf(msg,kind,arg);const id=queue.at(-1).id;await drain();return {id,result:await mod.studyPdfResult(owner,id)};};
assert.equal(await mod.startStudyPdf({...msg,from:{id:42}},'questions','5 Waves'),true);
assert.equal(queue.length,0);
await mod.startStudyPdf(msg,'questions','4 Waves');assert.equal(queue.length,0);
await mod.startStudyPdf(msg,'shortnotes','x'.repeat(141));assert.equal(queue.length,0);
console.log('PASS owner authorization and input validation');
const {id,result}=await run('questions','25 Waves');
assert.equal(result.status,'ready');assert.equal(result.done,25);
const pdf=decodeURIComponent(result.download_url.split(',')[1]);
assert(pdf.startsWith('%PDF-1.4'));assert(pdf.includes('ANSWER KEY'));assert(pdf.includes('DETAILED SOLUTIONS'));assert(pdf.includes('Question 25'));
const start=Number(pdf.match(/startxref\n(\d+)/)[1]);assert.equal(pdf.slice(start,start+4),'xref');
const offsets=[...pdf.matchAll(/^(\d{10}) 00000 n /gm)].map(m=>Number(m[1]));
offsets.forEach((off,i)=>assert(pdf.slice(off).startsWith((i+1)+' 0 obj')));
assert.equal(sent.find(x=>x.m==='sendDocument').p.message_thread_id,7);
assert.equal((await mod.studyPdfResult(42,id)).ok,false);
console.log('PASS queued question batches, answer key, solutions, PDF offsets, topic delivery and download isolation');
const before=sent.filter(x=>x.m==='sendDocument').length;
await mod.handleStudyPdfCallback({data:'studypdf:'+id,from:{id:owner},id:'cb'});
assert.equal(sent.filter(x=>x.m==='sendDocument').length,before+1);
await mod.handleStudyPdfCallback({data:'studypdf:'+id,from:{id:42},id:'cb2'});
assert.equal(sent.filter(x=>x.m==='sendDocument').length,before+1);
console.log('PASS authorized resend and callback isolation');
for(const kind of ['shortnotes','formulasheet']){const {result}=await run(kind,'Motion');assert.equal(result.status,'ready');assert.equal(result.done,kind==='shortnotes'?6:4);assert(decodeURIComponent(result.download_url.split(',')[1]).includes('Energy E = mc^2'));}
console.log('PASS short notes and formula sections generate real content and PDFs');
failAi=true;assert.equal((await run('shortnotes','Energy')).result.status,'failed');failAi=false;
malformed=true;assert.equal((await run('questions','5 Energy')).result.status,'failed');malformed=false;
failSend=true;const retry=await run('questions','5 Energy');assert.equal(retry.result.status,'ready');failSend=false;
assert(sent.some(x=>x.m==='sendMessage'&&x.p.text.includes('document delivery failed')));
await mod.handleStudyPdfCallback({data:'studypdf:'+retry.id,from:{id:owner},id:'cb3'});
console.log('PASS missing provider, malformed AI and send failure retain actionable states');
assert.equal(mod.pdfText('λ² → ΔE = 3 × 10³'),'lambda^2  ->  DeltaE = 3  x  10^3');
assert.throws(()=>mod.cleanQuestion({question:'bad',options:[],answer:'Z'}));
library=Array.from({length:5},(_,i)=>({question_text:'Saved '+i,option_a:'1',option_b:'2',option_c:'3',option_d:'4',correct_option:'B',explanation:'Saved solution'}));
failAi=true;assert.equal((await run('questions','5 Energy')).result.status,'ready');failAi=false;
console.log('PASS scientific notation, malformed MCQs and keyless saved-bank export');
for(const f of ['tgcloud/handlers/message.js','tgcloud/handlers/callback_query.js','tgcloud/endpoints/api.js'])assert(readFileSync(f,'utf8').includes('study_pdf'));

failAi=true;
const failed=await run('shortnotes','Motion');
failAi=false;
await mod.handleStudyPdfCallback({data:'studypdf:retry:'+failed.id,from:{id:42},id:'deny'});
assert.equal(queue.length,0);
await mod.handleStudyPdfCallback({data:'studypdf:retry:'+failed.id,from:{id:owner},id:'retry'});
assert.equal(queue.length,1);
await drain();
assert.equal((await mod.studyPdfResult(owner,failed.id)).status,'ready');
console.log('PASS failed generation retries through authorized callback');
