import { db, kv, tasks, InputFile, api } from 'sdk';
import { askElishaAi } from './ai_client.js';
import { escapeHtml, getEnv, isOwner } from './config.js';
import { loadLarge, saveLarge } from './miniapp_storage.js';

const jobKey = id => 'study_pdf:' + id;
const kinds = ['questions','shortnotes','formulasheet'];
const ttl = 86400;

// Built-in PDF fonts cover ASCII. Normalize common scientific symbols explicitly.
export function pdfText(value) {
  const symbols = {'α':'alpha','β':'beta','γ':'gamma','δ':'delta','Δ':'Delta','λ':'lambda','μ':'mu','π':'pi','θ':'theta','ω':'omega','Ω':'ohm','ρ':'rho','ε':'epsilon','σ':'sigma','τ':'tau','ν':'nu','φ':'phi','η':'eta','²':'^2','³':'^3','⁻':'-','⁺':'+','₀':'0','₁':'1','₂':'2','₃':'3','₄':'4','₅':'5','₆':'6','₇':'7','₈':'8','₉':'9','×':' x ','÷':' / ','−':'-','–':'-','—':'-','→':' -> ','⇌':' <=> ','≤':'<=','≥':'>=','≈':'~=','∞':'infinity','°':' deg ','√':'sqrt','∑':'sum','∫':'integral','•':'-'};
  return String(value ?? '').replace(/<[^>]*>/g,'').split('').map(c=>symbols[c] ?? c).join('').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').replace(/[^\x20-\x7e\n]/g,'?');
}
export function buildStudyPdf(title, lines) {
  const rows = [title,'ELISHA - MUSADDIK','',...lines].flatMap(line=>{
    const words=pdfText(line).split(/\s+/), out=[]; let row='';
    for(const word of words) {
      for(let i=0;i<word.length;i+=86) {
        const part=word.slice(i,i+86);
        if(row && row.length+part.length+1>86){out.push(row);row='';}
        row+=(row?' ':'')+part;
      }
    }
    out.push(row); return out;
  });
  const objects=['<< /Type /Catalog /Pages 2 0 R >>','','<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'];
  const pages=[];
  for(let i=0;i<rows.length;i+=46) {
    const chunk=[...rows.slice(i,i+46),'',title+' | Page '+(pages.length+1)];
    const stream='BT /F 10 Tf 15 TL 40 795 Td\n'+chunk.map(r=>'('+pdfText(r).replace(/[\\()]/g,'\\$&')+') Tj T*').join('\n')+'\nET\n';
    pages.push((objects.length+1)+' 0 R');
    objects.push('<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F 3 0 R >> >> /Contents '+(objects.length+2)+' 0 R >>',
      '<< /Length '+stream.length+' >>\nstream\n'+stream+'endstream');
  }
  objects[1]='<< /Type /Pages /Count '+pages.length+' /Kids ['+pages.join(' ')+'] >>';
  let pdf='%PDF-1.4\n',xref='0000000000 65535 f \n';
  objects.forEach((o,i)=>{xref+=String(pdf.length).padStart(10,'0')+' 00000 n \n';pdf+=(i+1)+' 0 obj\n'+o+'\nendobj\n';});
  return pdf+'xref\n0 '+(objects.length+1)+'\n'+xref+'trailer\n<< /Size '+(objects.length+1)+' /Root 1 0 R >>\nstartxref\n'+pdf.length+'\n%%EOF';
}
export function parseStudyJson(text) {
  return JSON.parse(String(text).trim().replace(/^```(?:json)?\s*/i,'').replace(/\s*```$/,''));
}
export function cleanQuestion(q) {
  const options=q.options || [q.option_a,q.option_b,q.option_c,q.option_d];
  let answer=String(q.answer ?? q.correct_option ?? '').trim().toUpperCase();
  if (/^[0-3]$/.test(answer)) answer='ABCD'[Number(answer)];
  if(!q.question && !q.question_text) throw new Error('AI returned a question without text.');
  if(!Array.isArray(options)||options.length!==4||options.some(x=>typeof x!=='string'||!x.trim())||!['A','B','C','D'].includes(answer)||typeof q.explanation!=='string'||!q.explanation.trim()) throw new Error('AI returned an incomplete MCQ. Retry generation.');
  return {question:String(q.question || q.question_text),options,answer,explanation:q.explanation,trap:String(q.trap || ''),round:q.round || 'Library'};
}
async function generate(job,prompt) {
  const result=await askElishaAi({chatId:job.uid,userName:'Study editor',threadTag:'pdf_'+job.id,mode:'study_pdf',prompt,maxTokens:6500});
  if(!result?.text) throw new Error('No AI response. Configure GROQ_API_KEY, GEMINI_API_KEY, or a supported provider. Check /aikeystatus for rejected keys or rate limits.');
  return parseStudyJson(result.text);
}
export async function startStudyPdf(msg,kind,arg) {
  if(!kinds.includes(kind)) return false;
  if(!await isOwner(msg.from?.id)) return true;
  const match=kind==='questions'?/^(\d+)\s+([\s\S]+)$/.exec(arg):null;
  const count=match?Number(match[1]):0,topic=(kind==='questions'?match?.[2]:arg)?.trim();
  const max=Math.min(2000,Math.max(5,Number(await getEnv('ELISHA_QUESTIONS_MAX','2000'))));
  if(!topic || topic.length>140 || (kind==='questions' && (!match || count<5 || count>max))) {
    await api.sendMessage({chat_id:msg.chat.id,text:kind==='questions'?'Use /questions <5-'+max+'> <chapter or topic>.':'Use /'+kind+' <chapter or topic> (maximum 140 characters).'});
    return true;
  }
  const id=Date.now().toString(36)+'_'+Math.random().toString(36).slice(2,10);
  const job={id,uid:msg.from.id,chatId:msg.chat.id,threadId:msg.message_thread_id||0,kind,topic,count,done:0,status:'queued'};
  await kv.set(jobKey(id),job,{ttl});
  try {await tasks.enqueue('study_pdf_tick',{id});}
  catch(error){job.status='failed';await kv.set(jobKey(id),job,{ttl});throw error;}
  await api.sendMessage({chat_id:job.chatId,text:'📚 '+escapeHtml(topic)+' — '+kind+' PDF queued.',parse_mode:'HTML',
    ...(job.threadId?{message_thread_id:job.threadId}:{}),
    reply_markup:{inline_keyboard:[[{text:'PDF status / send',callback_data:'studypdf:'+id}]]}});
  return true;
}
export async function studyPdfTick({id}) {
  if(!/^[a-z0-9_]{1,60}$/.test(id||'')) return;
  const job=await kv.get(jobKey(id));
  if(!job || !['queued','working'].includes(job.status))return;
  if(!await kv.add(jobKey(id)+':lock',true,{ttl:300}))return;
  try {
    job.status='working';
    let data=await loadLarge(jobKey(id)+':data') || [];
    job.done=data.length;
    if(job.kind==='questions') {
      const remaining=job.count-data.length;
      const n=Math.min(10,remaining);
      if(n>0) {
        // Reuse real persisted MCQs first. AI fills gaps without repeating these.
        const rows=await db.all("SELECT question_text, option_a, option_b, option_c, option_d, correct_option, explanation FROM question_bank WHERE (instr(lower(chapter), :topic)>0 OR instr(lower(question_text), :topic)>0) AND explanation <> '' ORDER BY id LIMIT :n OFFSET :off",{':topic':job.topic.toLowerCase(),':n':n,':off':data.length});
        let batch=rows.map(cleanQuestion);
        if(batch.length<n) {
          const round=['R2','R3','R4'][Math.min(2,Math.floor(data.length*3/job.count))];
          const generated=await generate(job,'Generate '+(n-batch.length)+' unique NCERT-aligned NEET MCQs on '+JSON.stringify(job.topic)+'. Round '+round+'. R2 uses Statement I/II, R3 uses four-statement combinations, R4 uses statement-count questions. Use readable ASCII formulas. Return JSON {"questions":[{"question":"...","options":["...","...","...","..."],"answer":"A","explanation":"worked solution","trap":"exam trap","round":"'+round+'"}]}. Avoid these existing questions: '+JSON.stringify([...data,...batch].slice(-30).map(q=>q.question)));
          if(!Array.isArray(generated.questions))throw new Error('AI returned no questions.');
          batch.push(...generated.questions.map(cleanQuestion));
        }
        const seen=new Set(data.map(q=>q.question.toLowerCase().replace(/\s+/g,' ').trim()));
        for(const q of batch) {
          const norm=q.question.toLowerCase().replace(/\s+/g,' ').trim();
          if(!seen.has(norm) && data.length<job.count){seen.add(norm);data.push(q);}
        }
        if(data.length===job.done)throw new Error('No new unique questions returned. Retry with a more specific topic.');
      }
      job.done=data.length;
    } else {
      const section=job.done;
      const topics=job.kind==='shortnotes'?['Core concepts and NCERT facts','Rules, reactions and exceptions','Formulas, units and derivations','Tables and comparisons','Worked examples and exam traps','Practice MCQs, answers and explanations']:['Core formulas and definitions','Derivations and symbol definitions','Important constants and units','Special cases and shortcuts'];
      if(section<topics.length) {
        const out=await generate(job,'Create detailed NCERT-aligned '+job.kind+' on '+JSON.stringify(job.topic)+'. This section covers '+topics[section]+'. Include real explanations and worked examples. Do not invent quoted NCERT lines or claim verification. ASCII notation, no LaTeX. Return JSON {"heading":"...","lines":["substantive point or formula with explanation", "..."]}.');
        if(typeof out.heading!=='string'||!Array.isArray(out.lines)||out.lines.length<3||out.lines.some(x=>typeof x!=='string'||!x.trim()))throw new Error('AI returned an incomplete study section.');
        data.push(out);
        job.done++;
      }
      job.total=topics.length;
    }
    await saveLarge(jobKey(id)+':data',data,ttl);
    if(job.done < (job.kind==='questions'?job.count:job.total)) {
      await kv.set(jobKey(id),job,{ttl});
      await tasks.enqueue('study_pdf_tick',{id},{delay:1});
      return;
    }
    const lines=[];
    if(job.kind==='questions') {
      lines.push('Practice questions - '+data.length,'');
      data.forEach((q,i)=>{lines.push((i+1)+'. ['+q.round+'] '+q.question,...q.options.map((o,n)=>'ABCD'[n]+'. '+o),'');});
      lines.push('ANSWER KEY',...data.map((q,i)=>(i+1)+': '+q.answer),'','DETAILED SOLUTIONS');
      data.forEach((q,i)=>lines.push((i+1)+'. '+q.answer+' - '+q.explanation,...(q.trap?['Exam trap: '+q.trap]:[]),''));
      lines.push('WEAK-SPOT REVIEW','Mark missed questions by topic. Review the corresponding solution, then reattempt without the answer key.');
    } else data.forEach(s=>lines.push(s.heading,'',...s.lines,''));
    const pdf=buildStudyPdf(job.topic+' - '+job.kind,lines);
    await saveLarge(jobKey(id)+':pdf',pdf,ttl);
    job.status='ready';
    await kv.set(jobKey(id),job,{ttl});
    await sendStudyPdf(job);
  } catch(error) {
    job.status=await loadLarge(jobKey(id)+':pdf')?'ready':'failed';
    job.error=String(error.message || error).slice(0,300);
    await kv.set(jobKey(id),job,{ttl});
    await api.sendMessage({chat_id:job.chatId,text:'⚠️ PDF '+(job.status==='ready'?'generated but document delivery failed. Use the status button to resend.':'generation failed: '+job.error),...(job.threadId?{message_thread_id:job.threadId}:{}),reply_markup:{inline_keyboard:[[{text:job.status==='ready'?'Send PDF again':'Retry PDF generation',callback_data:job.status==='ready'?'studypdf:'+id:'studypdf:retry:'+id}]]}});
  } finally {await kv.delete(jobKey(id)+':lock');}
}
async function sendStudyPdf(job) {
  const pdf=await loadLarge(jobKey(job.id)+':pdf');
  if(!pdf)throw new Error('PDF expired. Regenerate the booklet.');
  await api.sendDocument({chat_id:job.chatId,document:new InputFile(Uint8Array.from(pdf,c=>c.charCodeAt(0)),'ELISHA_'+job.kind+'.pdf',{type:'application/pdf'}),
    caption:job.topic+' — '+job.kind+' ('+job.done+(job.kind==='questions'?' MCQs':' sections')+')',
    ...(job.threadId?{message_thread_id:job.threadId}:{})});
}
export async function studyPdfResult(uid,id) {
  if(!/^[a-z0-9_]{1,60}$/.test(id||''))return {ok:false,error:'Invalid PDF job.'};
  const job=await kv.get(jobKey(id));
  if(!job || job.uid!==uid || !await isOwner(uid))return {ok:false,error:'PDF unavailable.'};
  const pdf=job.status==='ready'?await loadLarge(jobKey(id)+':pdf'):null;
  return {ok:true,status:job.status,done:job.done,total:job.count || job.total || 0,error:job.error || '',...(pdf?{filename:'ELISHA_'+job.kind+'.pdf',content_type:'application/pdf',download_url:'data:application/pdf,'+encodeURIComponent(pdf)}:{})};
}
export async function handleStudyPdfCallback(cq) {
  if(!cq.data?.startsWith('studypdf:'))return false;
  const retry=cq.data.startsWith('studypdf:retry:');
  const id=cq.data.slice(retry?15:9),result=await studyPdfResult(cq.from.id,id);
  if(retry && result.ok && result.status==='failed') {
    const job=await kv.get(jobKey(id));
    job.status='queued';
    job.error='';
    await kv.set(jobKey(id),job,{ttl});
    try { await tasks.enqueue('study_pdf_tick',{id}); }
    catch(error){job.status='failed';await kv.set(jobKey(id),job,{ttl});throw error;}
    await api.answerCallbackQuery({callback_query_id:cq.id,text:'PDF generation requeued.'});
    return true;
  }
  await api.answerCallbackQuery({callback_query_id:cq.id,text:result.ok?result.status+' '+result.done+'/'+result.total:result.error,show_alert:true});
  if(result.ok && result.status==='ready')await sendStudyPdf(await kv.get(jobKey(id)));
  return true;
}
