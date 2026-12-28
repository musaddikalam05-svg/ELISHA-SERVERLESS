import { cache } from 'sdk';
import { askElishaAi } from '../ai_client.js';

const _INVISIBLE_RE = new RegExp("[\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u206f\\ufeff\\u00ad\\u034f\\u115f\\u1160\\u17b4\\u17b5\\u3164\\uffa0]", "");
const _URL_RE = new RegExp("(?:https?://\\S+|www\\.\\S+|t\\.me/\\S+|(?<!\\w)@[A-Za-z0-9_]{3,32}\\b)", "i");
const _LEET_MAP = {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "8": "b", "@": "a", "$": "s", "!": "i", "+": "t", "|": "i"};
const _SAFE_SLASH_RE = new RegExp("^(?:m/s|m/s2|km/h|cm/s|kg/m|kg/m3|g/cm3|g/mol|j/kg|j/mol|w/m|n/m|n/m2|pa/s|mol/l|v/m|c/m|d/dx|dy/dx|dv/dt|dq/dt|dp/dt|dr/dt|ds/dt|dl/l|dv/v|dt/dx|a/b|b/c|c/d|x/y|p/q|u/v|r/2|l/2|yes/no|on/off|and/or|his/her|he/she|him/her|true/false|right/wrong|pass/fail|day/night|dm/group|group/dm|phy/chem|bio/chem|neet/jee|jee/neet|11th/12th|11/12|a/b/c/d|i/ii|i/o|w/o|c/o|n/a|s/o|d/o|b/w|a/c|i/c|p/v|t/2|k/2|f/a|q/t|v/r|i/r|v/i|e/m|q/m|h/l)$", "i");
const _STUDY_CONTEXT_RE = new RegExp("(?:\\bq\\s*=\\s*m\\s*c|\\bm\\s*c\\s*(?:Δ|delta|dt|dT|θ|t\\b)|\\be\\s*=\\s*m\\s*c\\s*(?:2|²|\\^2)|\\b(?:triangle|angle|side|line|segment|chord|arc|vector|ratio|length|prove|find|area)\\s+[a-d]{1,3}\\b|\\b(?:ab|bc|cd|ac|bd)\\s*(?:=|\\+|-|/|\\*|<|>|cm|mm|m\\b|km)|\\b\\d+\\s*(?:bc|ad|b\\.c\\.|a\\.d\\.)\\b|\\b(?:mcq|mcqs|m\\.c\\.q|mbbs|ncert|cbse|allen|aakash|pw|yakeen)\\b|\\b(?:cockroach|periplaneta|sex[\\s\\-]?(?:chromosome|chromosomes|linked|determination|ratio|organs?|hormone|cell|reproduction)|asexual|bisexual|unisexual|sexual\\s+reproduction|homozygous|homologous|homogeneous|homopolymer|homolytic|titration|titrant|titanium|title|subtitle|class|classic|classify|classification|pass|passage|passive|bypass|compass|mass|glass|grass|brass|analysis|analyse|analyze|analog|anatomy|anaphase|assess|assessment|assign|assignment|assist|assistant|associate|assume|assumption|assimilat\\w+|dickinson|scrotum|testis|testes|ovary|uterus|gamete|zygote|embryo|placenta|menstrual|sperm|ovum|lactation)\\b)", "i");
const _CASUAL_BANTER_RE = new RegExp("\\b(?:pagal|paagal|pagli|pagla|pagalpan|bewakoof|bevakoof|bewkuf|nalayak|naalayak|gadha|gadhe|gadhi|ullu|idiot|stupid|dumb|moron|fool|foolish|nonsense|bakwas|bakwaas|buddhu|budhu|dhakkan|chomu|chapri|chhapri|nibba|nibbi|mental|psycho|crazy|mad|insane|loser|noob|bot|chup|shut\\s*up|damn|hell|crap|wtf|shit|bullshit|trash|ugly|boring|sale|saala|saale|sala|kutta|kutte|kutti|kutiya|kamina|kamine|kaminey|tatti|suar|bakchodi|aukat)\\b|(?:पागल|पगली|पगला|बेवकूफ|नालायक|गधा|गधे|उल्लू|बकवास|बुद्धू|ढक्कन|चुप|साला|साले|कुत्ता|कुत्ते|कुत्ती|कमीना|कमीने|सुअर|औकात)", "i");
const _INSTANT_EXPLICIT_PATTERNS = [
  new RegExp("\\b(?:madarchod\\w*|maderchod\\w*|mdrchod|madrchd|mdrchd|maderchd)\\b", ""),
  new RegExp("\\b(?:bhenchod\\w*|behenchod\\w*|bhainchod\\w*|bhnchod\\w*|bhncd|bhenchd|behenchd)\\b", ""),
  new RegExp("\\b(?:bhosdi\\w*|bhosd\\w*|bhosad\\w*|bsdk|bhsdk|bhosdk)\\b", ""),
  new RegExp("\\b(?:chutiya\\w*|chutiye|chutiyapa|chutya|chtya|chutad|chutmar\\w*|chudwa\\w*|chudai|chodu|chodna|chodega|chodo)\\b", ""),
  new RegExp("\\b(?:gandu\\w*|gaandu\\w*|gaand\\w*|gandmara|gandmasti|gandfaad|gandfat\\w*)\\b", ""),
  new RegExp("\\b(?:lodu\\w*|lauda\\w*|laude\\w*|lavda\\w*|lavde\\w*|lund\\w*|lnd\\w*|lwda|lwde)\\b", ""),
  new RegExp("\\b(?:randi\\w*|raandi\\w*|randwa|randikhana|chinal|chinaal|chhinal)\\b", ""),
  new RegExp("\\b(?:bkl|mkc|tmkc|bkmkb|mkb|pkmkb|bklol)\\b", ""),
  new RegExp("\\b(?:haramzad\\w*|haraamzad\\w*|haramkhor\\w*|suar\\s*ki\\s*aulad|kutte\\s*ki\\s*aulad)\\b", ""),
  new RegExp("\\b(?:maa\\s*ki\\s*chut|teri\\s*maa\\s*ki\\s*(?:chut|gand|gaand)|behen\\s*ke\\s*lode|bhen\\s*ke\\s*lode|maa\\s*chuda\\w*|bhen\\s*chuda\\w*)\\b", ""),
  new RegExp("\\b(?:jhatu|jhaatu|jhantu|jhaantu|jhaat\\s*ke)\\b", ""),
  new RegExp("\\b(?:fuck\\w*|fuk\\w*|fck\\w*|fvck\\w*|phuck\\w*|motherfuck\\w*|mofo)\\b", ""),
  new RegExp("\\b(?:bitch\\w*|btch\\w*)\\b", ""),
  new RegExp("\\b(?:asshole\\w*|arsehole\\w*|bastard\\w*|cunt\\w*|whore\\w*|slut\\w*|dickhead\\w*|cocksuck\\w*)\\b", ""),
  new RegExp("\\b(?:suck\\s+my\\s+(?:dick|cock|balls)|eat\\s+my\\s+ass)\\b", ""),
  new RegExp("(?:मादरचोद|मदरचोद|बहनचोद|भेनचोद|भोसड़ी|भोसडी|भोसद|चूतिया|चूतिए|चूत|गांडू|गांड|लौड़ा|लौड़े|लंड|रंडी|हरामजाद|हरामखोर)", "")
];
const _INSTANT_CENSORED_RAW_RE = new RegExp("(?<!\\w)(?:f[\\*\\#\\@\\$\\!]{2,4}(?:k|ing|er|ed)?|f[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,3}(?:c?k|u?ck|k)|b[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}t?ch|c[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}nt|ch[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,3}t(?:i?ya|e)?|m[\\*\\#\\@\\$\\!\\\\_\\-]{1,2}c|b[\\*\\#\\@\\$\\!\\\\_\\-]{1,2}c|b[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}s[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}d[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}k|b[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}k[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}l|m[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}k[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}c|l[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}n?d|g[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}n?d(?:u)?|r[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,2}nd(?:i|y)|m[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,3}d[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}r[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}ch[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}d|bh[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,3}n[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}ch[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{0,2}d|bh[\\*\\#\\@\\$\\!\\/\\\\_\\-\\.]{1,3}sd(?:i|k|e)?)(?!\\w)", "i");
const _SLASH_SHORT_GALI_RE = new RegExp("(?<!\\w)(?:m\\s*[/\\\\*]+\\s*c|b\\s*[/\\\\*]+\\s*c)(?!\\w)", "i");
const _MATH_RATIO_RE = new RegExp("(?:a\\s*/\\s*b|c\\s*/\\s*d|=|Δ|delta|triangle|angle|ratio|side|line|prove|find|sin|cos|tan|cm|mm)", "i");
const _AI_SUSPICIOUS_RE = new RegExp("(?:\\b(?:mc|bc|mf|stfu|chut|chud|gand|lund|laud|lavd|rand|bsdk|bkl|mkc|harami|haraami|bakchod|chodu|chod|hijda|hijra|chakka|dick|cock|pussy|boobs|porn|nude|nanga|nangi|fck|fuk|fk|btch|cnt|dck|mthrfkr|mofo|bstrd)\\b|\\b(?:teri\\s+(?:maa|ma|bhen|behen|didi)|apni\\s+(?:maa|bhen|behen)|baap\\s+ko\\s+(?:bol|bhej)|maa\\s+behen)\\b|(?<!\\w)(?:m\\s+c|b\\s+c)(?!\\w)|(?<!\\w)[A-Za-z]{1,4}[\\*\\#]{2,}[A-Za-z0-9\\*\\#]{0,6}(?!\\w)|(?:हरामी|बकचोद|चोद|नंगा|नंगी|तेरी\\s+माँ|तेरी\\s+बहन))", "i");
const _AI_SYSTEM_PROMPT = "You are an ultra-strict HARD PROFANITY & GALI classifier for an Indian NEET/JEE student Telegram group (Hindi, Hinglish, and English).\n\nONLY mark abusive=true for GENUINE HARD PROFANITY / VULGAR GALI / SEXUAL SLURS / MAA-BEHEN ABUSE:\n- Hindi/Hinglish hard galis & their half/short/symbol-disguised forms: madarchod, bhenchod, bsdk, bkl, mkc, tmkc, chutiya, chut, chudai, lund, lauda, lodu, gandu, gaand, randi, haramzada, bc/mc used as gali (e.g. 'abe bc', 'tu mc hai', 'b/c', 'm*c'), maa-behen family insults ('teri maa ki', 'teri behen ki').\n- English hard slurs & censored forms: fuck, f***, motherfucker, bitch, asshole, bastard, cunt, whore, slut, dick, cock, pussy, stfu.\n\nSTRICT ZERO-FALSE-POSITIVE RULE (MUST return abusive=false):\n1) Normal everyday Indian teasing & mild banter is 100% ALLOWED — NEVER flag: pagal, paagal, pagli, bewakoof, nalayak, gadha, ullu, idiot, stupid, dumb, bakwas, chup, shut up, mental, psycho, loser, noob, buddhu, dhakkan, kamina, kutta, saala, sale, damn, hell, crap, wtf, shit, bullshit!\n2) ALL academic/NEET/JEE science/math terms MUST return abusive=false: Q=mcΔT, E=mc², triangle ABC, side BC, 200 BC, MCQ, cockroach, sex chromosomes, sexual reproduction, homozygous, titration, class, pass, analysis, a/b = b/c.\n\nReply ONLY with strict JSON (no markdown, no extra text): {\"abusive\": true/false, \"confidence\": 0-100, \"reason\": \"short 3-5 word reason\"}";
const _BANLIST_AUDIT_PROMPT = "You are auditing a manual banned_words list for an Indian NEET/JEE Telegram group that ALREADY has a 2-layer Smart AI Profanity Guard enabled.\nFor each input word/phrase, classify it into EXACTLY ONE category:\n- \"ai_covered\": ANY Hindi/Hinglish/English/Devanagari cuss word, hard gali, vulgar/sexual slur, or obfuscated/short form (because the Smart AI Profanity Guard ALREADY auto-detects these!).\n- \"not_abuse\": ANY casual teasing, mild insult, everyday Hinglish/English banter, or normal word (e.g. pagal, bewakoof, nalayak, gadha, idiot, stupid, bakwas, chup, saala, kutta, kamina, chomu, chapri, nibba, mental, loser, wtf, shit, bullshit, study words, normal words) — MUST BE REMOVED.\n- \"keep\": ONLY genuinely harmful non-profane spam/scam/competitor keywords that are NOT casual words and NOT standard profanity.\n\nReply ONLY with strict JSON mapping each exact input string to \"ai_covered\", \"not_abuse\", or \"keep\". Example: {\"pagal\": \"not_abuse\", \"madarchod\": \"ai_covered\", \"telegram_scam_promo\": \"keep\"}";

const globally = pattern => new RegExp(pattern.source, pattern.flags + 'g');
const strip = raw => String(raw || '').normalize('NFKC').replace(globally(_INVISIBLE_RE), '').replace(/\p{Mn}/gu, char => char.codePointAt(0) < 0x900 ? '' : char);
const noUrls = raw => strip(raw).replace(globally(_URL_RE), ' ');
const space = raw => raw.trim().replace(/\s+/g, ' ');
const join = raw => (raw.match(/[A-Za-z0-9@$!]/g) || []).join('');
const fold = raw => raw.toLowerCase().replaceAll('ß', 'ss').replaceAll('ς', 'σ');
const word = (raw, text) => new RegExp(`(?<![\\p{L}\\p{N}_])${raw.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![\\p{L}\\p{N}_])`, 'u').test(text);

function normalize(raw) {
  const base = noUrls(raw);
  const collapsed = base
    .replace(/(?<!\w)[A-Za-z](?:\s*[/*._~^#\\-]+\s*[A-Za-z0-9@$!])+(?!\w)/g, join)
    .replace(/(?<!\w)[A-Za-z]{2}(?:\s+[A-Za-z]){2,}(?!\w)/g, join)
    .replace(/(?<!\w)(?:[A-Za-z]\s+){2,}[A-Za-z](?!\w)/g, join);
  const tokens = collapsed.match(/[A-Za-z0-9@$!+|/*._~^#\\-]+|[\u0900-\u097F]+/g) || [];
  const deobf = tokens.map(token => {
    const lower = token.toLowerCase();
    if (_SAFE_SLASH_RE.test(lower) || !/[a-z]/.test(lower)) return lower;
    return lower.replace(/[/*._~^#`'"-]+/g, '').replace(/[0134578@$!+|]/g, char => _LEET_MAP[char]);
  }).filter(Boolean).join(' ');
  return [space(base).toLowerCase(), deobf, deobf.replace(/(.)\1+/gu, '$1')];
}

export function matchManual(text, words) {
  const [plain, deobf, squashed] = normalize(text);
  for (const item of words) {
    const raw = item.trim();
    if (!raw) continue;
    if (word(fold(raw), plain)) return item;
    const [, token, short] = normalize(raw);
    if (token.length >= 2 && word(token, deobf)) {
      if (token.length <= 2 && _STUDY_CONTEXT_RE.test(plain)) continue;
      return item;
    }
    if (short.length >= 4 && word(short, squashed)) return item;
  }
  return words.find(item => item && word(fold(item), fold(text)));
}

export function instantProfanity(text) {
  if (text.trim().length < 2) return false;
  const raw = noUrls(text);
  const censored = raw.match(_INSTANT_CENSORED_RAW_RE)?.[0]?.trim();
  if (censored && !_SAFE_SLASH_RE.test(censored) && !(['b.c', 'm.c', 'b/c', 'm/c'].includes(censored.toLowerCase()) && _MATH_RATIO_RE.test(raw))) return true;
  if (_SLASH_SHORT_GALI_RE.test(raw) && !_MATH_RATIO_RE.test(raw) && !_STUDY_CONTEXT_RE.test(raw)) return true;
  const [, deobf, short] = normalize(raw);
  const study = globally(_STUDY_CONTEXT_RE);
  const regular = deobf.replace(study, ' '), squashed = short.replace(study, ' ');
  return _INSTANT_EXPLICIT_PATTERNS.some(regex => regex.test(regular) || (squashed.match(regex)?.[0].length || 0) >= 4);
}

function suspicious(text) {
  const cleaned = noUrls(text).replace(globally(_STUDY_CONTEXT_RE), ' ').replace(globally(_CASUAL_BANTER_RE), ' ');
  const probe = cleaned.trim().split(/\s+/).filter(token => !_SAFE_SLASH_RE.test(token.replace(/^[.,;:!?()[\]]+|[.,;:!?()[\]]+$/g, ''))).join(' ');
  return probe.length >= 2 && _AI_SUSPICIOUS_RE.test(probe);
}

export function aiJson(raw) {
  const json = String(raw || '').match(/\{[\s\S]*\}/)?.[0];
  try { return JSON.parse(json); } catch { return null; }
}

export async function aiProfanity(text) {
  if (!suspicious(text)) return false;
  const prompt = space(noUrls(text)).slice(0, 400);
  const key = 'phase4:profanity:' + [...prompt.slice(0, 25)].map(char => char.codePointAt(0).toString(36)).join('-');
  const saved = await cache.get(key).catch(() => null);
  if (saved?.prompt === prompt) return saved.abusive === true && Number(saved.confidence) >= 92;
  const ai = await askElishaAi({ prompt, systemPromptOverride: _AI_SYSTEM_PROMPT, maxTokens: 100 }).catch(() => null);
  const result = aiJson(ai?.text);
  if (!result) return false;
  await cache.set(key, { ...result, prompt }, { ttl: 600 }).catch(() => {});
  return result.abusive === true && Number(result.confidence) >= 92;
}

export async function auditWords(words) {
  const result = { ai_covered: [], not_abuse: [], keep: [] };
  const unknown = [];
  for (const item of words) {
    const [plain, deobf] = normalize(item);
    if (instantProfanity(item) || suspicious(item)) result.ai_covered.push(item);
    else if ([item, plain, deobf].some(text => _CASUAL_BANTER_RE.test(text)) || _STUDY_CONTEXT_RE.test(item) || _SAFE_SLASH_RE.test(item)) result.not_abuse.push(item);
    else unknown.push(item);
  }
  for (let offset = 0; offset < unknown.length; offset += 40) {
    const batch = unknown.slice(offset, offset + 40);
    const response = await askElishaAi({ prompt: JSON.stringify(batch), systemPromptOverride: _BANLIST_AUDIT_PROMPT, maxTokens: 700 }).catch(() => null);
    const verdict = aiJson(response?.text);
    for (const item of batch) {
      const category = verdict?.[item];
      result[Object.hasOwn(result, category) ? category : 'keep'].push(item);
    }
  }
  return result;
}
