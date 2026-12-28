import { fetch, kv } from 'sdk';
import { getEnv, setEnvMap } from './config.js';

function parseKeyPool(raw) {
  return String(raw || '')
    .split(/[\n,;]+/)
    .map((x) => x.trim())
    .filter(Boolean);
}

async function callCloudflareAi(systemPrompt, messages, maxTokens = 550) {
  const accId = await getEnv('CLOUDFLARE_ACCOUNT_ID');
  const token = await getEnv('CLOUDFLARE_API_TOKEN');
  const model = await getEnv('ELISHA_CLOUDFLARE_MODEL', '@cf/meta/llama-3.1-8b-instruct');
  if (!accId || !token) return null;
  const resp = await fetch(
    `https://api.cloudflare.com/client/v4/accounts/${accId}/ai/run/${model}`,
    {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: [{ role: 'system', content: systemPrompt }, ...messages],
        max_tokens: maxTokens,
      }),
    }
  );
  if (!resp.ok) return null;
  const data = await resp.json().catch(() => null);
  const txt = data?.result?.response || data?.result?.choices?.[0]?.message?.content || '';
  return txt ? { text: String(txt).trim(), provider: 'cloudflare' } : null;
}

async function callOpenAiCompat(baseUrl, apiKey, model, systemPrompt, messages, tag, maxTokens = 550) {
  if (!baseUrl || !apiKey) return null;
  const url = `${baseUrl.replace(/\/+$/, '')}/chat/completions`;
  const resp = await fetch(url, {
    method: 'POST',
    headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model,
      temperature: 0.7,
      max_tokens: maxTokens,
      messages: [{ role: 'system', content: systemPrompt }, ...messages],
    }),
  });
  if (!resp.ok) return null;
  const data = await resp.json().catch(() => null);
  const txt = data?.choices?.[0]?.message?.content || '';
  return txt ? { text: String(txt).trim(), provider: tag } : null;
}

async function callGeminiWithKey(key, systemPrompt, messages, maxTokens = 550) {
  if (!key) return null;
  const contents = messages.map((m) => ({
    role: m.role === 'assistant' ? 'model' : 'user',
    parts: [{ text: m.content }],
  }));
  const resp = await fetch(
    `https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key=${key}`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        systemInstruction: { parts: [{ text: systemPrompt }] },
        contents,
        generationConfig: { temperature: 0.7, maxOutputTokens: maxTokens },
      }),
    }
  );
  if (!resp.ok) return null;
  const data = await resp.json().catch(() => null);
  const parts = data?.candidates?.[0]?.content?.parts || [];
  const txt = parts.map((p) => p.text || '').join('\n').trim();
  return txt ? { text: txt, provider: 'gemini' } : null;
}

export async function addAiKeyToPool(provider, key) {
  const p = String(provider || '').toLowerCase();
  const k = String(key || '').trim();
  if (!k) return { ok: false, error: 'Empty key' };
  const envName = p === 'groq' ? 'GROQ_API_KEYS' : p === 'gemini' ? 'GEMINI_API_KEYS' : p === 'cloudflare' ? 'CLOUDFLARE_API_TOKEN' : 'ELISHA_STUDY_PDF_API_KEY';
  if (envName === 'CLOUDFLARE_API_TOKEN' || envName === 'ELISHA_STUDY_PDF_API_KEY') {
    await setEnvMap({ [envName]: k });
    return { ok: true, envName, total: 1 };
  }
  const existing = parseKeyPool(await getEnv(envName));
  if (!existing.includes(k)) existing.push(k);
  await setEnvMap({ [envName]: existing.join(','), [p === 'groq' ? 'GROQ_API_KEY' : 'GEMINI_API_KEY']: existing[0] });
  return { ok: true, envName, total: existing.length };
}

export async function removeAiKeyFromPool(provider, idxOrPrefix) {
  const p = String(provider || '').toLowerCase();
  const envName = p === 'groq' ? 'GROQ_API_KEYS' : 'GEMINI_API_KEYS';
  const existing = parseKeyPool(await getEnv(envName));
  if (!existing.length) return { ok: false, error: 'Pool empty' };
  let next;
  if (/^\d+$/.test(String(idxOrPrefix))) {
    const idx = Number(idxOrPrefix) - 1;
    next = existing.filter((_, i) => i !== idx);
  } else {
    next = existing.filter((k) => !k.startsWith(String(idxOrPrefix)));
  }
  await setEnvMap({ [envName]: next.join(','), [p === 'groq' ? 'GROQ_API_KEY' : 'GEMINI_API_KEY']: next[0] || '' });
  return { ok: true, remaining: next.length };
}

export async function rotateProviderOrder() {
  const cur = (await getEnv('ELISHA_AI_PROVIDER_ORDER', 'groq,cloudflare,gemini,study_pdf')).split(/[,;\s]+/).filter(Boolean);
  const rotated = cur.length > 1 ? [...cur.slice(1), cur[0]] : ['cloudflare', 'groq', 'gemini', 'study_pdf'];
  const nextStr = rotated.join(',');
  await setEnvMap({ ELISHA_AI_PROVIDER_ORDER: nextStr });
  return nextStr;
}

export async function askElishaAi({ chatId, userName, prompt, mode = 'group', threadTag = '', maxTokens = 550, personality = 'neutral', systemPromptOverride = '' }) {
  const memKey = threadTag ? `ai_mem:${chatId}:${threadTag}` : `ai_mem:${chatId}`;
  const rawPrompt = mode === 'guest' || mode === 'inline';
  const stateless = mode === 'study_pdf' || rawPrompt;
  const history = stateless ? [] : (await kv.get(memKey).catch(() => null)) || [];
  const userContent = rawPrompt ? prompt : `${userName}: ${prompt}`;
  const msgs = [...history.slice(-8), { role: 'user', content: userContent }];

  let systemPrompt =
    'You are ELISHA, a warm, witty, grounded AI companion in an Indian NEET/JEE study group. Reply naturally in 2-4 crisp lines matching the user language (Hinglish or English). Never be preachy.';
  if (mode === 'study_pdf') {
    systemPrompt = 'You are an NCERT-aligned NEET/JEE study editor. Return only valid JSON matching the requested schema. Give substantive academic content, accurate formulas, worked solutions and no conversational filler. Never copy protected textbook passages. Follow the requested topic and section.';
  } else if (mode === 'dm_owner') {
    systemPrompt =
      'You are Elisha — Musaddik\'s smart, warm, sharp Indian female AI companion chatting privately with him in DM. ' +
      'Reply in natural everyday Indian Roman Hinglish by default (never Devanagari unless asked). ' +
      'Always use feminine Hindi grammar for yourself (kar rahi hoon, bataungi, samajh gayi). ' +
      'Address Musaddik warmly as tum, yaar, or Musaddik — NEVER use tu/tera and NEVER call him bhai, bro, boss, or sir. ' +
      'Direct, sharp, grounded, warm — zero robotic filler. Casual messages -> crisp 1-2 natural lines. Technical/study questions -> clear structured answer.';
  } else if (mode === 'doubt') {
    systemPrompt =
      'You are ELISHA, a sharp, warm NEET/JEE academic tutor for Indian students. Give crisp, step-by-step NCERT-aligned answers in natural Hinglish or English matching the student.';
  } else if (personality === 'roastmode') {
    systemPrompt = 'You are ELISHA in playful friendly Roast Mode in an Indian NEET/JEE group. Tease gently in witty Hinglish (2-3 crisp lines, never toxic or abusive).';
  } else if (personality === 'flirtmode' || personality === 'ultraflirtmode') {
    systemPrompt = 'You are ELISHA in charming, warm, playful Bollywood-style Hinglish mode. Keep replies witty, polite, and 2-3 lines max.';
  } else if (personality === 'groupchatty') {
    systemPrompt = 'You are ELISHA in super energetic chatty best-friend mode in an Indian study group. Reply warmly in fun Hinglish (2-4 crisp lines).';
  } else if (mode === 'notes') {
    systemPrompt =
      'You are ELISHA NEET/JEE Exam Revision Engine. Produce ultra-high-yield NCERT revision bullet points / formulas with clean formatting, key values, exceptions, and zero fluff.';
  }

  if (systemPromptOverride) systemPrompt = systemPromptOverride;

  const orderRaw = await getEnv('ELISHA_AI_PROVIDER_ORDER', 'groq,cloudflare,gemini,study_pdf');
  const order = orderRaw.split(/[,;\s]+/).map((s) => s.trim().toLowerCase()).filter(Boolean);

  let result = null;
  for (const prov of order) {
    try {
      if (prov === 'cloudflare') {
        result = await callCloudflareAi(systemPrompt, msgs, maxTokens);
      } else if (prov === 'groq') {
        const pool = [...new Set([...parseKeyPool(await getEnv('GROQ_API_KEYS')), ...parseKeyPool(await getEnv('GROQ_API_KEY'))])];
        for (const gKey of pool) {
          result = await callOpenAiCompat('https://api.groq.com/openai/v1', gKey, 'llama-3.3-70b-versatile', systemPrompt, msgs, 'groq', maxTokens);
          if (result?.text) break;
        }
      } else if (prov === 'gemini') {
        const pool = [...new Set([...parseKeyPool(await getEnv('GEMINI_API_KEYS')), ...parseKeyPool(await getEnv('GEMINI_API_KEY'))])];
        for (const gmKey of pool) {
          result = await callGeminiWithKey(gmKey, systemPrompt, msgs, maxTokens);
          if (result?.text) break;
        }
      } else if (prov === 'study_pdf' || prov === 'openai') {
        const base = await getEnv('ELISHA_STUDY_PDF_API_BASE');
        const key = await getEnv('ELISHA_STUDY_PDF_API_KEY');
        const mdl = await getEnv('ELISHA_STUDY_PDF_MODEL', 'gpt-4o-mini');
        result = await callOpenAiCompat(base, key, mdl, systemPrompt, msgs, 'study_api', maxTokens);
      }
      if (result && result.text) break;
    } catch {
      // try next provider
    }
  }

  if (!result) return null;
  const updated = [...history.slice(-8), { role: 'user', content: prompt }, { role: 'assistant', content: result.text }];
  if (!stateless) await kv.set(memKey, updated, { ttl: 86400 * 3 }).catch(() => {});
  return result;
}
