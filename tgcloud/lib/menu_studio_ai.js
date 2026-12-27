import {fetch} from 'sdk';
import {getEnv} from './config.js';
const STYLES={"standard": "standard crisp NEET NCERT-based single-correct MCQs", "statement": "NEET Statement I and Statement II format MCQs (e.g., Both Statement I and II are correct, etc.)", "assertion": "NEET Assertion (A) and Reason (R) format MCQs", "numerical": "conceptual and crisp numerical calculation NEET MCQs", "pyq": "high-yield previous-year NEET exam level conceptual MCQs"};
const SYSTEM="You are an expert NEET-UG exam paper setter. Generate strictly valid JSON ONLY (no markdown, no commentary).\nReturn a JSON array of objects, each with keys: \"q\" (question string, max 240 chars), \"o\" (array of exactly 4 concise option strings, each max 90 chars), \"a\" (integer 0-3 index of the single correct option), \"e\" (crisp explanation max 170 chars).\nEnsure 100% factual NCERT accuracy. Never repeat questions.";
const cut=(s,n)=>Array.from(String(s)).slice(0,n).join('');
export async function generateStudioAiQuiz(subject,topic,count,style){
 const rawKeys=await Promise.all(['GROQ_API_KEYS','GROQ_API_KEY','GROQ_KEY'].map(k=>getEnv(k)));
 const keys=[...new Set(rawKeys.flatMap(v=>String(v||'').trim().split(/[\s,;]+/).map(s=>s.replace(/^['"]+|['"]+$/g,'')).filter(Boolean)))];
 if(!keys.length)return [[],"No GROQ_API_KEY found in ELISHA's .env."];
 const prompt=`Subject: ${subject}\nTopic: ${topic}\nQuestion Style: ${STYLES[style]||'NEET NCERT-based MCQs'}\nGenerate exactly ${count} high-quality NEET MCQs as a pure JSON array.`;
 let raw='';
 outer:for(const key of keys.slice(0,4))for(const model of ['openai/gpt-oss-20b','llama-3.3-70b-versatile']){
  try{const response=await fetch('https://api.groq.com/openai/v1/chat/completions',{method:'POST',headers:{Authorization:`Bearer ${key}`,'Content-Type':'application/json','User-Agent':'ElishaQuizStudioPro/1.0'},body:JSON.stringify({model,messages:[{role:'system',content:SYSTEM},{role:'user',content:prompt}],temperature:0.65,max_tokens:3600})});if(!response.ok)continue;const body=await response.json();raw=String(body.choices?.[0]?.message?.content||'').trim();if(raw)break outer;}catch{}
 }
 if(!raw)return [[],"Groq AI didn't respond (rate limit / network). Try again in a few seconds."];
 const match=raw.match(/\[[\s\S]*\]/);if(!match)return [[],'AI returned unexpected format. Tap Regenerate.'];
 let arr;try{arr=JSON.parse(match[0]);}catch{return [[],'Could not parse AI quiz JSON. Tap Regenerate.'];}
 const items=[];
 for(const obj of arr){if(!obj||typeof obj!=='object'||Array.isArray(obj))continue;
  const q=cut(String(obj.q||obj.question||'').trim(),295),options=(obj.o||obj.options||[]).map(x=>cut(String(x).trim(),100)).filter(Boolean);
  if(!q||options.length<2)continue;
  const answer=Object.hasOwn(obj,'a')?obj.a:obj.correct_idx??0;let correct=typeof answer==='string'&&!/^[+-]?\d+$/.test(answer.trim())?0:Number(answer);correct=Number.isFinite(correct)?Math.trunc(correct):0;if(correct<0||correct>=options.length)correct=0;
  items.push({question:q,options:options.slice(0,4),correct_idx:correct,explanation:cut(String(obj.e||obj.explanation||'').trim(),195)});
 }
 return items.length?[items.slice(0,count),null]:[[],'No valid MCQs produced. Try again.'];
}
