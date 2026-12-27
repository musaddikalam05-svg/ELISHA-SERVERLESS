import { loadLarge, saveLarge } from './miniapp_storage.js';
import * as sdk from 'sdk';

// UPI links are ASCII after percent encoding. QR version 9-L has two
// 116-byte data blocks, each followed by 30 error correction symbols.
export function paymentQr(uri) {
  if (uri.length > 230) throw new Error('UPI link too long');
  const data = [64 | (uri.length >> 4)];
  let low = uri.length & 15;
  for (const ch of uri) {
    const code = ch.charCodeAt(0);
    data.push(low*16 + (code >> 4)); low = code & 15;
  }
  data.push(low*16);
  for (let pad = 0; data.length < 232; pad++) data.push(pad%2 ? 17 : 236);
  function multiply(a,b) {
    let v = 0;
    for (; b; b >>= 1) {
      if (b & 1) v ^= a;
      a = (a << 1) ^ (a & 128 ? 285 : 0);
    }
    return v;
  }
  const divisor = Array(30).fill(0);
  divisor[29] = 1;
  for (let i = 0, root = 1; i < 30; i++, root = multiply(root,2)) {
    for (let j = 0; j < 30; j++) divisor[j] = multiply(divisor[j],root) ^ (divisor[j+1] || 0);
  }
  const blocks = [data.slice(0,116), data.slice(116)];
  for (const block of blocks) {
    const ecc = Array(30).fill(0);
    for (const value of block) {
      const factor = value ^ ecc.shift();
      ecc.push(0);
      for (let j = 0; j < 30; j++) ecc[j] ^= multiply(divisor[j],factor);
    }
    block.push(...ecc);
  }
  const words = blocks[0].flatMap((v,i) => [v,blocks[1][i]]);
  const cells = Array.from({ length: 53 }, () => Array(53).fill(null));
  for (let i = 0; i < 53; i++) cells[i][6] = cells[6][i] = !(i%2);
  for (const [x,y] of [[3,3],[49,3],[3,49]]) {
    for (let j = -4; j <= 4; j++) for (let i = -4; i <= 4; i++) {
      const r = Math.max(Math.abs(i),Math.abs(j));
      if (cells[y+j] && x+i >= 0 && x+i < 53) cells[y+j][x+i] = r !== 2 && r !== 4;
    }
  }
  for (const [x,y] of [[6,26],[26,6],[26,26],[26,46],[46,26],[46,46]]) {
    for (let j = -2; j <= 2; j++) for (let i = -2; i <= 2; i++) cells[y+j][x+i] = Math.max(Math.abs(j),Math.abs(i)) !== 1;
  }
  for (let i = 0; i < 18; i++) {
    const x = 42+i%3, y = Math.floor(i/3);
    cells[y][x] = cells[x][y] = (0x09a99 >> i) & 1;
  }
  for (let i = 0; i < 15; i++) {
    const bit = (0x77c4 >> i) & 1; // L, mask 0
    if (i < 8) cells[i < 6 ? i : i+1][8] = cells[8][52-i] = bit;
    else cells[8][i === 8 ? 7 : 14-i] = cells[38+i][8] = bit;
  }
  cells[45][8] = true;
  let n = 0, up = true;
  for (let right = 52; right > 0; right -= 2) {
    if (right === 6) right--;
    for (let r = 0; r < 53; r++) for (const x of [right,right-1]) {
      const y = up ? 52-r : r;
      if (cells[y][x] !== null) continue;
      cells[y][x] = ((words[n >> 3] >> (7-(n%8))) & 1) ^ ((x+y+1)%2);
      n++;
    }
    up = !up;
  }
  const path = cells.map((row,y) => row.map((on,x) => on ? `M${x+4} ${y+4}h1v1h-1z` : '').join('')).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 61 61" width="488" height="488" shape-rendering="crispEdges"><rect width="61" height="61" fill="white"/><path d="${path}"/></svg>`;
}

export function svgImage(svg) {
  return { ok: true, content_type: 'image/svg+xml', data_url: 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg) };
}

export async function avatarImage(id, preset) {
  if (preset) return svgImage(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"><circle cx="64" cy="64" r="64" fill="#172554"/><text x="64" y="86" text-anchor="middle" font-size="66">${preset.emoji}</text></svg>`);
  const photos = await sdk.api.getUserProfilePhotos({ user_id: id, limit: 1 }).catch(() => null);
  const photo = photos?.photos?.[0]?.[0];
  if (!photo) return svgImage('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" fill="#172554"/><path d="M70 25H32V75H70M32 50H61" fill="none" stroke="#67e8f9" stroke-width="10"/></svg>');
  const bytes = await sdk.api.getFileContent(photo.file_id);
  return fileResponse(bytes, 'image/jpeg');
}

const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';

export function fileResponse(bytes, type) {
  let url = 'data:'+type+';base64,';
  for (let i=0; i<bytes.length; i+=3) {
    const v = (bytes[i]<<16) | (bytes[i+1]<<8) | bytes[i+2];
    url += alphabet[v>>18]+alphabet[(v>>12)&63]+(i+1<bytes.length ? alphabet[(v>>6)&63] : '=')+(i+2<bytes.length ? alphabet[v&63] : '=');
  }
  return { ok: true, content_type: type, data_url: url };
}

// Archive the uploaded document in the owner's bot chat. Only the file ID
// is retained server-side. The Bot API caps getFile downloads at 20 MB.
export async function uploadPdf(uid, encoded) {
  if (typeof encoded !== 'string' || encoded.length > 27962028 || !encoded.startsWith('JVBERi0') ||
      encoded.length % 4 || /[^A-Za-z0-9+/]/.test(encoded.replace(/={1,2}$/, ''))) {
    throw new Error('Select a PDF of up to 20 MiB.');
  }
  const bytes = new Uint8Array(Math.floor(encoded.replace(/=+$/, '').length * 3 / 4));
  for (let i=0, j=0; i<encoded.length; i+=4) {
    const v = alphabet.indexOf(encoded[i])<<18 | alphabet.indexOf(encoded[i+1])<<12 |
      Math.max(0,alphabet.indexOf(encoded[i+2]))<<6 | Math.max(0,alphabet.indexOf(encoded[i+3]));
    bytes[j++] = v>>16;
    bytes[j++] = v>>8;
    bytes[j++] = v;
  }
  const sent = await sdk.api.sendDocument({ chat_id: uid, document: new sdk.InputFile(bytes, 'ELISHA.pdf', { type: 'application/pdf' }) });
  if (!sent?.document?.file_id) throw new Error('Telegram did not store the PDF.');
  return sent.document.file_id;
}

export async function storePdf(id) {
  const fileId = await sdk.kv.get('elisha:store_file:'+id);
  if (!fileId) return { ok: false, error: 'PDF has not been uploaded.' };
  return fileResponse(await sdk.api.getFileContent(fileId), 'application/pdf');
}

// Keep the transport JSON-only. The same PDF is downloadable and sent as a document.
function reportPdf(body) {
  const lines = ['ELISHA Academy   /   Practice report', body.title, '',
    `Correct: ${body.correct || 0}    Wrong: ${body.wrong || 0}    Skipped: ${body.skipped || 0}`,
    `Score: ${body.score ?? 4*(body.correct || 0)-(body.wrong || 0)}    Accuracy: ${body.accuracy_pct ?? 0}%`, ''];
  for (const [i,q] of (body.items || []).slice(0,100).entries()) {
    lines.push(`${i+1}. ${q.question_text || q.text || q.question || q.subject || q.id}`,
      `Selected: ${q.selected_option || q.user_answer || '-'}    Correct: ${q.correct_option || q.correct || '-'}`);
    if (q.explanation) lines.push(q.explanation);
  }
  const rows = lines.flatMap(v => String(v || '').replace(/[^\x20-\x7e]/g,' ').slice(0,250).match(/.{1,85}/g) || ['']);
  const objects = ['<< /Type /Catalog /Pages 2 0 R >>', '', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>'];
  const pages = [];
  for (let i = 0; i < rows.length; i += 49) {
    const text = rows.slice(i,i+49).map(r => '('+r.replace(/[\\()]/g,'\\$&')+') Tj T*').join('\n');
    const content = `BT /F 11 Tf 15 TL 40 792 Td\n${text}\nET\n`;
    pages.push(`${objects.length+1} 0 R`);
    objects.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F 3 0 R >> >> /Contents ${objects.length+2} 0 R >>`,
      `<< /Length ${content.length} >>\nstream\n${content}endstream`);
  }
  objects[1] = `<< /Type /Pages /Count ${pages.length} /Kids [${pages.join(' ')}] >>`;
  let pdf = '%PDF-1.4\n', refs = '0000000000 65535 f \n';
  objects.forEach((obj,i) => {
    refs += String(pdf.length).padStart(10,'0')+' 00000 n \n';
    pdf += `${i+1} 0 obj\n${obj}\nendobj\n`;
  });
  return pdf+`xref\n0 ${objects.length+1}\n${refs}trailer\n<< /Size ${objects.length+1} /Root 1 0 R >>\nstartxref\n${pdf.length}\n%%EOF`;
}

export async function practicePdf(uid, body, token) {
  const id = token || Date.now().toString(36)+'_'+Math.random().toString(36).slice(2);
  if (!/^[a-zA-Z0-9_-]{1,70}$/.test(id)) return { ok: false, error: 'Invalid report ID.' };
  const key = `elisha:pdf:${uid}:${id}`;
  const pdf = token ? await loadLarge(key) : reportPdf(body);
  if (!pdf) return { ok: false, error: 'PDF link expired. Please regenerate the report.' };
  const result = { ok: true, content_type: 'application/pdf', filename: 'ELISHA_Practice.pdf', token: id,
    download_url: 'data:application/pdf,'+encodeURIComponent(pdf) };
  if (token) return result;
  await saveLarge(key,pdf,3600);
  try {
    const bytes = Uint8Array.from(pdf, c => c.charCodeAt(0));
    const doc = new sdk.InputFile(bytes,result.filename,{ type: result.content_type });
    await sdk.api.sendDocument({ chat_id: uid, document: doc, protect_content: Boolean(body.protect_content) });
    result.dm_sent = true;
  } catch { result.dm_sent = false; }
  return { ...result, download_token: id, size_kb: Math.ceil(pdf.length/1024), sent_dm: result.dm_sent, message: result.dm_sent ? 'Report sent to Telegram.' : 'Report ready to download.' };
}
