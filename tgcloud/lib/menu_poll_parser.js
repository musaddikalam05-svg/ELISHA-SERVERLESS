// menu_pro_studio.py:539–641. Keep Python's option detection and truncation order.
const cut=(s,n)=>Array.from(s).slice(0,n).join('');
export function parsePollOrQuizBatch(rawText) {
 const text=String(rawText || '').trim();if(!text)return [];
 let blocks=text.split(/\n(?=(?:Q\.?\s*\d+\s*[:.)\-]|\d+\s*[.)]\s+\S))/i);
 if(blocks.length===1 && text.includes('\n\n')){
  const candidates=text.split(/\n\s*\n+/).map(s=>s.trim()).filter(Boolean);
  if(candidates.length>1 && candidates.every(s=>s.split(/\r?\n/).filter(x=>x.trim()).length>=3))blocks=candidates;
 }
 const parsed=[];
 for(const block of blocks){
  const lines=block.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);if(lines.length<3)continue;
  const questionLines=[],options=[];let correct=null,explanation='',inOptions=false;
  for(const line of lines){
   let match=line.match(/^(?:ans(?:wer)?|correct)\s*[:=\-]\s*(.+)$/i);
   if(match){const val=match[1].trim().toLowerCase();if(val && 'abcdef'.includes(val[0]) && (val.length===1 || '). '.includes(val[1])))correct='abcdef'.indexOf(val[0]);else {const number=val.match(/^\d+/);if(number)correct=Math.max(0,Number(number[0])-1);}continue;}
   match=line.match(/^(?:exp(?:lanation)?|note|hint|sol(?:ution)?)\s*[:=\-]\s*(.+)$/i);
   if(match){explanation=match[1].trim();continue;}
   match=line.match(/^(?:\(?([A-Fa-f])\)|([A-Fa-f])[.)]|-\s+|\*\s+)(.+)$/);
   if(match){inOptions=true;const option=match[3].trim();if(option)options.push(cut(option,100));continue;}
   if(!questionLines.length && !inOptions){const q=line.replace(/^(?:Q\.?\s*\d+\s*[:.)\-]|\d+\s*[.)])\s*/i,'').trim();questionLines.push(q || line);}
   else if(!inOptions && lines.length<=12 && !lines.slice(1).some(x=>/^(?:\(?[A-Da-d]\)|[A-Da-d][.)])/.test(x)))options.push(cut(line,100));
   else if(inOptions)options.push(cut(line,100));
   else questionLines.push(line);
  }
  const question=cut(questionLines.join(' ').trim(),295),opts=options.filter(Boolean).slice(0,10);
  if(!question || opts.length<2)continue;
  if(correct!==null && !(correct>=0 && correct<opts.length))correct=0;
  parsed.push({question,options:opts,correct_idx:correct,explanation:cut(explanation,195)});
 }
 return parsed.slice(0,25);
}
