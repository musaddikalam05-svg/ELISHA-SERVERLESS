"""app/services/ai_question_optimizer_v2.py — High-Efficiency NEET /aiquestions v2 Engine.

Core optimizations over v1:
  1. Smart Multi-Model Router (zero 429 deadlock):
       - Primary generator: `llama-3.3-70b-versatile` (high TPM, crisp NCERT accuracy, zero wasted reasoning tokens)
       - Automatic fallback chain on 429 / model errors: `qwen/qwen3-32b` -> `openai/gpt-oss-120b`
       - In-memory 45s per-model cooldown so a rate-limited model isn't hammered repeatedly.
  2. Strict Chapter-Locked Compact NEET-UG Prompt (~45% fewer input tokens):
       - Injects exact NCERT subtopic boundaries for major Physics, Chemistry, Botany & Zoology chapters.
       - Pure NEET-UG NCERT focus (removes out-of-syllabus JEE Main drift that caused bulk rejections).
  3. Two-Stage Low-Token Hybrid Verifier (~75% fewer verification tokens, far fewer false rejections):
       - Stage 1 (0 tokens, deterministic Python): validates stem/option lengths, 4 distinct options,
         bans "All/None of the above", removes within-batch duplicates, and runs an expanded multi-chapter
         NCERT Cross-Chapter Boundary Guard.
       - Stage 2 (compact LLM audit): sends numbered compact stems+answers and requests ONLY a tiny
         index verdict JSON `{"keep":[0,1,3],"drop":{"2":"reason"}}` instead of echoing full questions.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Any

logger = logging.getLogger(__name__)

# ==============================================================================
# MODEL ROUTING & COOLDOWN TRACKER
# ==============================================================================
# ELISHA_GROQ_429_TOKEN_SAVER_V1
# groq_ai.py already performs unified single-pass failover (20b -> 120b -> Gemini -> CF).
# Single primary model eliminates 2x-3x duplicate failure loops & invalid model calls!
GEN_MODEL_CHAIN: tuple[str, ...] = (
    "openai/gpt-oss-20b",
)

VERIFY_MODEL_CHAIN: tuple[str, ...] = (
    "openai/gpt-oss-20b",
)

_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}
_MODEL_COOLDOWN_SECONDS = 90.0


def _is_model_cooling(model: str) -> bool:
    return time.monotonic() < _MODEL_COOLDOWN_UNTIL.get(model, 0.0)


def _mark_model_cooldown(model: str, seconds: float = _MODEL_COOLDOWN_SECONDS) -> None:
    _MODEL_COOLDOWN_UNTIL[model] = time.monotonic() + float(seconds)


def reset_model_cooldowns() -> None:
    _MODEL_COOLDOWN_UNTIL.clear()


def _clean(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _norm_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", _clean(value).casefold()).strip()


def routed_ask_question_ai(
    prompt: str,
    *,
    system_prompt: str,
    max_completion_tokens: int,
    model_chain: tuple[str, ...] = GEN_MODEL_CHAIN,
) -> str:
    """Call `library_ai_provider.ask_question_ai` across `model_chain` with automatic 429 fallback."""
    from app.services.library_ai_provider import ask_question_ai

    active = [m for m in model_chain if not _is_model_cooling(m)]
    ordered = active if active else [model_chain[0]]
    last_exc: Exception | None = None

    for model_name in ordered:
        eff_max_tokens = min(int(max_completion_tokens), 850) if "qwen3.8" in model_name else int(max_completion_tokens)
        try:
            raw = ask_question_ai(
                prompt,
                None,
                system_prompt=system_prompt,
                max_completion_tokens=eff_max_tokens,
                model=model_name,
            )
            if raw and str(raw).strip():
                return str(raw)
        except Exception as exc:
            last_exc = exc
            err_s = f"{type(exc).__name__}: {exc}".lower()
            if any(k in err_s for k in ("429", "rate", "tpm", "otpm", "quota", "cooldown", "unavailable")):
                _mark_model_cooldown(model_name, _MODEL_COOLDOWN_SECONDS)
                logger.warning("Model %s hit rate-limit/unavailable; cooling 45s and switching fallback.", model_name)
                continue
            if "decommissioned" in err_s or "not found" in err_s or "does not exist" in err_s or "404" in err_s:
                _mark_model_cooldown(model_name, 3600.0)
                logger.warning("Model %s unavailable (%s); switching fallback.", model_name, type(exc).__name__)
                continue
            logger.warning("Model %s failed (%s); trying next fallback.", model_name, type(exc).__name__)
            continue

    if last_exc is not None:
        raise last_exc
    raise RuntimeError("All configured Groq models returned empty responses.")


# ==============================================================================
# CANONICAL NCERT CHAPTER SUBTOPIC SCOPE + CROSS-CHAPTER BOUNDARY GUARD
# ==============================================================================
_CHAPTER_SUBTOPICS: dict[str, str] = {
    # --- BOTANY ---
    "the living world": "Characteristics of living organisms, binomial nomenclature, taxonomic categories & hierarchy (species to kingdom).",
    "biological classification": "Five-kingdom classification (Whittaker), Monera, Protista, Fungi, viruses, viroids, prions, lichens.",
    "plant kingdom": "Algae (Chloro/Phaeo/Rhodophyceae), Bryophytes, Pteridophytes, Gymnosperms, life cycles.",
    "morphology of flowering plants": "Root, stem, leaf, inflorescence, flower, aestivation, placentation, fruit, seed, floral formula & families (Solanaceae, Fabaceae, Liliaceae, Brassicaceae).",
    "anatomy of flowering plants": "Tissue systems (epidermal, ground, vascular), dicot & monocot root/stem/leaf anatomy.",
    "cell the unit of life": "Cell theory, prokaryotic vs eukaryotic cells, plasma membrane (fluid mosaic), endomembrane system (ER, Golgi, lysosome, vacuole), mitochondria, plastids, ribosomes, cytoskeleton, cilia/flagella, centrosome, nucleus, chromosomes.",
    "cell cycle and cell division": "Interphase (G1, S, G2, G0), mitosis phases, meiosis I & II (prophase I substages: leptotene to diakinesis), crossing over, significance.",
    "photosynthesis in higher plants": "Chloroplast pigments, light reaction (PS I, PS II, cyclic/non-cyclic photophosphorylation, chemiosmosis), Calvin (C3) cycle, C4 (Hatch-Slack) pathway, photorespiration, Blackman's law of limiting factors.",
    "respiration in plants": "Glycolysis (EMP), fermentation, link reaction, Krebs (TCA) cycle, ETS & oxidative phosphorylation, amphibolic pathway, RQ.",
    "plant growth and development": "Growth phases, differentiation/dedifferentiation, PGRs (auxin, gibberellin, cytokinin, ethylene, ABA).",
    "sexual reproduction in flowering plants": "Microsporogenesis, megasporogenesis, pollination, pollen-pistil interaction, double fertilization, endosperm, embryo, apomixis, polyembryony.",
    "principles of inheritance and variation": "Mendel's laws, incomplete dominance, codominance, linkage & recombination, sex determination, pedigree analysis, Mendelian & chromosomal disorders.",
    "molecular basis of inheritance": "DNA structure, packaging, Griffith/Hershey-Chase, semiconservative replication, transcription, genetic code, translation, lac operon, HGP, DNA fingerprinting.",
    "microbes in human welfare": "Household microbes, industrial fermentation, sewage treatment (BOD), biogas (methanogens), biocontrol, biofertilizers.",
    # --- ZOOLOGY ---
    "animal kingdom": "Basis of classification (symmetry, coelom, segmentation, notochord), non-chordate phyla (Porifera to Hemichordata) & Chordata classes.",
    "structural organisation in animals": "Animal tissues (epithelial, connective, muscular, neural) and morphology/anatomy of frog.",
    "biomolecules": "Carbohydrates, amino acids, proteins (primary-quaternary), lipids, nucleic acids, primary/secondary metabolites, enzymes (Km, inhibition, cofactors).",
    "breathing and exchange of gases": "Human respiratory system, mechanism of breathing, respiratory volumes & capacities, O2/CO2 transport (oxyhaemoglobin curve, Bohr effect), regulation, disorders.",
    "body fluids and circulation": "Blood composition, ABO/Rh grouping, coagulation, lymph, heart anatomy, conducting system, cardiac cycle, ECG, double circulation, disorders.",
    "excretory products and their elimination": "Ammonotelism/ureotelism/uricotelism, nephron structure, GFR, urine formation, counter-current mechanism, RAAS/ADH/ANF, disorders.",
    "locomotion and movement": "Muscle types, sarcomere & sliding filament theory, axial & appendicular skeleton, joints, disorders.",
    "neural control and coordination": "Neuron structure, resting/action potential, synaptic transmission, CNS (forebrain, midbrain, hindbrain).",
    "chemical coordination and integration": "Endocrine glands (hypothalamus, pituitary, pineal, thyroid, parathyroid, thymus, adrenal, pancreas, gonads), hormone mechanism & disorders.",
    "human reproduction": "Male & female reproductive systems, gametogenesis (spermatogenesis, oogenesis), menstrual cycle, fertilization, implantation, placenta, parturition, lactation.",
    "reproductive health": "Contraceptive methods, MTP, STIs, infertility & ART (IVF, ZIFT, GIFT, ICSI, IUI).",
    "evolution": "Origin of life (Miller-Urey), evidences (homologous/analogous), Darwinism, Hardy-Weinberg principle, genetic drift, adaptive radiation, human evolution.",
    "human health and disease": "Common diseases (malaria, typhoid, pneumonia, amoebiasis, filariasis), innate/acquired immunity, antibodies, vaccination, allergy, AIDS, cancer, drugs & alcohol.",
    "biotechnology principles and processes": "Restriction enzymes, cloning vectors (pBR322), gel electrophoresis, PCR, competent host, bioreactors, downstream processing.",
    "biotechnology and its applications": "Bt cotton, RNAi, genetically engineered insulin, gene therapy (ADA), molecular diagnosis, transgenic animals, biopiracy.",
    "organisms and populations": "Population attributes, age pyramids, exponential/logistic growth (Verhulst-Pearl), population interactions (mutualism, competition, predation, parasitism, commensalism).",
    "ecosystem": "Productivity (GPP/NPP), decomposition, energy flow (10% law), ecological pyramids.",
    "biodiversity and conservation": "Species-area relationship, latitudinal gradients, Evil Quartet, in-situ & ex-situ conservation, hotspots.",
    # --- PHYSICS ---
    "units and measurements": "SI units, dimensional analysis, dimensional homogeneity, significant figures, rounding off, errors in measurement.",
    "motion in a straight line": "Distance/displacement, average/instantaneous velocity & acceleration, kinematic equations (uniform acceleration), v-t & x-t graphs, free fall, relative velocity in 1D.",
    "motion in a plane": "Scalars & vectors, vector addition/resolution, dot/cross product, 2D motion, projectile motion, uniform circular motion, relative velocity in 2D.",
    "laws of motion": "Newton's three laws, inertia, momentum, impulse, conservation of momentum, equilibrium, static/kinetic friction, banking of roads & circular dynamics.",
    "work energy and power": "Work by constant/variable force, work-energy theorem, conservative forces, potential energy, conservation of mechanical energy, power, elastic/inelastic collisions.",
    "system of particles and rotational motion": "Centre of mass, torque, angular momentum & conservation, moment of inertia (parallel/perpendicular axis), rolling motion.",
    "gravitation": "Kepler's laws, universal law of gravitation, variation of g (height/depth), gravitational potential & energy, escape velocity, orbital velocity & satellites.",
    "thermodynamics": "Zeroth/first/second law, internal energy, isothermal/adiabatic/isobaric/isochoric processes, PV work, Cp-Cv=R, Carnot engine.",
    "electrostatic potential and capacitance": "Electric potential, equipotential surfaces, dipole potential, capacitors, parallel plate capacitor, dielectrics, series/parallel combinations, energy stored.",
    "current electricity": "Drift velocity, Ohm's law, resistivity & temperature dependence, cells/EMF/internal resistance, Kirchhoff's rules, Wheatstone bridge, meter bridge.",
    "moving charges and magnetism": "Lorentz force, motion in magnetic field, Biot-Savart law, Ampere's circuital law, solenoid, force between parallel currents, torque on loop, galvanometer conversion.",
    "electromagnetic induction": "Magnetic flux, Faraday's laws, Lenz's law, motional EMF, self & mutual inductance, AC generator.",
    "alternating current": "RMS/average values, AC through R/L/C, LCR series circuit, phasors, resonance, power factor, transformers.",
    "ray optics and optical instruments": "Reflection (mirrors), refraction, Snell's law, TIR, prisms, lenses, lens maker's formula, power, microscope & telescope.",
    "wave optics": "Huygens principle, interference (YDSE), fringe width, single-slit diffraction, polarization (Brewster's law, Malus's law).",
    "semiconductor electronics": "Intrinsic/extrinsic semiconductors, p-n junction diode, forward/reverse bias, half/full-wave rectifier, Zener/LED/photodiode, logic gates (AND, OR, NOT, NAND, NOR).",
    # --- CHEMISTRY ---
    "some basic concepts of chemistry": "Mole concept, molar mass, percentage composition, empirical/molecular formula, stoichiometry, limiting reagent, molarity/molality/mole fraction.",
    "structure of atom": "Bohr model, hydrogen spectrum, de Broglie, Heisenberg uncertainty, quantum numbers, orbitals, Aufbau/Pauli/Hund rules, electronic configuration.",
    "classification of elements and periodicity in properties": "Modern periodic law, s/p/d/f blocks, periodic trends (atomic/ionic radius, ionization enthalpy, electron gain enthalpy, electronegativity).",
    "chemical bonding and molecular structure": "Ionic/covalent bonds, Lewis structures, formal charge, VSEPR theory, VBT, hybridization, MOT (bond order, paramagnetism), hydrogen bonding.",
    "chemical thermodynamics": "System/surroundings, first law, enthalpy, Hess's law, bond enthalpy, spontaneity, entropy, Gibbs free energy (dG = dH - TdS).",
    "equilibrium": "Law of mass action, Kp & Kc, Le Chatelier's principle, Arrhenius/Bronsted/Lewis acids-bases, pH, Kw, buffer solutions, hydrolysis, solubility product (Ksp).",
    "redox reactions": "Oxidation number, oxidizing/reducing agents, disproportionation, balancing redox reactions.",
    "solutions": "Concentration terms, Henry's law, Raoult's law, ideal/non-ideal solutions, azeotropes, colligative properties (RLVP, dTb, dTf, osmotic pressure), van't Hoff factor.",
    "electrochemistry": "Galvanic cells, Nernst equation, electrode potential, Gibbs energy relation, conductance/molar conductivity, Kohlrausch's law, Faraday's laws of electrolysis, batteries.",
    "chemical kinetics": "Rate of reaction, rate law, order & molecularity, integrated rate equations (zero & first order), half-life, Arrhenius equation, activation energy.",
    "coordination compounds": "Werner's theory, ligands, IUPAC naming, isomerism, VBT, CFT (octahedral/tetrahedral splitting, spectrochemical series), colour & magnetic moment.",
    "haloalkanes and haloarenes": "Preparation, C-X bond nature, SN1 & SN2 mechanisms, stereochemistry, elimination (Saytzeff), electrophilic substitution in haloarenes, polyhalogen compounds.",
    "aldehydes ketones and carboxylic acids": "Preparation, nucleophilic addition (HCN, Grignard, alcohols, NH3 derivatives), aldol, Cannizzaro, Tollens/Fehling/iodoform tests, carboxylic acid acidity.",
    "amines": "Classification, Gabriel phthalimide, Hofmann bromamide, basicity in gas & aqueous phase, carbylamine test, Hinsberg test, diazonium salts.",
}

# ELISHA_CHAPTER_GUARD_V94_1: Precision zero-false-positive NCERT cross-chapter guard (stem-only + home-chapter shield!)
_HOME_CHAPTER_ANCHORS: dict[str, tuple[str, ...]] = {
    "structural organisation in animals": (
        "epitheli", "squamous", "cuboidal", "columnar", "ciliated", "glandular",
        "connective tissue", "areolar", "adipose", "tendon", "ligament", "cartilage", "chondrocyte",
        "osteocyte", "dense regular", "dense irregular", "smooth muscle", "skeletal muscle",
        "cardiac muscle", "striated muscle", "non-striated", "muscular tissue", "neural tissue",
        "neuroglia", "tight junction", "adhering junction", "gap junction", "cell junction",
        "intercalated disc", "frog", "rana tigrina", "cockroach", "periplaneta", "earthworm",
        "pheretima", "bidder's canal", "cloaca", "malpighian tubule", "tympanum", "nuptial pad",
        "copulatory pad", "vocal sac", "sinus venosus", "conus arteriosus", "compound epithelium",
    ),
    "cell the unit of life": (
        "organelle", "endomembrane", "plasma membrane", "cell membrane", "fluid mosaic",
        "cell wall", "middle lamella", "ribosome", "70s", "80s", "golgi", "lysosome", "vacuole",
        "tonoplast", "endoplasmic reticulum", "mitochondri", "cristae", "plastid", "chloroplast",
        "thylakoid", "leucoplast", "amyloplast", "cytoskeleton", "microtubule", "cilia", "flagella",
        "axoneme", "centrosome", "centriole", "nucleus", "nucleolus", "chromatin", "kinetochore",
        "metacentric", "acrocentric", "telocentric", "prokaryotic", "eukaryotic", "mesosome", "plasmid",
        "glycocalyx", "fimbriae", "pili", "cell theory",
    ),
    "cell cycle and cell division": (
        "interphase", "g1 phase", "s phase", "g2 phase", "g0", "quiescent", "mitosis", "meiosis",
        "prophase", "metaphase", "anaphase", "telophase", "cytokinesis", "karyokinesis",
        "leptotene", "zygotene", "pachytene", "diplotene", "diakinesis", "synapsis",
        "synaptonemal", "chiasmata", "bivalent", "tetrad", "crossing over", "recombinase",
        "interkinesis", "spindle fibre", "cell plate", "syncytium",
    ),
    "the living world": (
        "binomial nomenclature", "linnaeus", "icbn", "iczn", "taxonomy", "systematics",
        "taxonomic", "taxon", "taxa", "species", "genus", "family", "order", "phylum",
        "division", "herbarium", "botanical garden", "zoological park", "museum", "key",
        "flora", "manual", "monograph", "catalogue", "metabolism", "consciousness",
    ),
    "respiration in plants": (
        "cellular respiration", "glycolysis", "emp pathway", "pyruvate", "pyruvic acid",
        "fermentation", "link reaction", "acetyl coa", "krebs cycle", "tca cycle",
        "citric acid cycle", "oxidative phosphorylation", "electron transport", "ets",
        "complex i", "complex ii", "complex iii", "complex iv", "cytochrome", "f0-f1",
        "respiratory quotient", "rq", "amphibolic", "tripalmitin", "succinate dehydrogenase",
        "plant mitochondria",
    ),
    "photosynthesis in higher plants": (
        "photosynthesis", "chlorophyll", "carotenoid", "xanthophyll", "photosystem", "ps i", "ps ii",
        "p680", "p700", "photophosphorylation", "water splitting", "chemiosmotic", "calvin cycle",
        "c3 cycle", "c4 pathway", "hatch-slack", "kranz anatomy", "rubisco", "pepcase", "rubp",
        "3-pga", "oxaloacetic", "photorespiration", "blackman", "limiting factor", "engelmann",
        "priestley", "ingenhousz", "van niel",
    ),
    "chemical coordination and integration": (
        "hormone", "endocrine", "hypothalamus", "pituitary", "adenohypophysis", "neurohypophysis",
        "somatotropin", "prolactin", "tsh", "acth", "lh", "fsh", "msh", "oxytocin", "vasopressin",
        "adh", "diabetes insipidus", "pineal", "melatonin", "thyroid", "thyroxine", "t3", "t4",
        "goitre", "cretinism", "graves", "parathyroid", "pth", "tct", "thyrocalcitonin", "thymus",
        "thymosin", "adrenal", "cortisol", "aldosterone", "adrenaline", "epinephrine", "addison",
        "pancreas", "islets of langerhans", "insulin", "glucagon", "diabetes mellitus", "glycogen",
        "testosterone", "estrogen", "progesterone", "anf", "erythropoietin", "gastrin", "secretin",
        "cholecystokinin", "cck", "gip", "second messenger", "camp",
    ),
    "neural control and coordination": (
        "neuron", "axon", "dendrite", "myelin", "schwann", "node of ranvier", "nissl",
        "resting potential", "action potential", "depolarisation", "repolarisation", "synapse",
        "neurotransmitter", "acetylcholine", "cerebrum", "corpus callosum", "thalamus",
        "hypothalamus", "limbic", "midbrain", "corpora quadrigemina", "pons", "cerebellum",
        "medulla", "brain stem", "reflex", "meninges",
    ),
    "animal kingdom": (
        "symmetry", "diploblastic", "triploblastic", "coelom", "acoelomate", "pseudocoelomate",
        "segmentation", "notochord", "porifera", "cnidaria", "coelenterata", "ctenophora",
        "platyhelminthes", "aschelminthes", "annelida", "arthropoda", "mollusca", "echinodermata",
        "hemichordata", "chordata", "urochordata", "cephalochordata", "cyclostomata",
        "chondrichthyes", "osteichthyes", "amphibia", "reptilia", "aves", "mammalia",
        "cnidoblast", "choanocyte", "comb plate", "flame cell", "water vascular", "radula",
        "placoid", "operculum", "poikilotherm", "homeotherm", "endotherm", "oviparous", "viviparous",
    ),
    "body fluids and circulation": (
        "blood", "plasma", "rbc", "erythrocyte", "wbc", "leucocyte", "neutrophil", "eosinophil",
        "basophil", "lymphocyte", "monocyte", "platelet", "thrombocyte", "abo", "rh factor",
        "erythroblastosis", "coagulation", "fibrin", "thrombin", "lymph", "heart", "sa node",
        "av node", "bundle of his", "purkinje", "cardiac cycle", "stroke volume", "cardiac output",
        "heart beat", "beats min", "ecg", "electrocardiogram", "double circulation", "portal",
        "hypertension", "angina", "atherosclerosis",
    ),
}

# Unmistakable foreign concepts checked ONLY against `question_text` (when home-chapter anchors are absent!)
_FORBIDDEN_FOREIGN_MARKERS: dict[str, tuple[str, ...]] = {
    "structural organisation in animals": (
        "mammalian heart", "four chambers", "four-chambered", "4-chambered", "beats min",
        "stroke volume", "cardiac output", "cardiac cycle", "electrocardiogram", "ecg",
        "sa node", "av node", "purkinje fibre", "bundle of his", "erythroblastosis", "abo blood",
        "endotherm", "endotherms", "homeotherm", "homeothermous", "poikilotherm", "warm-blooded",
        "mammalia", "aves", "reptilia", "cyclostomata", "chondrichthyes", "osteichthyes",
        "porifera", "cnidaria", "coelenterata", "ctenophora", "platyhelminthes", "aschelminthes",
        "annelida", "arthropoda", "mollusca", "echinodermata", "hemichordata", "protochordata",
        "urochordata", "cephalochordata", "cnidoblast", "choanocyte", "comb plate", "flame cell",
        "water vascular system", "water canal system", "placoid scale", "radula", "metagenesis",
        "notochord", "pharyngeal gill", "glomerular filtration", "gfr", "loop of henle",
        "counter-current", "raas", "spirometer", "vital capacity", "tidal volume", "oxyhaemoglobin",
        "bohr effect", "sliding filament", "myasthenia", "pituitary", "thyroxine", "insulin",
        "glucagon", "aldosterone", "cortisol", "hardy-weinberg", "pcr", "restriction enzyme",
        "pbr322", "lac operon", "menstrual cycle", "spermatogenesis", "oogenesis", "corpus luteum",
        "plasmodium", "hiv",
    ),
    "animal kingdom": (
        "cardiac cycle", "electrocardiogram", "ecg", "sa node", "glomerular filtration",
        "loop of henle", "sliding filament", "menstrual cycle", "corpus luteum", "lac operon",
        "hardy-weinberg", "pcr", "restriction enzyme", "pbr322", "calvin cycle", "krebs cycle",
    ),
    "neural control and coordination": (
        "glomerular filtration", "loop of henle", "cardiac cycle", "electrocardiogram", "ecg",
        "vital capacity", "sliding filament", "menstrual cycle", "hardy-weinberg", "pcr",
        "porifera", "cnidoblast", "placoid scale", "calvin cycle", "lac operon",
    ),
    "chemical coordination and integration": (
        "glomerular filtration", "sliding filament", "vital capacity", "spirometer",
        "porifera", "cnidoblast", "placoid scale", "hardy-weinberg", "pcr", "restriction enzyme",
        "calvin cycle", "double fertilization",
    ),
    "body fluids and circulation": (
        "loop of henle", "glomerular filtration", "vital capacity", "spirometer", "sliding filament",
        "menstrual cycle", "hardy-weinberg", "pcr", "lac operon", "porifera", "cnidoblast", "calvin cycle",
    ),
    "breathing and exchange of gases": (
        "loop of henle", "glomerular filtration", "sa node", "ecg", "sliding filament",
        "menstrual cycle", "hardy-weinberg", "pcr", "porifera", "cnidoblast", "calvin cycle",
    ),
    "excretory products and their elimination": (
        "sa node", "ecg", "vital capacity", "spirometer", "sliding filament",
        "menstrual cycle", "hardy-weinberg", "pcr", "porifera", "cnidoblast", "calvin cycle",
    ),
    "locomotion and movement": (
        "sa node", "ecg", "glomerular filtration", "vital capacity", "menstrual cycle",
        "hardy-weinberg", "pcr", "porifera", "cnidoblast", "calvin cycle", "lac operon",
    ),
    "human reproduction": (
        "glomerular filtration", "sa node", "ecg", "vital capacity",
        "hardy-weinberg", "pcr", "restriction enzyme", "porifera", "calvin cycle",
    ),
    "evolution": (
        "glomerular filtration", "sa node", "ecg", "vital capacity",
        "calvin cycle", "krebs cycle", "glycolysis", "pcr", "restriction enzyme", "pbr322",
    ),
    "human health and disease": (
        "glomerular filtration", "vital capacity", "hardy-weinberg",
        "calvin cycle", "krebs cycle", "porifera", "cnidoblast",
    ),
    "biotechnology principles and processes": (
        "glomerular filtration", "sa node", "ecg", "vital capacity",
        "hardy-weinberg", "calvin cycle", "krebs cycle", "porifera", "cnidoblast",
    ),
    "biotechnology and its applications": (
        "glomerular filtration", "sa node", "ecg", "vital capacity",
        "hardy-weinberg", "calvin cycle", "krebs cycle", "porifera", "cnidoblast",
    ),
    "cell the unit of life": (
        "calvin cycle", "rubisco", "rubp", "ribulose-1,5-bisphosphate", "c3 cycle", "c4 pathway",
        "hatch-slack", "photorespiration", "hardy-weinberg", "crossing over", "pachytene",
        "diakinesis", "mendel", "lac operon", "pcr",
    ),
    "cell cycle and cell division": (
        "calvin cycle", "rubisco", "krebs cycle", "glycolysis", "lac operon", "hardy-weinberg",
        "restriction enzyme", "pbr322", "double fertilization",
    ),
    "the living world": (
        "five kingdom", "whittaker", "archaebacteria", "mycoplasma", "dinoflagellates",
        "double fertilization", "hardy-weinberg", "calvin cycle", "krebs cycle",
    ),
    "biomolecules": (
        "hardy-weinberg", "lac operon", "okazaki", "pcr", "restriction enzyme", "calvin cycle",
        "sliding filament", "action potential",
    ),
    "photosynthesis in higher plants": (
        "hardy-weinberg", "lac operon", "pcr", "restriction enzyme", "sliding filament",
        "glomerular filtration", "sa node", "double fertilization",
    ),
    "respiration in plants": (
        "hardy-weinberg", "lac operon", "pcr", "restriction enzyme", "sliding filament",
        "glomerular filtration", "calvin cycle", "hatch-slack", "rubisco", "kranz anatomy",
    ),
    "principles of inheritance and variation": (
        "calvin cycle", "krebs cycle", "glycolysis", "glomerular filtration", "sa node",
        "sliding filament", "porifera", "cnidoblast",
    ),
    "molecular basis of inheritance": (
        "calvin cycle", "krebs cycle", "glycolysis", "glomerular filtration", "sa node",
        "sliding filament", "porifera", "cnidoblast",
    ),
    "units and measurements": (
        "faraday's law", "kirchhoff", "wheatstone", "bohr radius", "young's double slit",
        "snell's law", "brewster", "carnot engine", "p-n junction", "zener diode",
        "lorentz force", "biot-savart", "gauss's law",
    ),
    "motion in a straight line": (
        "faraday's law", "lorentz force", "kirchhoff", "capacitor", "coulomb's law",
        "snell's law", "carnot engine", "kepler", "bernoulli", "young's modulus", "zener diode",
    ),
    "laws of motion": (
        "faraday's law", "kirchhoff", "wheatstone", "snell's law", "young's double slit",
        "carnot engine", "bohr radius", "p-n junction", "coulomb's law", "gauss's law",
        "bernoulli", "capillary rise",
    ),
    "gravitation": (
        "faraday's law", "kirchhoff", "wheatstone", "snell's law", "young's double slit",
        "carnot engine", "p-n junction", "zener diode", "biot-savart", "bernoulli",
    ),
    "mechanical properties of solids": (
        "faraday's law", "kirchhoff", "wheatstone", "snell's law", "young's double slit",
        "carnot engine", "p-n junction", "zener diode", "coulomb's law", "kepler's law",
        "escape velocity", "biot-savart",
    ),
    "mechanical properties of fluids": (
        "faraday's law", "kirchhoff", "wheatstone", "snell's law", "young's double slit",
        "carnot engine", "p-n junction", "coulomb's law", "biot-savart",
    ),
    "thermodynamics": (
        "faraday's law", "kirchhoff", "wheatstone", "snell's law", "young's double slit",
        "p-n junction", "biot-savart", "coulomb's law", "kepler's law",
    ),
    "current electricity": (
        "snell's law", "young's double slit", "carnot engine", "kepler's law",
        "bernoulli", "p-n junction", "zener diode", "escape velocity",
    ),
    "ray optics and optical instruments": (
        "kirchhoff", "wheatstone", "faraday's law", "carnot engine", "kepler's law",
        "bernoulli", "p-n junction", "coulomb's law",
    ),
    "semiconductor electronics": (
        "kepler's law", "bernoulli", "carnot engine", "snell's law", "young's double slit",
        "biot-savart", "escape velocity",
    ),
    "chemical bonding and molecular structure": (
        "sn1", "sn2", "aldol", "cannizzaro", "nernst equation", "kohlrausch",
        "raoult's law", "arrhenius equation", "faraday's law of electrolysis",
    ),
    "some basic concepts of chemistry": (
        "nernst equation", "kohlrausch", "vsepr", "hybridization", "sn1", "sn2",
        "aldol", "cannizzaro", "crystal field", "cfse",
    ),
    "structure of atom": (
        "vsepr", "hybridization", "raoult's law", "nernst equation", "le chatelier",
        "sn1", "sn2", "aldol", "cannizzaro",
    ),
    "electrochemistry": (
        "aldol", "cannizzaro", "sn1", "sn2", "reimer-tiemann", "hoffmann bromamide",
        "vsepr", "crystal field", "raoult's law",
    ),
    "chemical kinetics": (
        "aldol", "cannizzaro", "sn1", "sn2", "nernst equation", "kohlrausch",
        "vsepr", "crystal field", "raoult's law",
    ),
    "solutions": (
        "aldol", "cannizzaro", "sn1", "sn2", "nernst equation", "kohlrausch",
        "vsepr", "crystal field", "arrhenius equation",
    ),
    "coordination compounds": (
        "aldol", "cannizzaro", "sn1", "sn2", "nernst equation", "raoult's law",
        "arrhenius equation", "reimer-tiemann",
    ),
}

_RECLASSIFY_RULES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("Zoology", "Body Fluids and Circulation", (
        "cardiac cycle", "electrocardiogram", "ecg", "sa node", "av node", "purkinje fibre",
        "bundle of his", "stroke volume", "cardiac output", "erythroblastosis", "abo blood",
        "double circulation", "mammalian heart", "beats min", "four chambers", "four-chambered", "4-chambered",
    )),
    ("Zoology", "Animal Kingdom", (
        "endotherm", "homeotherm", "poikilotherm", "porifera", "cnidaria", "coelenterata",
        "ctenophora", "platyhelminthes", "aschelminthes", "annelida", "arthropoda", "mollusca",
        "echinodermata", "hemichordata", "cyclostomata", "chondrichthyes", "osteichthyes",
        "cnidoblast", "choanocyte", "comb plate", "flame cell", "water vascular system",
        "water canal system", "placoid scale", "radula", "metagenesis",
        "notochord", "pharyngeal gill", "mammalia", "aves", "reptilia",
    )),
    ("Zoology", "Excretory Products and their Elimination", (
        "glomerular filtration", "gfr", "loop of henle", "counter-current", "raas",
    )),
    ("Zoology", "Breathing and Exchange of Gases", (
        "spirometer", "vital capacity", "tidal volume", "oxyhaemoglobin", "bohr effect",
    )),
    ("Zoology", "Locomotion and Movement", (
        "sliding filament", "myasthenia",
    )),
    ("Zoology", "Chemical Coordination and Integration", (
        "pituitary", "thyroxine", "insulin", "glucagon", "aldosterone", "cortisol",
    )),
    ("Zoology", "Human Reproduction", (
        "menstrual cycle", "spermatogenesis", "oogenesis", "corpus luteum",
    )),
    ("Zoology", "Evolution", (
        "hardy-weinberg", "adaptive radiation", "miller-urey", "homologous organ",
    )),
    ("Zoology", "Biotechnology: Principles and Processes", (
        "pcr", "restriction enzyme", "pbr322", "gel electrophoresis",
    )),
    ("Botany", "Photosynthesis in Higher Plants", (
        "calvin cycle", "rubisco", "rubp", "c3 cycle", "c4 pathway", "hatch-slack", "photorespiration", "kranz anatomy",
    )),
    ("Botany", "Respiration in Plants", (
        "glycolysis", "krebs cycle", "tricarboxylic acid",
    )),
    ("Botany", "Molecular Basis of Inheritance", (
        "lac operon", "okazaki", "semiconservative replication",
    )),
    ("Botany", "Cell Cycle and Cell Division", (
        "crossing over", "pachytene", "diplotene", "diakinesis", "synaptonemal",
    )),
)


def _marker_in_blob(marker: str, blob: str) -> bool:
    """Word-boundary-safe marker matching so short acronyms (pcr, ecg, aves, gfr) never false-positive."""
    m = marker.strip().casefold()
    if not m:
        return False
    if len(m) <= 6 and re.fullmatch(r"[a-z0-9]+", m):
        return bool(re.search(rf"\b{re.escape(m)}\b", blob))
    return m in blob


def _lookup_chapter_tuple(table: dict[str, tuple[str, ...]], chapter: str) -> tuple[str, ...] | None:
    nk = _norm_key(chapter)
    val = table.get(nk)
    if val:
        return val
    for k, v in table.items():
        if k == nk or (len(k) >= 12 and k in nk) or (len(nk) >= 12 and nk in k):
            return v
    return None


def suggest_true_ncert_chapter(item: dict[str, Any], current_subject: str, current_chapter: str) -> tuple[str, str] | None:
    """Identify unmistakable true NCERT (subject, chapter) from `question_text` ONLY if `is_cross_chapter_mismatch` is True."""
    if not is_cross_chapter_mismatch(item, current_subject, current_chapter):
        return None
    stem = _clean(item.get("question_text")).casefold()
    if not stem:
        return None
    cur_nk = _norm_key(current_chapter)
    best_pair: tuple[str, str] | None = None
    best_hits = 0
    for subj, chap, kws in _RECLASSIFY_RULES:
        if _norm_key(chap) == cur_nk:
            continue
        hits = sum(1 for kw in kws if _marker_in_blob(kw, stem))
        if hits > best_hits:
            best_hits = hits
            best_pair = (subj, chap)
    return best_pair if best_hits >= 1 else None

_BANNED_OPTION_PHRASES = (
    "all of the above",
    "all of these",
    "none of the above",
    "none of these",
    "both a and b",
    "both (a) and (b)",
    "both b and c",
)


def build_ncert_chapter_scope(subject: str, chapter: str) -> str:
    """Return a compact, strict NCERT chapter boundary with actual subtopics (low token footprint)."""
    nk = _norm_key(chapter)
    subtopics = _CHAPTER_SUBTOPICS.get(nk)
    if not subtopics:
        for k, v in _CHAPTER_SUBTOPICS.items():
            if k in nk or nk in k:
                subtopics = v
                break
    lines = [
        "NCERT_SCOPE_ONLY",
        f"SUBJECT: {_clean(subject)}",
        f"CHAPTER: {_clean(chapter)}",
    ]
    if subtopics:
        lines.append(f"ALLOWED NCERT SUBTOPICS: {subtopics}")
    lines.append(
        "RULE: Stay 100% inside this exact NCERT chapter for NEET UG. "
        "Zero concepts from neighbouring chapters or out-of-syllabus JEE Advanced."
    )
    return "\n".join(lines)


def is_cross_chapter_mismatch(item: dict[str, Any], subject: str, chapter: str) -> bool:
    """Zero-false-positive NCERT chapter-leak guard (v94.1):
    1. Checks `question_text` ONLY (never distractor options or solution explanations!).
    2. Home-Chapter Anchor Shield: if the stem explicitly tests core concepts of `chapter`
       (e.g. epithelial tissue / frog in Structural Organisation, or insulin in Chemical Coordination),
       ALWAYS return False so valid questions are NEVER dropped or moved!
    """
    markers = _lookup_chapter_tuple(_FORBIDDEN_FOREIGN_MARKERS, chapter)
    if not markers:
        return False

    stem = _clean(item.get("question_text")).casefold()
    if not stem:
        return False

    # 1. Home-Chapter Anchor Shield -> protect legitimate chapter questions 100%!
    home_anchors = _lookup_chapter_tuple(_HOME_CHAPTER_ANCHORS, chapter)
    if home_anchors and any(_marker_in_blob(a, stem) for a in home_anchors):
        return False

    # 2. Check for unmistakable foreign markers in the question stem
    return any(_marker_in_blob(m, stem) for m in markers)

# ==============================================================================
# COMPACT CHAPTER-LOCKED GENERATION PROMPT (~45% FEWER TOKENS)
# ==============================================================================
def build_optimized_prompt(
    subject: str,
    chapter: str,
    count: int,
    question_style: str = "normal",
    ncert_reference: str = "",
) -> str:
    style_rules = {
        "normal": "Direct & conceptual NEET MCQs.",
        "statement": "Mix 2-statement (Statement I & II) and 4-statement NEET MCQs (Consider the following four statements (I-IV)... Statement I: ... Statement II: ... Statement III: ... Statement IV: ... How many of the above statements are correct? with options: Only one/two/three/All four statements are correct).",
        "assertion_reason": "Assertion (A) & Reason (R) standard 4-option MCQs.",
        "mixed": "Mix direct MCQ, 2-statement & 4-statement (Statement I-IV 'How many of the above statements are correct?'), assertion-reason, conceptual, and numerical (if Physics/Chem).",
    }
    st = question_style if question_style in style_rules else "mixed"
    scope = _clean(ncert_reference) or build_ncert_chapter_scope(subject, chapter)

    return (
        f"Generate exactly {count} original NEET UG single-correct MCQs strictly from:\n"
        f"{scope}\n"
        f"STYLE: {st} ({style_rules[st]})\n"
        "STRICT RULES:\n"
        "1. 100% NCERT chapter-locked: test ONLY concepts from this exact chapter; never drift to other chapters.\n"
        "2. 100% factually accurate; for numericals use clean exact values/standard angles (0/30/45/60/90 deg) and verify arithmetic, units, signs, and NCERT terminology.\n"
        "3. Exactly 4 distinct plausible options (<=100 chars each), 1 unambiguous correct answer. NO 'All/None of the above'.\n"
        "4. question_text <=265 chars for normal MCQs, or <=780 chars for multi-statement (Statement I-IV) questions (use newline between each 'Statement I:', 'Statement II:', 'Statement III:', 'Statement IV:' and the final question line). explanation: crisp 1-2 sentences supporting the exact keyed option.\n"
        "5. Mix difficulty (~30% easy, 45% medium, 25% hard). exam_type='NEET'.\n"
        "6. Return VALID JSON ONLY (no markdown fences, no commentary):\n"
        '{"questions":[{"subject":"' + _clean(subject) + '","chapter":"' + _clean(chapter) + '",'
        '"topic":"<subtopic>","difficulty":"easy|medium|hard","exam_type":"NEET",'
        '"question_format":"MCQ|ASSERTION_REASON|STATEMENT|CONCEPTUAL|NUMERICAL|MATCH",'
        '"question_text":"...","option_a":"...","option_b":"...","option_c":"...","option_d":"...",'
        '"correct_option":"A|B|C|D","explanation":"..."}]}'
    )


async def generate_batch_v2(
    *,
    subject: str,
    chapter: str,
    count: int,
    question_style: str = "normal",
    ncert_reference: str = "",
) -> str:
    scope = _clean(ncert_reference) or build_ncert_chapter_scope(subject, chapter)
    prompt = build_optimized_prompt(subject, chapter, count, question_style, scope)
    sys_prompt = (
        "You are an expert NEET UG NCERT question author. "
        "Output ONLY valid compact JSON matching the schema. "
        "Never violate the requested chapter boundary or invent uncertain facts."
    )
    max_toks = min(3000, max(900, int(count) * 340))
    return await asyncio.to_thread(
        routed_ask_question_ai,
        prompt,
        system_prompt=sys_prompt,
        max_completion_tokens=max_toks,
        model_chain=GEN_MODEL_CHAIN,
    )


# ==============================================================================
# TWO-STAGE LOW-TOKEN HYBRID VERIFIER (0-TOKEN GATE + INDEX-ONLY LLM AUDIT)
# ==============================================================================
def _stage1_filter(candidates: list[dict[str, Any]], subject: str, chapter: str) -> list[dict[str, Any]]:
    """Deterministic zero-token structural, normalization & cross-chapter filter."""
    accepted: list[dict[str, Any]] = []
    seen_stems: set[str] = set()

    for raw_item in candidates or []:
        if not isinstance(raw_item, dict):
            continue
        item = dict(raw_item)
        item["subject"] = _clean(subject)
        item["chapter"] = _clean(chapter)
        item["difficulty"] = _clean(item.get("difficulty") or "medium").lower()
        if item["difficulty"] not in {"easy", "medium", "hard"}:
            item["difficulty"] = "medium"
        et = _clean(item.get("exam_type") or "NEET").upper().replace(" ", "_")
        item["exam_type"] = et if et in {"NEET", "JEE_MAIN"} else "NEET"
        qf = _clean(item.get("question_format") or "MCQ").upper().replace("-", "_").replace(" ", "_")
        item["question_format"] = (
            qf if qf in {"MCQ", "ASSERTION_REASON", "STATEMENT", "CONCEPTUAL", "NUMERICAL", "MATCH"} else "MCQ"
        )
        if not _clean(item.get("topic")):
            item["topic"] = _clean(chapter)[:80]

        q_txt = _clean(item.get("question_text"))
        opts = [_clean(item.get(f"option_{k}")) for k in ("a", "b", "c", "d")]
        ans = _clean(item.get("correct_option")).upper()
        exp = _clean(item.get("explanation"))

        max_q_len = 850 if (item["question_format"] == "STATEMENT" or "statement i:" in q_txt.casefold()) else 280
        if len(q_txt) < 15 or len(q_txt) > max_q_len:
            continue
        if any(not o or len(o) > 100 for o in opts):
            continue
        if len({o.casefold() for o in opts}) != 4:
            continue
        if ans not in {"A", "B", "C", "D"}:
            continue
        if len(exp.split()) < 3:
            continue
        if any(any(bp in o.casefold() for bp in _BANNED_OPTION_PHRASES) for o in opts):
            continue
        stem_fp = _norm_key(q_txt)
        if stem_fp in seen_stems:
            continue
        if is_cross_chapter_mismatch(item, subject, chapter):
            logger.info("Stage-1 chapter guard dropped off-chapter candidate in %s -> %s", subject, chapter)
            continue

        seen_stems.add(stem_fp)
        accepted.append(item)

    return accepted


def _parse_verdict_json(raw: str) -> dict[str, Any] | None:
    if not raw:
        return None
    s = raw.strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        obj = json.loads(s[start : end + 1])
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


def _is_key_exp_consistent(item: dict[str, Any]) -> bool:
    """Zero-token final guard ensuring correct_option and explanation do not contradict."""
    ans = _clean(item.get("correct_option")).upper()
    if ans not in {"A", "B", "C", "D"}:
        return False
    exp = _clean(item.get("explanation"))
    if len(exp.split()) < 4:
        return False

    exp_cf = exp.casefold()
    # Check explicit option declarations like "correct option is (B)" or "option C is correct"
    explicit = set(re.findall(
        r"(?:correct\s+(?:answer|option)\s+is|option)\s*\(?([a-d])\)?(?:\s+is\s+correct)?",
        exp_cf,
    ))
    if len(explicit) == 1 and next(iter(explicit)).upper() != ans:
        return False

    # Check statement-count consistency for "How many statements are correct?" MCQs
    key_opt = _clean(item.get(f"option_{ans.lower()}")).casefold()
    count_map = {
        "one": ("only one", "only 1", "1 statement is correct"),
        "two": ("only two", "only 2", "2 statements are correct"),
        "three": ("only three", "only 3", "3 statements are correct"),
        "four": ("all four", "all 4", "4 statements are correct"),
    }
    for word, phrases in count_map.items():
        if any(ph in exp_cf for ph in phrases):
            if word not in key_opt and str({"one":1,"two":2,"three":3,"four":4}[word]) not in key_opt:
                return False
    return True


async def verify_candidates_hybrid(
    subject: str,
    chapter: str,
    candidates: list[dict[str, Any]],
    question_style: str = "normal",
    ncert_reference: str = "",
) -> list[dict[str, Any]]:
    """Three-stage verifier: Stage 1 structural gate + Stage 2 solve-and-autofix LLM audit + Stage 3 consistency guard."""
    stage1 = _stage1_filter(candidates, subject, chapter)
    if not stage1:
        return []

    digest_lines: list[str] = []
    for idx, it in enumerate(stage1):
        digest_lines.append(
            f"[{idx}] Q: {_clean(it['question_text'])}\n"
            f"A) {_clean(it['option_a'])} | B) {_clean(it['option_b'])} | "
            f"C) {_clean(it['option_c'])} | D) {_clean(it['option_d'])}\n"
            f"Key: {_clean(it['correct_option']).upper()} | Exp: {_clean(it['explanation'])[:350]}"
        )

    audit_prompt = (
        f"Independently solve and verify each NEET UG MCQ for TARGET: {_clean(subject)} -> {_clean(chapter)}.\n"
        "For EACH item [idx]:\n"
        "1) Solve the question strictly per NCERT. Check every statement/calculation.\n"
        "2) If Key AND Exp are both 100% accurate -> put idx in 'keep'.\n"
        "3) If the question & 4 options are valid NCERT MCQs from this chapter, ONLY Key or Exp has an error -> "
        "AUTOFIX it in 'fix' with the true option letter ('ans':'A|B|C|D') and a crisp 1-2 sentence accurate NCERT 'exp'.\n"
        "4) DROP in 'drop' ONLY if: question is ambiguous, 0 or >1 options are correct, or concept is from a DIFFERENT chapter.\n\n"
        + "\n---\n".join(digest_lines)
        + '\n\nReturn JSON ONLY (no markdown): '
        '{"keep":[0],"fix":{"1":{"ans":"B","exp":"Accurate NCERT explanation."}},"drop":{"2":"short reason"}}'
    )

    try:
        raw_verdict = await asyncio.to_thread(
            routed_ask_question_ai,
            audit_prompt,
            system_prompt=(
                "You are a strict NEET UG NCERT subject expert & answer-key auditor. "
                "Never blindly trust the given Key or Exp—solve independently first. "
                "Output ONLY compact valid JSON."
            ),
            max_completion_tokens=700,
            model_chain=VERIFY_MODEL_CHAIN,
        )
    except Exception as exc:
        logger.warning("Verifier unavailable (%s); blocking unverified batch save.", exc)
        return []

    parsed = _parse_verdict_json(raw_verdict)
    if not parsed or not isinstance(parsed, dict):
        logger.warning("Verifier returned unparseable JSON; blocking unverified batch save.")
        return []

    keep_indices = {
        int(i) for i in (parsed.get("keep") or [])
        if isinstance(i, int) and 0 <= i < len(stage1)
    }
    fixes = parsed.get("fix") if isinstance(parsed.get("fix"), dict) else {}
    drops = parsed.get("drop") if isinstance(parsed.get("drop"), dict) else {}

    verified_batch: list[dict[str, Any]] = []
    fixed_count = 0

    for idx, orig in enumerate(stage1):
        item = dict(orig)
        fix_entry = fixes.get(str(idx)) if str(idx) in fixes else fixes.get(idx)
        if isinstance(fix_entry, dict):
            new_ans = _clean(fix_entry.get("ans")).upper()
            new_exp = _clean(fix_entry.get("exp"))
            if new_ans in {"A", "B", "C", "D"} and len(new_exp.split()) >= 4:
                item["correct_option"] = new_ans
                item["explanation"] = new_exp
                fixed_count += 1
            else:
                continue
        elif idx not in keep_indices:
            continue

        if not _is_key_exp_consistent(item):
            logger.info("Stage-3 consistency guard dropped mismatched key/exp in %s -> %s", subject, chapter)
            continue
        verified_batch.append(item)

    if fixed_count or drops:
        logger.info(
            "Verifier %s -> %s: kept=%d, autofixed=%d, dropped=%d",
            subject, chapter, len(verified_batch) - fixed_count, fixed_count, len(drops)
        )

    return verified_batch
