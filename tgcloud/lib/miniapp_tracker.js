import { kv, fetch } from 'sdk';
import { getIstParts, getEnv } from './config.js';
import { YAKEEN_TESTS } from './yakeen_planner.js';

// Legacy v55 catalog from app/services/miniapp_tracker_v55.py.
const BATCH_PRESETS = [
  {"key": "yakeen2", "name": "Yakeen 2.0 2027", "tag": "LIVE", "color": "#ec4899", "dot": "🩷", "desc": "Flagship Dropper NEET 2027 · Full PCBZ + 30 Tests"},
  {"key": "yakeen3", "name": "Yakeen NEET 3.0 2027", "tag": "LIVE", "color": "#0ea5e9", "dot": "🩵", "desc": "Dropper NEET 2027 · Structured Fast-Track"},
  {"key": "yakeen4", "name": "Yakeen NEET 4.0 2027", "tag": "LIVE", "color": "#10b981", "dot": "💚", "desc": "Dropper NEET 2027 · Crisp 21-Test Planner"},
  {"key": "abhiyaan700", "name": "Abhiyaan 700+ (NEET 2027)", "tag": "LIVE", "color": "#f59e0b", "dot": "🧡", "desc": "High-Score Ranker Batch · 700+ Target"},
  {"key": "neet360_12", "name": "NEET 360 (Class 12th & Dropper)", "tag": "RECORDED", "color": "#6366f1", "dot": "💜", "desc": "Complete Recorded Library · Go at Your Own Pace"},
  {"key": "neet360_11", "name": "NEET 360 (Class 11th)", "tag": "RECORDED", "color": "#8b5cf6", "dot": "💙", "desc": "Class 11 Foundation Recorded Lectures & DPPs"},
  {"key": "custom_manual", "name": "My Custom Study Plan", "tag": "MANUAL", "color": "#14b8a6", "dot": "✨", "desc": "100% Manual Planner · Add Your Own Chapters & Tasks"}
];
const SUBJECT_META = [
  {"key": "physics", "name": "Physics", "icon": "⚡", "color": "#6366f1", "teachers": [{"id": "mr_sir", "name": "MR Sir", "style": "Concept + Med-Easy Tricks"}, {"id": "saleem_sir", "name": "Saleem Sir", "style": "Deep Visualization"}, {"id": "rajwant_sir", "name": "Rajwant Sir", "style": "Problem Solving Pro"}, {"id": "tanuj_sir", "name": "Tanuj Bansal Sir", "style": "Crisp NEET Focus"}, {"id": "self_phy", "name": "Self / Custom Teacher", "style": "Manual Pace"}]},
  {"key": "botany", "name": "Botany", "icon": "🌿", "color": "#10b981", "teachers": [{"id": "vipin_sir", "name": "Vipin Sharma Sir", "style": "NCERT Line-by-Line"}, {"id": "rupesh_sir", "name": "Rupesh Chaudhary Sir", "style": "Diagram & Concept"}, {"id": "archana_mam", "name": "Archana Rathi Ma'am", "style": "Structured Notes"}, {"id": "self_bot", "name": "Self / Custom Teacher", "style": "Manual Pace"}]},
  {"key": "zoology", "name": "Zoology", "icon": "🫀", "color": "#ec4899", "teachers": [{"id": "samapti_mam", "name": "Samapti Sinha Ma'am", "style": "Crystal Clear Physiology"}, {"id": "akanksha_mam", "name": "Dr. Akanksha Ma'am", "style": "NCERT Mastery"}, {"id": "sujeet_sir", "name": "Sujeet Tripathi Sir", "style": "High-Yield NEET"}, {"id": "self_zoo", "name": "Self / Custom Teacher", "style": "Manual Pace"}]},
  {"key": "physical_chem", "name": "Physical Chemistry", "icon": "⚗️", "color": "#f59e0b", "teachers": [{"id": "sudhanshu_sir", "name": "Sudhanshu Kumar Sir", "style": "Fast Numericals"}, {"id": "amit_sir", "name": "Amit Mahajan Sir", "style": "MIT Shortcuts"}, {"id": "deepak_sir", "name": "Deepak Vashisth Sir", "style": "Formula Clarity"}, {"id": "self_pc", "name": "Self / Custom Teacher", "style": "Manual Pace"}]},
  {"key": "organic_chem", "name": "Organic Chemistry", "icon": "🧪", "color": "#8b5cf6", "teachers": [{"id": "pankaj_sir", "name": "Pankaj Sijairya Sir", "style": "Reaction Mechanisms"}, {"id": "yogesh_sir", "name": "Yogesh Jain Sir", "style": "GOC & NCERT Focus"}, {"id": "skc_sir", "name": "Shubh Karan Sir", "style": "Stepwise Organic"}, {"id": "self_oc", "name": "Self / Custom Teacher", "style": "Manual Pace"}]},
  {"key": "inorganic_chem", "name": "Inorganic Chemistry", "icon": "💎", "color": "#0ea5e9", "teachers": [{"id": "mohit_sir", "name": "Mohit Dadheech Sir", "style": "NCERT Trends & Tricks"}, {"id": "om_sir", "name": "Kunwar Om Pandey Sir", "style": "Bonding & Block Master"}, {"id": "hitesh_sir", "name": "Hitesh Sopra Sir", "style": "Crisp Inorganic"}, {"id": "self_ioc", "name": "Self / Custom Teacher", "style": "Manual Pace"}]}
];
const DEFAULT_CHAPTER_CATALOG = {
  physics: [["Basic Maths & Calculus (Mathematical Tools)", 9, 6, 95], ["Vectors", 6, 4, 95], ["Units and Measurements", 5, 4, 90], ["Motion in a Straight Line", 8, 6, 95], ["Motion in a Plane", 7, 5, 95], ["Laws of Motion", 10, 7, 95], ["Work, Energy and Power", 8, 6, 95], ["Centre of Mass and System of Particles", 8, 6, 95], ["Rotational Motion", 12, 8, 100], ["Gravitation", 6, 4, 90], ["Mechanical Properties of Solids", 4, 3, 90], ["Mechanical Properties of Fluids", 8, 6, 95], ["Thermal Properties of Matter", 6, 4, 90], ["Kinetic Theory & Thermodynamics", 9, 6, 95], ["Oscillations (SHM)", 7, 5, 95], ["Waves", 7, 5, 95], ["Electric Charges and Fields", 9, 6, 95], ["Electrostatic Potential and Capacitance", 10, 7, 95], ["Current Electricity", 10, 7, 95], ["Moving Charges and Magnetism", 9, 6, 95], ["Magnetism and Matter", 4, 3, 85], ["Electromagnetic Induction", 7, 5, 95], ["Alternating Current", 6, 4, 90], ["Electromagnetic Waves", 3, 2, 80], ["Ray Optics and Optical Instruments", 12, 8, 95], ["Wave Optics", 7, 5, 90], ["Dual Nature of Radiation and Matter", 4, 3, 85], ["Atoms & Nuclei", 6, 4, 90], ["Semiconductor Electronics", 7, 5, 90]],
  botany: [["Cell - The Unit of Life", 8, 6, 90], ["Cell Cycle and Cell Division", 6, 4, 90], ["The Living World", 3, 2, 85], ["Biological Classification", 7, 5, 90], ["Plant Kingdom", 7, 5, 90], ["Morphology of Flowering Plants", 8, 6, 90], ["Anatomy of Flowering Plants", 6, 4, 90], ["Photosynthesis in Higher Plants", 7, 5, 95], ["Respiration in Plants", 5, 4, 90], ["Plant Growth and Development", 5, 3, 85], ["Sexual Reproduction in Flowering Plants", 8, 6, 90], ["Principles of Inheritance and Variation", 10, 7, 95], ["Molecular Basis of Inheritance", 11, 8, 95], ["Microbes in Human Welfare", 3, 2, 80], ["Organisms and Populations", 4, 3, 85], ["Ecosystem", 4, 3, 85], ["Biodiversity and Conservation", 3, 2, 80]],
  zoology: [["Structural Organization in Animals (Tissues & Frog)", 8, 6, 90], ["Breathing and Exchange of Gases", 6, 4, 90], ["Body Fluids and Circulation", 7, 5, 90], ["Excretory Products and their Elimination", 6, 4, 90], ["Locomotion and Movement", 6, 4, 90], ["Neural Control and Coordination", 7, 5, 90], ["Chemical Coordination and Integration", 6, 4, 90], ["Animal Kingdom", 9, 6, 95], ["Biomolecules", 7, 5, 95], ["Human Reproduction", 8, 6, 95], ["Reproductive Health", 4, 3, 85], ["Human Health and Disease", 7, 5, 90], ["Biotechnology - Principles and Processes", 6, 4, 90], ["Biotechnology and its Applications", 4, 3, 85], ["Evolution", 6, 4, 90]],
  physical_chem: [["Some Basic Concepts of Chemistry (Mole Concept)", 9, 6, 95], ["Redox Reactions", 5, 4, 90], ["Solutions", 8, 6, 95], ["Thermodynamics & Thermochemistry", 10, 7, 95], ["Chemical Equilibrium", 6, 4, 90], ["Ionic Equilibrium", 9, 6, 95], ["Electrochemistry", 9, 6, 95], ["Chemical Kinetics", 7, 5, 90], ["Structure of Atom", 9, 6, 95]],
  organic_chem: [["IUPAC Nomenclature", 6, 4, 90], ["Isomerism (Structural & Stereo)", 8, 6, 95], ["General Organic Chemistry (GOC)", 12, 8, 95], ["Hydrocarbons", 10, 7, 95], ["Haloalkanes and Haloarenes", 7, 5, 90], ["Alcohols, Phenols and Ethers", 8, 6, 90], ["Aldehydes, Ketones and Carboxylic Acids", 10, 7, 95], ["Amines", 6, 4, 90], ["Biomolecules (Organic)", 5, 3, 85], ["Purification & Practical Organic Chemistry", 4, 3, 85]],
  inorganic_chem: [["Classification of Elements & Periodicity", 6, 4, 90], ["Chemical Bonding and Molecular Structure", 12, 8, 95], ["Coordination Compounds", 9, 6, 95], ["The p-Block Elements", 7, 5, 90], ["The d- and f-Block Elements", 6, 4, 90], ["Salt Analysis & Practical Inorganic", 4, 3, 85]]
};
const DEFAULT_WEEK_MAP = {
  mon: ["physics", "botany", "physical_chem"],
  tue: ["physics", "zoology", "organic_chem"],
  wed: ["physics", "botany", "inorganic_chem"],
  thu: ["physics", "zoology", "physical_chem"],
  fri: ["physics", "botany", "organic_chem"],
  sat: ["physics", "zoology", "inorganic_chem"],
  sun: ["physics", "botany", "zoology"]
};

const chapters = Object.fromEntries(Object.entries(DEFAULT_CHAPTER_CATALOG).map(([s, rows]) =>
  [s, rows.map(([name, lectures, dpps, lec_min], i) => ({ id: `${s}_ch_${i+1}`, name, lectures, dpps,
    lec_min, dpp_min: 45, selected: true, done_lectures: 0, done_dpps: 0 }))]));
const catalog = { ok: true, batches: BATCH_PRESETS, subjects: SUBJECT_META, chapters, default_week: DEFAULT_WEEK_MAP };
const day = n => getIstParts(new Date(Date.now() + n*86400000)).dayKey;
const duration = n => `${Math.floor(n/60)}h ${n%60}m`;
const fail = error => ({ ok: false, error });
const clamp = (n,min,max) => Math.min(max, Math.max(min, Number(n) || 0));

function view(plan, pw_sync) {
  const today = day(0), pending = [], subject_cards = [];
  const totals = { total_chapters: 0, done_chapters: 0, total_lectures: 0, done_lectures: 0, total_dpps: 0, done_dpps: 0 };
  let remaining = 0, watched = 0;
  const done = new Set(Object.keys(plan.completed));
  for (const s of plan.subjects) {
    const info = SUBJECT_META.find(m => m.key === s);
    const card = { ...info, teacher: plan.teachers[s] || info.teachers?.[0]?.name, total_items: 0, done_items: 0, remaining_min: 0 };
    for (const ch of plan.chapters[s]) {
      if (ch.selected === false) continue;
      totals.total_chapters++;
      let complete = true;
      for (const kind of ['lec','dpp']) {
        const field = kind === 'lec' ? 'lectures' : 'dpps';
        const raw = Number(ch[kind+'_min']) || (kind === 'lec' ? 90 : 45);
        const min = kind === 'lec' ? Math.ceil(raw/plan.speed)+plan.notes_min : raw;
        for (let j = 1; j <= clamp(ch[field],0,60); j++) {
          const id = `${ch.id}:${kind}:${j}`;
          totals['total_'+field]++; card.total_items++;
          if (done.has(id) || j <= ch['done_'+field]) {
            totals['done_'+field]++; card.done_items++; watched += min;
          } else {
            complete = false; remaining += min; card.remaining_min += min;
            pending.push({ id, subject_key: s, subject_name: info.name, subject_icon: info.icon, subject_color: info.color,
              chapter_id: ch.id, chapter_name: ch.name, teacher: card.teacher, kind: kind === 'lec' ? 'LECTURE' : 'DPP',
              title: `${kind === 'lec' ? 'Lecture' : 'DPP'} ${j} : ${ch.name}`,
              eff_min: min, raw_min: raw, duration_label: duration(min), due: plan.moved[id] || today });
          }
        }
      }
      if (complete) totals.done_chapters++;
    }
    card.percent = Math.round(100*card.done_items/Math.max(1,card.total_items));
    subject_cards.push(card);
  }
  const budget = Math.max(1, plan.daily_hours*60-plan.revision_min);
  const onBreak = d => plan.breaks.find(b => b.from_date <= d && b.to_date >= d);
  const used = new Set();
  function queue(date) {
    if (onBreak(date)?.kind === 'break') return [];
    const key = ['sun','mon','tue','wed','thu','fri','sat'][new Date(date).getUTCDay()];
    const preferred = plan.week_map[key] || [];
    const subjects = [...new Set([...preferred, ...plan.subjects])];
    const rows = subjects.map(s => pending.filter(q => q.subject_key === s && q.due <= date && !used.has(q.id)));
    const out = [];
    let left = budget;
    while (rows.some(row => row.length) && left > 0) {
      for (const row of rows) {
        const item = row.shift();
        if (!item || (out.length && left < item.eff_min)) continue;
        out.push(item); used.add(item.id); left -= item.eff_min;
      }
    }
    return out;
  }
  const today_queue = queue(today), tomorrow_queue = queue(day(1));
  const left = today_queue.reduce((n,x) => n+x.eff_min,0);
  const tests = YAKEEN_TESTS.map(t => ({ ...t, id: t.name, taken: plan.completed_tests.includes(t.name) }));
  const total_items = totals.total_lectures + totals.total_dpps, done_items = totals.done_lectures + totals.done_dpps;
  const est_days_needed = Math.ceil(remaining/budget);
  return { ...plan, today_iso: today, today_break: onBreak(today) || null, today_queue, tomorrow_queue, subject_cards,
    today_left_min: left, today_left_label: duration(left), today_total_label: duration(budget),
    today_done_count: Object.values(plan.completed).filter(d => d === today).length,
    est_days_needed, on_track: est_days_needed <= plan.target_days, projected_finish_label: day(est_days_needed),
    course_summary: { ...totals, total_items, done_items, percent: Math.round(100*done_items/Math.max(1,total_items)),
      watched_hours: Math.round(watched/6)/10, remaining_label: duration(remaining) },
    tests, tests_taken_count: tests.filter(t => t.taken).length, next_test: tests.find(t => t.date >= today && !t.taken) || null, pw_sync };
}

async function pw(action, uid, body, state) {
  const key = `elisha:pw_link:${uid}`;
  const stored = await kv.get(key);
  let token = '', phone = '';
  const org = '5eb393ee95fab7468a79d189';
  async function request(path, params) {
    const resp = await fetch('https://api.penpencil.co'+path, params);
    const json = await resp.json();
    if (!resp.ok || json.success === false) throw new Error('PW request rejected');
    return json.data ?? json;
  }
  try {
    if (action === 'sync-now') { token = stored?.token; phone = stored?.phone; }
    else if (action === 'link-token') token = String(body.token || '').replace(/^Bearer\s+/i,'').trim();
    else if (action === 'send-otp' || action === 'verify-otp') {
      const client_id = await getEnv('PW_CLIENT_ID'), client_secret = await getEnv('PW_CLIENT_SECRET');
      if (!client_id || !client_secret) return fail('PW OAuth client is not configured.');
      phone = String(body.phone || '').replace(/\D/g,'').replace(/^91(?=\d{10}$)/,'');
      if (!/^[6-9]\d{9}$/.test(phone)) return fail('Invalid phone number.');
      const fields = { username: phone, countryCode: '+91', organizationId: org };
      const challenge = `elisha:pw_otp:${uid}`;
      if (action === 'send-otp') {
        if (!await kv.add(challenge,phone,{ttl:120})) return fail('Please wait before requesting a new OTP.');
        await request('/v1/users/get-otp?smsType=0&retry=true', { method: 'POST',
          headers: { 'Content-Type':'application/json' }, body: JSON.stringify(fields) });
        return { ok: true, phone, message: 'OTP sent.' };
      }
      const otp = String(body.otp || '');
      if (!/^\d{4,8}$/.test(otp) || await kv.get(challenge) !== phone ||
          await kv.incr(challenge+':attempts',1,{ttl:120}) > 4) return fail('Invalid or expired OTP request.');
      const form = { ...fields, otp, client_id, client_secret, grant_type: 'password' };
      const data = await request('/v3/oauth/token', { method: 'POST', headers: { 'Content-Type':'application/x-www-form-urlencoded' },
        body: Object.entries(form).map(([k,v]) => k+'='+encodeURIComponent(v)).join('&') });
      token = data.access_token || data.token;
      await kv.delete(challenge);
    } else return fail('Unknown PW action.');
    if (!token || token.length < 20 || /[\r\n]/.test(token)) return fail('Connect a valid PW account first.');
    const headers = { Authorization: 'Bearer '+token };
    const me = await request('/v1/users/self', { headers });
    const rows = await request('/v1/batches/my-batches?mode=1&limit=30&page=1', { headers });
    const batches = rows.slice(0,25).map(b => {
      const n = b.name.toLowerCase();
      const y = n.match(/yakeen.*([234])\.0/);
      const mapped_key = y ? 'yakeen'+y[1] : n.includes('abhiyaan') ? 'abhiyaan700'
        : n.includes('360') ? (n.includes('11') ? 'neet360_11' : 'neet360_12') : 'custom_manual';
      return { pw_id: b._id || b.id, name: b.name, mapped_key };
    });
    const pw_user_name = [me.firstName,me.lastName].filter(Boolean).join(' ');
    const info = { linked: true, phone, pw_user_name, batches, last_sync_at: new Date().toISOString() };
    await kv.set(key, { token, phone, info }, { ttl: 86400*30 });
    return { ok: true, pw_user_name, batches, batch_keys: [...new Set(batches.map(b => b.mapped_key))], state: state(info) };
  } catch { return fail('PW could not verify the account or retrieve batches.'); }
}

export async function handleTracker(action, method, uid, body) {
  const key = `elisha:tracker55:${uid}`;
  const prev = await kv.get(key);
  const data = prev ? JSON.parse(JSON.stringify(prev)) : { plans: [], active: '' };
  const { plans } = data;
  const state = pw_sync => {
    const active = plans.find(p => p.id === data.active);
    return { ok: true, catalog, pw_sync, has_planner: Boolean(active), active_planner: active ? view(active,pw_sync) : null,
      planners: plans.map(({ id,name,source,batch_keys }) => ({ id,name,source,batch_keys,is_active: id === data.active })) };
  };
  if (action === 'state' && method !== 'GET' || action !== 'state' && method !== 'POST') return fail('Invalid tracker method.');
  if (action.startsWith('pw/')) return pw(action.slice(3),uid,body,state);
  const link = (await kv.get(`elisha:pw_link:${uid}`))?.info || { linked: false, phone: '', pw_user_name: '', batches: [], last_sync_at: '' };
  if (action === 'state') return state(link);
  let p = plans.find(v => v.id === (body.planner_id || data.active));
  if (action === 'planner/save') {
    if (!body.planner_id) {
      p = { id: 'p'+Date.now().toString(36)+plans.length, completed: {}, moved: {}, breaks: [], completed_tests: [] };
      plans.push(p);
    }
    if (!p) return fail('Planner not found.');
    const subjects = SUBJECT_META.map(s => s.key).filter(k => !body.subjects?.length || body.subjects.includes(k));
    if (!subjects.length) return fail('Choose a valid subject.');
    Object.assign(p, { name: String(body.name || 'My Study Plan').slice(0,64), subjects, batch_keys: body.batch_keys || ['yakeen2'],
      source: body.source || 'manual', teachers: body.teachers || {}, speed: clamp(body.speed || 1.5,1,2),
      notes_min: clamp(body.notes_min,0,90), revision_min: clamp(body.revision_min ?? 30,0,240),
      daily_hours: clamp(body.daily_hours || 9,2,16), target_days: clamp(body.target_days || 120,7,730),
      week_map: body.week_map || DEFAULT_WEEK_MAP, chapters: {} });
    for (const s of subjects) p.chapters[s] = (body.chapters?.[s]?.length ? body.chapters[s] : chapters[s])
      .slice(0,60).map((ch,i) => ({ ...ch, id: ch.id || `${s}_ch_${i+1}` }));
    data.active = p.id;
  } else if (!p) return fail('Planner not found.');
  else if (action === 'planner/switch') data.active = p.id;
  else if (action === 'planner/patch') {
    for (const k of ['week_map','subject_pace','name','daily_hours','revision_min','target_days']) if (body[k] != null) p[k] = body[k];
    if (body.add_break) p.breaks.push({ ...body.add_break, id: 'b'+Date.now(), kind: body.add_break.kind || 'break' });
    if (body.remove_break_id) p.breaks = p.breaks.filter(b => b.id !== body.remove_break_id);
    if (body.toggle_test_id) {
      const set = new Set(p.completed_tests);
      if (!set.delete(body.toggle_test_id)) set.add(body.toggle_test_id);
      p.completed_tests = [...set];
    }
    const ch = body.add_custom_chapter || body.update_subject_chapters;
    if (ch && p.subjects.includes(ch.subject_key)) {
      if (body.add_custom_chapter) p.chapters[ch.subject_key].push({ ...ch, id: 'c'+Date.now() });
      else if (Array.isArray(ch.chapters)) p.chapters[ch.subject_key] = ch.chapters;
    }
  } else if (['item/toggle','item/move','day/complete-all'].includes(action)) {
    const ids = action === 'day/complete-all' ? body.item_ids || view(p,link).today_queue.map(q => q.id) : [body.item_id];
    const all = Object.values(p.chapters).flat();
    for (const id of ids) {
      const match = String(id).match(/^(.+):(lec|dpp):([1-9]\d*)$/);
      if (!match || !all.some(c => c.id === match[1] && +match[3] <= c[match[2] === 'lec' ? 'lectures' : 'dpps'])) return fail('Invalid planner item.');
      if (action === 'item/move') p.moved[id] = day(clamp(body.days_ahead || 1,1,365));
      else if (body.done === false) delete p.completed[id];
      else p.completed[id] = day(0);
    }
  } else return fail('Unknown tracker action.');
  const saved = await kv.compareAndSwap(key,prev,data).catch(() => null);
  return saved?.ok ? state(link) : fail('Planner changed or exceeded storage. Refresh and retry.');
}

