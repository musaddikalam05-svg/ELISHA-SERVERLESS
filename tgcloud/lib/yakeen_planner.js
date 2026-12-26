import { api } from './tg_api.js';
import { escapeHtml, getIstParts, safeSlice } from './config.js';

export const YAKEEN_TESTS = [{"date": "2026-07-19", "name": "NEET-1", "type": "Part Test", "physics": ["Basic Maths & Calculus (Mathematical Tools)"], "chemistry": ["Some Basic Concept of Chemistry"], "botany": ["Cell - The Unit of Life"], "zoology": ["Structural Organization in Animals"]}, {"date": "2026-08-02", "name": "NEET-2", "type": "Part Test", "physics": ["Vectors"], "chemistry": ["Some Basic Concept of Chemistry"], "botany": ["Cell - The Unit of Life"], "zoology": ["Structural Organization in Animals", "Cell Junctions", "Connective Tissue", "Muscular Tissue", "Nervous Tissue", "FROG"]}, {"date": "2026-08-16", "name": "Rank Booster Test-1", "type": "Part Test", "physics": ["Basic Maths & Calculus (Mathematical Tools)", "Vectors"], "chemistry": ["Some Basic Concept of Chemistry"], "botany": ["Cell - The Unit of Life"], "zoology": ["Structural Organization in Animals"]}, {"date": "2026-08-30", "name": "NEET-3", "type": "Part Test", "physics": ["Units and Measurements", "Motion in a straight line"], "chemistry": ["Redox Reaction", "Solutions", "Thermodynamics & Thermochemistry"], "botany": ["Cell Cycle and Cell Division", "The Living World"], "zoology": ["Breathing and Exchange of Gases"]}, {"date": "2026-09-13", "name": "NEET-4", "type": "Part Test", "physics": ["Motion in a plane"], "chemistry": ["Chemical Equilibrium", "Ionic Equilibrium"], "botany": ["Biological Classification"], "zoology": ["Body Fluids and Circulation"]}, {"date": "2026-09-27", "name": "Rank Booster Test-2", "type": "Part Test", "physics": ["Basic Maths & Calculus (Mathematical Tools)", "Vectors", "Units and Measurements", "Motion in a straight line", "Motion in a plane"], "chemistry": ["Some Basic Concept of Chemistry", "Redox Reaction", "Solutions", "Thermodynamics & Thermochemistry", "Chemical Equilibrium", "Ionic Equilibrium"], "botany": ["Cell - The Unit of Life", "Cell Cycle and Cell Division", "The Living World", "Biological Classification"], "zoology": ["Structural Organization in Animals", "Breathing and Exchange of Gases", "Body Fluids and Circulation"]}, {"date": "2026-10-04", "name": "AITS-1", "type": "Part Test", "physics": ["Mathematical Tools", "Motion in a Straight Line", "Motion in a Plane"], "chemistry": ["Some Basic Concepts of Chemistry", "Redox Reactions"], "botany": ["Cell - the unit of life"], "zoology": ["Structural Organization in Animals (including Frog & cockroach)"]}, {"date": "2026-10-18", "name": "NEET-5", "type": "Part Test", "physics": ["Laws of motion", "Work, energy and power", "Centre of mass and System of Particles"], "chemistry": ["Electrochemistry", "Chemical Kinetics", "Structure of Atom"], "botany": ["Plant Kingdom", "Morphology of Flowering Plants"], "zoology": ["Excretory Products & their Elimination", "Locomotion & Movement"]}, {"date": "2026-11-01", "name": "AITS-2", "type": "Part Test", "physics": ["Units and Measurements", "Laws of Motion", "Work, Energy and Power", "Centre of Mass & System of Particles"], "chemistry": ["Stucture of Atom", "Thermodynamics & Thermochemistry"], "botany": ["Cell Cycle and Cell Division"], "zoology": ["Breathing and Exchange of Gases", "Body Fluids and Circulation"]}, {"date": "2026-11-22", "name": "NEET-6", "type": "Part Test", "physics": ["Rotational Motion", "Gravitation", "Mechanical Properties of Solids"], "chemistry": ["Classification of Elements and Periodicity in Properties", "Chemical Bonding and Molecular Structure"], "botany": ["Anatomy of Flowering Plants", "Respiration in Plants"], "zoology": ["Neural Control & Coordination", "Chemical Coordination & Integration"]}, {"date": "2026-12-27", "name": "Rank Booster Test-3", "type": "Part Test", "physics": ["Basic Maths & Calculus (Mathematical Tools)", "Vectors", "Units and Measurements", "Motion in a straight line", "Motion in a plane", "Laws of motion", "Work, energy and power", "Centre of mass and System of Particles", "Rotational Motion", "Gravitation", "Mechanical Properties of Solids"], "chemistry": ["Some Basic Concept of Chemistry", "Redox Reaction", "Solutions", "Thermodynamics & Thermochemistry", "Chemical Equilibrium", "Ionic Equilibrium", "Electrochemistry", "Chemical Kinetics", "Structure of Atom", "Classification of Elements and Periodicity in Properties", "Chemical Bonding and Molecular Structure"], "botany": ["Cell - The Unit of Life", "Cell Cycle and Cell Division", "The Living World", "Biological Classification", "Plant Kingdom", "Morphology of Flowering Plants", "Anatomy of Flowering Plants", "Respiration in Plants"], "zoology": ["Structural Organization in Animals", "Breathing and Exchange of Gases", "Body Fluids and Circulation", "Excretory Products & their Elimination", "Locomotion & Movement", "Neural Control & Coordination", "Chemical Coordination & Integration"]}, {"date": "2026-12-12", "name": "AITS-3", "type": "Part Test", "physics": ["Rotational motion", "Mechanical Properties of Solids"], "chemistry": ["Equilibrium"], "botany": ["The Living world", "Biological Classification"], "zoology": ["Excretory Products and their Elimination", "Locomotion and Movement"]}, {"date": "2027-01-10", "name": "NEET-7", "type": "Part Test", "physics": ["Mechanical Properties of Fluids", "Thermal Properties of matter", "Kinetic Theory", "Thermodynamics", "Oscillations", "Waves", "Electric Charges and Fields"], "chemistry": ["Organic Chemistry: Some Basic principles and Techniques (IUPAC Naming)", "Organic Chemistry: Some Basic principles and Techniques (Isomerism)", "Organic Chemistry: Some Basic principles and Techniques (GOC)", "Hydrocarbon"], "botany": ["Photosynthesis in Higher Plants", "Plant Growth and Development", "Sexual Reproduction in Flowering Plant"], "zoology": ["Animal Kingdom", "Biomolecules", "Human Reproduction"]}, {"date": "2027-01-17", "name": "AITS-4", "type": "Part Test", "physics": ["Gravitation", "Mechanical Properties of Fluids", "Thermal Properties of Matter", "Kinetic Theory"], "chemistry": ["Solutions", "Electrochemistry"], "botany": ["Plant Kingdom", "Morphology of Flowering Plants"], "zoology": ["Neural Control and Coordination", "Chemical Coordination and Integration"]}, {"date": "2027-01-31", "name": "Rank Booster Test-4", "type": "Part Test", "physics": ["Basic Maths & Calculus (Mathematical Tools)", "Vectors", "Units and Measurements", "Motion in a straight line", "Motion in a plane", "Laws of motion", "Work, energy and power", "Centre of mass and System of Particles", "Rotational Motion", "Gravitation", "Mechanical Properties of Solids", "Mechanical Properties of Fluids", "Thermal Properties of matter", "Kinetic Theory", "Thermodynamics", "Oscillations", "Waves", "Electric Charges and Fields"], "chemistry": ["Some Basic Concept of Chemistry", "Redox Reaction", "Solutions", "Thermodynamics & Thermochemistry", "Chemical Equilibrium", "Ionic Equilibrium", "Electrochemistry", "Chemical Kinetics", "Structure of Atom", "Classification of Elements and Periodicity in Properties", "Chemical Bonding and Molecular Structure", "Organic Chemistry: Some Basic principles and Techniques (IUPAC Naming)", "Organic Chemistry: Some Basic principles and Techniques (Isomerism)", "Organic Chemistry: Some Basic principles and Techniques (GOC)", "Hydrocarbon"], "botany": ["Cell - The Unit of Life", "Cell Cycle and Cell Division", "The Living World", "Biological Classification", "Plant Kingdom", "Morphology of Flowering Plants", "Anatomy of Flowering Plants", "Respiration in Plants", "Photosynthesis in Higher Plants", "Plant Growth and Development", "Sexual Reproduction in Flowering Plant"], "zoology": ["Structural Organization in Animals", "Breathing and Exchange of Gases", "Body Fluids and Circulation", "Excretory Products & their Elimination", "Locomotion & Movement", "Neural Control & Coordination", "Chemical Coordination & Integration", "Animal Kingdom", "Biomolecules", "Human Reproduction", "Reproductive Health"]}, {"date": "2027-02-14", "name": "NEET-8", "type": "Part Test", "physics": ["Electrostatic Potential and Capacitance", "Current Electricity", "Moving Charges and Magnetism", "Magnetism and Matter", "Electromagnetic Induction"], "chemistry": ["Haloalkanes and Haloarenes", "Alcohols, Ethers and Phenols", "Aldehydes, Ketones and Carboxylic Acids"], "botany": ["Molecular Basis of Inheritance"], "zoology": ["Reproductive Health", "Human Health and Diseases"]}, {"date": "2027-02-21", "name": "AITS-5", "type": "Part Test", "physics": ["Thermodynamics", "Oscillations", "Waves", "Electric Charges and Fields"], "chemistry": ["Organic Chemistry - IUPAC Nomenclature", "Organic Chemistry - Isomerism", "Chemical Kinetics"], "botany": ["Anatomy of Flowering Plants", "Sexual Reproduction in Flowering Plants"], "zoology": ["Animal Kingdom", "Human Reproduction"]}, {"date": "2027-02-28", "name": "NEET-9", "type": "Part Test", "physics": ["Alternating Current", "Electromagnetic Waves"], "chemistry": ["Amines", "Biomolecules", "Purification and Qualitative and Quantitative Analysis"], "botany": ["Principle of Inheritance and Variation", "Microbes in Human Welfare"], "zoology": ["Biotechnology: Principles & Processes"]}, {"date": "2027-03-07", "name": "Rank Booster Test-5", "type": "Part Test", "physics": ["Basic Maths & Calculus (Mathematical Tools)", "Vectors", "Units and Measurements", "Motion in a straight line", "Motion in a plane", "Laws of motion", "Work, energy and power", "Centre of mass and System of Particles", "Rotational Motion", "Gravitation", "Mechanical Properties of Solids", "Mechanical Properties of Fluids", "Thermal Properties of matter", "Kinetic Theory", "Thermodynamics", "Oscillations", "Waves", "Electric Charges and Fields", "Electrostatic Potential and Capacitance", "Current Electricity", "Moving Charges and Magnetism", "Magnetism and Matter", "Electromagnetic Induction", "Alternating Current", "Electromagnetic Waves"], "chemistry": ["Some Basic Concept of Chemistry", "Redox Reaction", "Solutions", "Thermodynamics & Thermochemistry", "Chemical Equilibrium", "Ionic Equilibrium", "Electrochemistry", "Chemical Kinetics", "Structure of Atom", "Classification of Elements and Periodicity in Properties", "Chemical Bonding and Molecular Structure", "Organic Chemistry: Some Basic principles and Techniques (IUPAC Naming)", "Organic Chemistry: Some Basic principles and Techniques (Isomerism)", "Organic Chemistry: Some Basic principles and Techniques (GOC)", "Hydrocarbon", "Haloalkanes and Haloarenes", "Alcohols, Ethers and Phenols", "Aldehydes, Ketones and Carboxylic Acids", "Amines", "Biomolecules", "Purification and Qualitative and quantitative analysis"], "botany": ["Cell - The Unit of Life", "Cell Cycle and Cell Division", "The Living World", "Biological Classification", "Plant Kingdom", "Morphology of Flowering Plants", "Anatomy of Flowering Plants", "Respiration in Plants", "Photosynthesis in Higher Plants", "Plant Growth and Development", "Sexual Reproduction in Flowering Plant", "Molecular Basis of Inheritance", "Principle of Inheritance and Variation", "Microbes in Human Welfare"], "zoology": ["Structural Organization in Animals", "Breathing and Exchange of Gases", "Body Fluids and Circulation", "Excretory Products & their Elimination", "Locomotion & Movement", "Neural Control & Coordination", "Chemical Coordination & Integration", "Animal Kingdom", "Biomolecules", "Human Reproduction", "Reproductive Health", "Human Health and Diseases", "Biotechnology: Principles & Processes"]}, {"date": "2027-03-14", "name": "AITS-6", "type": "Part Test", "physics": ["Electrostatic Potential and Capacitance", "Current Electricity"], "chemistry": ["Organic Chemistry - General Organic Chemistry", "Hydrocarbon", "Haloalkanes and Haloarenes"], "botany": ["Molecular Basis of Inheritance"], "zoology": ["Reproductive Health", "Biomolecules"]}, {"date": "2027-03-17", "name": "NEET-10", "type": "Full Test", "physics": ["Full Syllabus"], "chemistry": ["Full Syllabus"], "botany": ["Full Syllabus"], "zoology": ["Full Syllabus"]}, {"date": "2027-03-21", "name": "AITS-7", "type": "Part Test", "physics": ["Moving Charges and Magnetism", "Magnetism and Matter", "Electromagnetic Induction"], "chemistry": ["Alcohols, Phenols and Ethers", "Aldehydes, Ketones and Carboxylic Acids", "Amines"], "botany": ["Bio-molecules"], "zoology": ["Principles of Inheritance and Variation", "Human Health and Disease"]}, {"date": "2027-03-24", "name": "NEET-11", "type": "Full Test", "physics": ["Full Syllabus"], "chemistry": ["Full Syllabus"], "botany": ["Full Syllabus"], "zoology": ["Full Syllabus"]}, {"date": "2027-03-28", "name": "AITS-8", "type": "Part Test", "physics": ["Alternating Current", "Electromagnetic Waves", "Ray Optics and Optical Instruments", "Wave Optics"], "chemistry": ["Purification and Analysis of Organic Compound", "Classification of Elements and Periodicity in Properties", "Chemical Bonding and Molecular Structure"], "botany": ["Respiration in Plants", "Photosynthesis in Higher Plants", "Plant Growth and Development"], "zoology": ["Evolution"]}, {"date": "2027-04-04", "name": "AITS-9", "type": "Full Test", "physics": ["Dual Nature of Radiation and Matter", "Atoms", "Nuclei", "Semiconductor Electronics - Materials, Devices and Simple Circuits"], "chemistry": ["Coordination Compounds", "The p-Block Elements", "The d- and f- block Elements", "Salt Analysis"], "botany": ["Organisms and Population", "Ecosystem", "Biodiversity and Conservation"], "zoology": ["Biotechnology - Principles and Processes", "Biotechnology and its Applications"]}, {"date": "2027-04-11", "name": "AITS-10", "type": "Full Test", "physics": ["Full Syllabus * As per NTA"], "chemistry": ["Full Syllabus * As per NTA"], "botany": ["Full Syllabus * As per NTA"], "zoology": ["Full Syllabus * As per NTA"]}, {"date": "2027-04-18", "name": "AITS-11", "type": "Full Test", "physics": ["Full Syllabus * As per NTA"], "chemistry": ["Full Syllabus * As per NTA"], "botany": ["Full Syllabus * As per NTA"], "zoology": ["Full Syllabus * As per NTA"]}, {"date": "2027-04-21", "name": "AITS-12", "type": "Full Test", "physics": ["Full Syllabus * As per NTA"], "chemistry": ["Full Syllabus * As per NTA"], "botany": ["Full Syllabus * As per NTA"], "zoology": ["Full Syllabus * As per NTA"]}, {"date": "2027-04-25", "name": "AITS-13", "type": "Full Test", "physics": ["Full Syllabus * As per NTA"], "chemistry": ["Full Syllabus * As per NTA"], "botany": ["Full Syllabus * As per NTA"], "zoology": ["Full Syllabus * As per NTA"]}, {"date": "2027-04-28", "name": "AITS-14", "type": "Full Test", "physics": ["Full Syllabus * As per NTA"], "chemistry": ["Full Syllabus * As per NTA"], "botany": ["Full Syllabus * As per NTA"], "zoology": ["Full Syllabus * As per NTA"]}];

export function getUpcomingTestIndex() {
  const today = getIstParts().dayKey; // YYYY-MM-DD
  const idx = YAKEEN_TESTS.findIndex((t) => t.date >= today);
  return idx >= 0 ? idx : Math.max(0, YAKEEN_TESTS.length - 1);
}

function daysBetween(fromYmd, toYmd) {
  const a = Date.parse(`${fromYmd}T00:00:00Z`);
  const b = Date.parse(`${toYmd}T00:00:00Z`);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return 0;
  return Math.round((b - a) / 86400000);
}

function fmtBlock(icon, label, arr) {
  if (!arr || !arr.length) return '';
  return `${icon} <b>${label}:</b>\n` + arr.map((c) => `  • ${escapeHtml(c)}`).join('\n') + '\n\n';
}

export function renderYakeenTestView(index = null) {
  const total = YAKEEN_TESTS.length;
  const idx = index == null ? getUpcomingTestIndex() : Math.max(0, Math.min(total - 1, Number(index)));
  const t = YAKEEN_TESTS[idx];
  const today = getIstParts().dayKey;
  const diff = daysBetween(today, t.date);
  const badge = diff > 0 ? `⏳ In ${diff} day(s)` : diff === 0 ? '🔥 TODAY!' : `✅ Completed (${Math.abs(diff)}d ago)`;

  const text =
    '📢 <b>YAKEEN NEET 2.0 2027 — TEST PLANNER</b>\n' +
    '━━━━━━━━━━━━━━━━━━\n' +
    `🧪 <b>Test #${idx + 1}/${total}:</b> <b>${escapeHtml(t.name)}</b> <i>(${escapeHtml(t.type)})</i>\n` +
    `📅 <b>Date:</b> <code>${escapeHtml(t.date)}</code>  ·  ${badge}\n\n` +
    fmtBlock('⚛️', 'Physics', t.physics) +
    fmtBlock('🧪', 'Chemistry', t.chemistry) +
    fmtBlock('🌿', 'Botany', t.botany) +
    fmtBlock('🧬', 'Zoology', t.zoology) +
    '<i>Use arrows below to inspect all 30 tests or jump to Upcoming:</i>';

  const nav = [];
  if (idx > 0) nav.push({ text: '◀ Prev Test', callback_data: `yk:t:${idx - 1}` });
  nav.push({ text: `🎯 Upcoming`, callback_data: `yk:t:${getUpcomingTestIndex()}` });
  if (idx + 1 < total) nav.push({ text: 'Next Test ▶', callback_data: `yk:t:${idx + 1}` });

  return {
    text,
    reply_markup: {
      inline_keyboard: [
        nav,
        [
          { text: '⚛️ Phy', callback_data: `ykcard:${idx}:physics` },
          { text: '🧪 Chem', callback_data: `ykcard:${idx}:chemistry` },
          { text: '🌿 Bot', callback_data: `ykcard:${idx}:botany` },
          { text: '🧬 Zoo', callback_data: `ykcard:${idx}:zoology` },
        ],
        [
          { text: '📋 All Tests List (1–15)', callback_data: 'yk:list:0' },
          { text: '📋 All Tests (16–30)', callback_data: 'yk:list:1' },
        ],
      ],
    },
  };
}

export function renderYakeenListView(page = 0) {
  const per = 15;
  const start = page * per;
  const slice = YAKEEN_TESTS.slice(start, start + per);
  const today = getIstParts().dayKey;
  const lines = [
    `📋 <b>YAKEEN 2.0 TEST SCHEDULE (${start + 1}–${start + slice.length} of ${YAKEEN_TESTS.length})</b>`,
    '━━━━━━━━━━━━━━━━━━',
  ];
  slice.forEach((t, i) => {
    const n = start + i + 1;
    const mark = t.date >= today ? '🟢' : '⚪';
    lines.push(`${mark} <b>#${n}</b> <code>${t.date}</code> — <b>${escapeHtml(t.name)}</b> <i>(${escapeHtml(t.type)})</i>`);
  });

  const kb = [];
  for (let i = 0; i < slice.length; i += 3) {
    kb.push(
      slice.slice(i, i + 3).map((t, j) => ({
        text: `#${start + i + j + 1} ${safeSlice(t.name, 12)}`,
        callback_data: `yk:t:${start + i + j}`,
      }))
    );
  }
  kb.push([
    { text: page === 0 ? 'Next 16–30 ▶' : '◀ Prev 1–15', callback_data: `yk:list:${page === 0 ? 1 : 0}` },
    { text: '🎯 Upcoming Test', callback_data: `yk:t:${getUpcomingTestIndex()}` },
  ]);
  return { text: lines.join('\n'), reply_markup: { inline_keyboard: kb } };
}

export async function handleYakeenCallback(cq) {
  const data = String(cq.data || '');
  if (!data.startsWith('yk:') && data !== 'ykpro:home') return false;
  await api.answerCallbackQuery({ callback_query_id: cq.id }).catch(() => {});
  let view;
  if (data === 'ykpro:home') {
    view = renderYakeenTestView(null);
  } else {
    const parts = data.split(':');
    view = parts[1] === 'list' ? renderYakeenListView(Number(parts[2] || 0)) : renderYakeenTestView(Number(parts[2] || 0));
  }
  await api.editMessageText({
    chat_id: cq.message.chat.id,
    message_id: cq.message.message_id,
    text: view.text,
    parse_mode: 'HTML',
    reply_markup: view.reply_markup,
  }).catch(() => {});
  return true;
}
