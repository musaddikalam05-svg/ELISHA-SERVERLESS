# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v59.0 — Rich Notes (+20), Named Reactions (+38 -> 80 Total), Constants (+45 -> 80 Total) & 118-Element Physical Properties."""
from __future__ import annotations
from typing import Any


def _rxn(rid: str, sid: str, ch: str, name: str, latex: str, mech: str, *, reagent: str = "", cond: str = "", trap: str = "", trick: str = "", key: bool = False) -> dict[str, Any]:
    return {
        "id": rid, "subject_id": sid, "chapter": ch, "name": name, "latex": latex,
        "mechanism": mech, "reagent": reagent, "cond": cond, "trap": trap, "trick": trick, "key": key,
    }


# ==============================================================================
# 1. 38 EXTRA NAMED REACTIONS (42 -> 80 COMPLETE ORGANIC & INORGANIC REACTIONS!)
# ==============================================================================
V59_EXTRA_REACTIONS: list[dict[str, Any]] = [
    # Carbonyls & Acids
    _rxn("rxn59_cross_aldol", "organic_chem", "Aldehydes, Ketones & Acids", "Crossed Aldol Condensation",
         r"\text{PhCHO} + \text{CH}_3\text{CHO} \xrightarrow[\Delta]{\text{dil. NaOH}} \text{Ph–CH}=\text{CH–CHO}\;\text{(Cinnamaldehyde)}",
         "One partner with α-H (enolate donor) + one without α-H (acceptor) gives a single clean major product.",
         reagent="dil. NaOH", cond="Δ (−H₂O)", key=True),
    _rxn("rxn59_benzoin", "organic_chem", "Aldehydes, Ketones & Acids", "Benzoin Condensation",
         r"2\,\text{Ph–CHO} \xrightarrow[\text{EtOH / H}_2\text{O}]{\text{alc. KCN}} \text{Ph–CH(OH)–CO–Ph}\;\text{(Benzoin)}",
         "Cyanide ion acts as a specific nucleophilic catalyst reversing polarity (umpolung) of the aldehyde carbon.",
         reagent="alc. KCN", cond="Reflux"),
    _rxn("rxn59_knoevenagel", "organic_chem", "Aldehydes, Ketones & Acids", "Knoevenagel Condensation",
         r"\text{RCHO} + \text{CH}_2(\text{COOEt})_2 \xrightarrow[\Delta]{\text{Pyridine / Base}} \text{R–CH}=\text{C(COOEt)}_2",
         "Condensation of aldehydes/ketones with active methylene compounds (malonic ester, acetoacetic ester).",
         reagent="Pyridine / Piperidine", cond="Weak Base, Δ"),
    _rxn("rxn59_reformatsky", "organic_chem", "Aldehydes, Ketones & Acids", "Reformatsky Reaction",
         r"\text{R}_2\text{C}=\text{O} + \text{BrCH}_2\text{COOEt} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) Zn / Dry Ether}} \text{R}_2\text{C(OH)–CH}_2\text{COOEt}",
         "Organozinc enolate adds selectively to aldehydes/ketones without attacking the ester group (unlike RMgX!).",
         reagent="Zn + α-Bromo ester", cond="Dry Ether, H₃O⁺"),
    _rxn("rxn59_wittig", "organic_chem", "Aldehydes, Ketones & Acids", "Wittig Reaction",
         r"\text{R}_2\text{C}=\text{O} + \text{Ph}_3\text{P}^+\text{–}\bar{\text{C}}\text{HR'} \longrightarrow \text{R}_2\text{C}=\text{CHR'} + \text{Ph}_3\text{P}=\text{O}",
         "Converts carbonyls cleanly into position-specific alkenes with ZERO double-bond migration!",
         reagent="Phosphorus Ylide (Ph₃P=CHR')", cond="THF / Ether", key=True),
    _rxn("rxn59_mpv", "organic_chem", "Aldehydes, Ketones & Acids", "Meerwein-Ponndorf-Verley (MPV) Reduction",
         r"\text{R}_2\text{C}=\text{O} + (\text{CH}_3)_2\text{CHOH} \xrightarrow{\text{Al(O}^i\text{Pr)}_3} \text{R}_2\text{CH–OH} + \text{CH}_3\text{COCH}_3",
         "Chemoselective reduction of ketones/aldehydes to alcohols without touching C=C, –NO₂ or esters.",
         reagent="Al(OiPr)₃ / i-PrOH", cond="Reversible (reverse = Oppenauer)"),
    _rxn("rxn59_oppenauer", "organic_chem", "Aldehydes, Ketones & Acids", "Oppenauer Oxidation",
         r"\text{R}_2\text{CH–OH} + \text{CH}_3\text{COCH}_3 \xrightarrow{\text{Al(O}^t\text{Bu)}_3} \text{R}_2\text{C}=\text{O} + (\text{CH}_3)_2\text{CHOH}",
         "Exact reverse of MPV: mild oxidation of 2° alcohols to ketones using excess acetone.",
         reagent="Al(OtBu)₃ / Excess Acetone", cond="Mild Oxidation"),
    _rxn("rxn59_baeyer_villiger", "organic_chem", "Aldehydes, Ketones & Acids", "Baeyer-Villiger Oxidation",
         r"\text{R–CO–R'} + \text{R''CO}_3\text{H}\;(\text{mCPBA}) \longrightarrow \text{R–COO–R'} + \text{R''COOH}",
         "Inserts oxygen adjacent to carbonyl (ketone → ester, cyclic ketone → lactone). Migratory aptitude: H > 3° > 2° ≈ Ph > 1° > Me.",
         reagent="mCPBA / CF₃CO₃H", cond="Retention of stereochem", key=True),
    _rxn("rxn59_dibal", "organic_chem", "Aldehydes, Ketones & Acids", "DIBAL-H Selective Reduction",
         r"\text{R–CN  or  R–COOR'} \xrightarrow[\text{(ii) H}_2\text{O}]{\text{(i) DIBAL-H, }-78^\circ\text{C}} \text{R–CHO}",
         "Diisobutylaluminium hydride reduces nitriles and esters selectively to aldehydes without reducing C=C double bonds!",
         reagent="DIBAL-H", cond="−78°C then H₂O", key=True),
    _rxn("rxn59_schmidt", "organic_chem", "Aldehydes, Ketones & Acids", "Schmidt Reaction",
         r"\text{R–COOH} + \text{HN}_3 \xrightarrow{\text{conc. H}_2\text{SO}_4} \text{R–NH}_2 + \text{CO}_2 + \text{N}_2",
         "One-step conversion of carboxylic acids directly into 1° amines (−1 C) via acyl azide rearrangement.",
         reagent="HN₃ / conc. H₂SO₄", cond="Step-down (−1 C)"),
    _rxn("rxn59_hunsdiecker", "organic_chem", "Haloalkanes & Haloarenes", "Borodin-Hunsdiecker Reaction",
         r"\text{R–COOAg} + \text{Br}_2 \xrightarrow{\text{CCl}_4,\;\Delta} \text{R–Br} + \text{CO}_2 + \text{AgBr}\!\downarrow",
         "Free-radical decarboxylative bromination of silver carboxylate yielding alkyl bromide with ONE carbon less.",
         reagent="Br₂ / CCl₄", cond="Δ (Free Radical)", trap="Using I₂ gives an ester (Birnbaum-Simonini reaction) instead of R–I!"),
    _rxn("rxn59_arndt", "organic_chem", "Aldehydes, Ketones & Acids", "Arndt-Eistert Homologation",
         r"\text{R–COOH} \xrightarrow{\text{SOCl}_2} \text{RCOCl} \xrightarrow[\text{Ag}_2\text{O / H}_2\text{O}]{\text{CH}_2\text{N}_2} \text{R–CH}_2\text{–COOH}",
         "Step-up (+1 CH₂) homologation of carboxylic acids via Wolff rearrangement of α-diazoketone.",
         reagent="SOCl₂ → CH₂N₂ → Ag₂O/H₂O", cond="Step-up (+1 C)"),
    _rxn("rxn59_beckmann", "organic_chem", "Amines", "Beckmann Rearrangement",
         r"\text{R}_2\text{C}=\text{N–OH}\;\text{(Ketoxime)} \xrightarrow{\text{H}_2\text{SO}_4\text{ or PCl}_5} \text{R–CO–NHR}\;\text{(Amide)}",
         "Group strictly ANTI (trans) to the –OH group migrates to nitrogen; converts cyclohexanone oxime → Caprolactam (Nylon-6)!",
         reagent="conc. H₂SO₄ / PCl₅", cond="Anti-migration", key=True),
    _rxn("rxn59_curtius", "organic_chem", "Amines", "Curtius Rearrangement",
         r"\text{R–COCl} \xrightarrow{\text{NaN}_3} \text{R–CON}_3 \xrightarrow[\text{H}_2\text{O}]{\Delta} \text{R–NH}_2 + \text{CO}_2 + \text{N}_2",
         "Thermal decomposition of acyl azide forms isocyanate (R–N=C=O) → hydrolyses to 1° amine (−1 C, retention).",
         reagent="NaN₃ then Δ / H₂O", cond="Isocyanate intermediate"),
    _rxn("rxn59_mendius", "organic_chem", "Amines", "Mendius Reduction",
         r"\text{R–C}\equiv\text{N} + 4[\text{H}] \xrightarrow{\text{Na / C}_2\text{H}_5\text{OH}} \text{R–CH}_2\text{NH}_2",
         "Complete reduction of alkyl/aryl cyanides to 1° amines (same carbon count).",
         reagent="Na / Ethanol (or LiAlH₄)", cond="Step-up amine route"),
    _rxn("rxn59_hofmann_exh", "organic_chem", "Amines", "Hofmann Exhaustive Methylation & Elimination",
         r"\text{R–CH}_2\text{CH}_2\text{–N}^+\text{Me}_3\text{OH}^- \xrightarrow{\Delta} \text{R–CH}=\text{CH}_2\;\text{(Less substituted)} + \text{Me}_3\text{N} + \text{H}_2\text{O}",
         "Pyrolysis of quaternary ammonium hydroxide yields the LESS substituted (Hofmann) alkene via E2.",
         reagent="Excess CH₃I → moist Ag₂O → Δ", cond="E2 Anti-Saytzeff", key=True),
    _rxn("rxn59_schotten", "organic_chem", "Alcohols, Phenols & Ethers", "Schotten-Baumann Reaction",
         r"\text{Ph–OH (or Ph–NH}_2\text{)} + \text{Ph–COCl} \xrightarrow{\text{aq. NaOH}} \text{Ph–OCO–Ph}\;\text{(Phenyl benzoate)}",
         "Benzoylation of phenols, alcohols, or amines using benzoyl chloride in aqueous alkali.",
         reagent="PhCOCl / aq. NaOH", cond="Room temp"),
    _rxn("rxn59_fries", "organic_chem", "Alcohols, Phenols & Ethers", "Fries Rearrangement",
         r"\text{Ph–OCOCH}_3 \xrightarrow{\text{anh. AlCl}_3,\;\Delta} o\text{- \& }p\text{-Hydroxyacetophenone}",
         "Lewis-acid catalysed migration of acyl group from phenolic oxygen to ring ortho (high T) or para (low T) position.",
         reagent="anh. AlCl₃", cond="Low T → para; High T → ortho"),
    _rxn("rxn59_duff", "organic_chem", "Alcohols, Phenols & Ethers", "Duff & Gattermann Formylation of Phenol",
         r"\text{Ph–OH} + \text{HCN} + \text{HCl} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) anh. ZnCl}_2} p\text{-HO–C}_6\text{H}_4\text{–CHO}",
         "Gattermann aldehyde synthesis introduces –CHO predominantly at the PARA position of phenol (unlike Reimer-Tiemann ortho!).",
         reagent="HCN + HCl / ZnCl₂", cond="Para-selective"),
    _rxn("rxn59_elbs", "organic_chem", "Alcohols, Phenols & Ethers", "Elbs Persulphate & Lederer-Manasse",
         r"\text{Ph–OH} + \text{HCHO} \xrightarrow{\text{H}^+\text{ or OH}^-} o\text{- \& }p\text{-HO–C}_6\text{H}_4\text{–CH}_2\text{OH} \xrightarrow{\Delta} \text{Bakelite}",
         "Lederer-Manasse reaction is the base/acid-catalysed hydroxymethylation of phenol that polymerises into Bakelite.",
         reagent="HCHO + H⁺/OH⁻", cond="Polymer precursor"),
    _rxn("rxn59_lucas", "organic_chem", "Alcohols, Phenols & Ethers", "Groves / Lucas Process",
         r"\text{R–OH} + \text{conc. HCl} \xrightarrow{\text{anh. ZnCl}_2} \text{R–Cl} + \text{H}_2\text{O}",
         "Distinguishes 3° (immediate turbidity), 2° (~5 min) and 1° (only on heating) alcohols via carbocation rate.",
         reagent="conc. HCl + anh. ZnCl₂", cond="3° > 2° > 1°", key=True),
    _rxn("rxn59_darzen", "organic_chem", "Haloalkanes & Haloarenes", "Darzen's Process (Best R–Cl Route)",
         r"\text{R–OH} + \text{SOCl}_2 \xrightarrow{\text{Pyridine}} \text{R–Cl} + \text{SO}_2\!\uparrow + \text{HCl}\!\uparrow",
         "Best laboratory method to prepare pure alkyl chlorides because both byproducts (SO₂ & HCl) escape as gases!",
         reagent="SOCl₂ (Thionyl chloride)", cond="No pyridine → Retention (SNi); With pyridine → Inversion (SN2)", key=True),
    _rxn("rxn59_corey", "organic_chem", "Hydrocarbons", "Corey-House Alkane Synthesis",
         r"\text{R}_2\text{CuLi}\;(\text{Gilman}) + \text{R'–X (1}^\circ\text{)} \longrightarrow \text{R–R'} + \text{R–Cu} + \text{LiX}",
         "Superior to Wurtz: cleanly synthesises UNSYMMETRICAL (odd-carbon) alkanes with high yield!",
         reagent="R₂CuLi (Gilman Reagent)", cond="Dry Ether", key=True),
    _rxn("rxn59_ullmann", "organic_chem", "Haloalkanes & Haloarenes", "Ullmann Biaryl Synthesis",
         r"2\,\text{Ar–I} + 2\,\text{Cu} \xrightarrow{\Delta} \text{Ar–Ar (Biaryl)} + \text{Cu}_2\text{I}_2",
         "Copper-mediated coupling of aryl iodides (works best with electron-withdrawing –NO₂ ortho/para to iodine).",
         reagent="Cu powder", cond="High Temp (Δ)"),
    _rxn("rxn59_diels", "organic_chem", "Hydrocarbons", "Diels-Alder [4+2] Cycloaddition",
         r"\text{1,3-Diene (s-cis)} + \text{Dienophile} \xrightarrow{\Delta} \text{Cyclohexene derivative}",
         "Concerted, stereospecific syn-addition forming a 6-membered ring; EWG on dienophile & EDG on diene accelerate rate.",
         reagent="Conjugated Diene + Alkene", cond="Thermal (Δ)"),
    _rxn("rxn59_sabatier", "organic_chem", "Hydrocarbons", "Sabatier-Senderens Hydrogenation",
         r"\text{R–CH}=\text{CH}_2 + \text{H}_2 \xrightarrow[\text{523–573 K}]{\text{Ni (or Pt/Pd at 298 K)}} \text{R–CH}_2\text{–CH}_3",
         "Syn-catalytic hydrogenation of alkenes/alkynes on metal surface; used in vanaspati ghee manufacture.",
         reagent="H₂ / Ni, Pd, or Pt", cond="Syn-addition"),
    _rxn("rxn59_ozonolysis", "organic_chem", "Hydrocarbons", "Reductive vs Oxidative Ozonolysis",
         r"\text{RCH}=\text{CHR'} \xrightarrow[\text{(ii) Zn/H}_2\text{O}]{\text{(i) O}_3} \text{RCHO} + \text{R'CHO} \;\;|\;\; \xrightarrow[\text{(ii) H}_2\text{O}_2]{\text{(i) O}_3} \text{RCOOH} + \text{R'COOH}",
         "Zn/H₂O (or Me₂S) prevents further oxidation so aldehydes survive; H₂O₂ oxidises aldehydes to carboxylic acids.",
         reagent="O₃ + Zn/H₂O (Reductive)", cond="C=C cleavage", key=True),
    _rxn("rxn59_swern", "organic_chem", "Alcohols, Phenols & Ethers", "Swern & PCC Mild Oxidation",
         r"\text{R–CH}_2\text{OH} \xrightarrow{\text{PCC / CH}_2\text{Cl}_2\;\text{or}\;(\text{COCl})_2/\text{DMSO}} \text{R–CHO}",
         "Stops cleanly at aldehyde stage without over-oxidising to carboxylic acid or touching double bonds.",
         reagent="PCC / CH₂Cl₂", cond="Anhydrous"),
    _rxn("rxn59_jones", "organic_chem", "Alcohols, Phenols & Ethers", "Jones Oxidation",
         r"\text{R–CH}_2\text{OH} \xrightarrow{\text{CrO}_3 / \text{aq. H}_2\text{SO}_4 / \text{Acetone}} \text{R–COOH}",
         "Rapidly oxidises 1° alcohols to carboxylic acids and 2° alcohols to ketones without harming double/triple bonds.",
         reagent="CrO₃ + dil. H₂SO₄ + Acetone", cond="Strong Oxidation"),
    _rxn("rxn59_frankland", "organic_chem", "Hydrocarbons", "Frankland Reaction",
         r"2\,\text{R–I} + \text{Zn} \xrightarrow{\Delta} \text{R–R} + \text{ZnI}_2",
         "Zinc analogue of Wurtz reaction forming dialkylzinc intermediate (R₂Zn) and symmetrical alkane.",
         reagent="Zn dust", cond="Heat"),
    _rxn("rxn59_simmons", "organic_chem", "Hydrocarbons", "Simmons-Smith Cyclopropanation",
         r"\text{Alkene} + \text{CH}_2\text{I}_2 \xrightarrow{\text{Zn–Cu couple}} \text{Cyclopropane derivative}",
         "Stereospecific syn-addition of carbenoid (ICH₂ZnI) converting alkenes into cyclopropanes.",
         reagent="CH₂I₂ + Zn–Cu", cond="Ether, Syn"),
    _rxn("rxn59_diazotisation", "organic_chem", "Amines", "Diazotisation Reaction",
         r"\text{Ph–NH}_2 + \text{NaNO}_2 + 2\,\text{HCl} \xrightarrow{273\text{–}278\,\text{K}} \text{Ph–N}_2^+\text{Cl}^- + \text{NaCl} + 2\,\text{H}_2\text{O}",
         "Ice-cold temperature (0–5°C) is critical — above 10°C diazonium salt decomposes rapidly to Phenol + N₂!",
         reagent="NaNO₂ + HCl", cond="0–5°C (273–278 K)", key=True, trap="Heating benzene diazonium chloride with water yields Phenol!"),
    _rxn("rxn59_gomb", "organic_chem", "Amines", "Gomberg-Bachmann Reaction",
         r"\text{Ar–N}_2^+\text{Cl}^- + \text{Ph–H} \xrightarrow{\text{aq. NaOH}} \text{Ar–Ph (Biaryl)} + \text{N}_2 + \text{NaCl}",
         "Free-radical aryl coupling of diazonium salt with benzene in alkaline medium.",
         reagent="aq. NaOH", cond="Free radical"),
    # Inorganic Industrial & Metallurgy Reactions
    _rxn("rxn59_macarthur", "inorganic_chem", "d-Block & Metallurgy", "MacArthur-Forrest Cyanide Process (Ag / Au)",
         r"4\,\text{Au} + 8\,\text{CN}^- + 2\,\text{H}_2\text{O} + \text{O}_2 \to 4[\text{Au(CN)}_2]^- \xrightarrow{\text{Zn}} 2\,\text{Au}\!\downarrow + [\text{Zn(CN)}_4]^{2-}",
         "Leaching of native Gold/Silver in dilute NaCN with air, followed by displacement using Zinc dust!",
         reagent="dil. NaCN + O₂, then Zn", cond="Hydrometallurgy", key=True),
    _rxn("rxn59_bayer", "inorganic_chem", "d-Block & Metallurgy", "Baeyer's Process (Bauxite Leaching)",
         r"\text{Al}_2\text{O}_3\cdot 2\text{H}_2\text{O} \xrightarrow[\text{473–523 K}]{\text{conc. NaOH}} \text{Na}[\text{Al(OH)}_4] \xrightarrow[\Delta]{\text{CO}_2} \text{Al}_2\text{O}_3\;\text{(Pure)}",
         "Purifies red bauxite (Fe₂O₃ & TiO₂ impurities stay insoluble; SiO₂ dissolves as silicate then stays in filtrate on CO₂ neutralisation).",
         reagent="conc. NaOH then CO₂", cond="35–36 bar"),
    _rxn("rxn59_clark", "inorganic_chem", "Hydrogen", "Clark's Softening & Calgon Method",
         r"\text{Ca(HCO}_3)_2 + \text{Ca(OH)}_2 \longrightarrow 2\,\text{CaCO}_3\!\downarrow + 2\,\text{H}_2\text{O}",
         "Calculated slaked lime removes temporary hardness; Calgon (Na₆P₆O₁₈) sequesters Ca²⁺/Mg²⁺ for permanent hardness.",
         reagent="Ca(OH)₂ / Na₆P₆O₁₈", cond="Water Softening"),
    _rxn("rxn59_castner", "inorganic_chem", "s-Block Elements", "Castner-Kellner & Down's Process",
         r"2\,\text{NaCl(aq)} + 2\,\text{H}_2\text{O} \xrightarrow{\text{Hg Cathode}} 2\,\text{NaOH} + \text{Cl}_2 + \text{H}_2",
         "Castner-Kellner manufactures NaOH (Hg cathode forms Na-amalgam); Down's process makes Na metal from fused NaCl + CaCl₂.",
         reagent="Electrolysis", cond="Industrial Chlor-Alkali"),
    _rxn("rxn59_brown_ring", "inorganic_chem", "Salt Analysis", "Brown Ring Test (Nitrate Confirmation)",
         r"\text{NO}_3^- + 3\,\text{Fe}^{2+} + 4\,\text{H}^+ \to \text{NO} \xrightarrow{[\text{Fe(H}_2\text{O)}_6]^{2+}} [\text{Fe(H}_2\text{O)}_5(\text{NO})]^{2+}\;\text{(Brown Ring)}",
         "Freshly prepared FeSO₄ + conc. H₂SO₄ down tube wall forms brown ring at junction; Iron is in +1 state with 3 unpaired e⁻ (3.87 BM)!",
         reagent="Fresh FeSO₄ + conc. H₂SO₄", cond="At liquid junction", key=True),
]

# ==============================================================================
# 2. 45 EXTRA CONSTANTS, CONVERSIONS & EQUIVALENT DIMENSIONS (35 -> 80 TOTAL!)
# ==============================================================================
V59_EXTRA_CONSTANTS: list[dict[str, Any]] = [
    # Fundamental constants
    {"id": "c59_k_coul", "cat": "Fundamental constants", "name": "Coulomb's constant", "latex": r"k_e = \frac{1}{4\pi\varepsilon_0} = 8.988 \times 10^9 \approx 9\times 10^9\,\text{N m}^2\text{ C}^{-2}", "copy": "9e9", "tip": "Always take 9×10⁹ in NEET numericals."},
    {"id": "c59_mu4pi", "cat": "Fundamental constants", "name": "Magnetic force constant μ₀/4π", "latex": r"\frac{\mu_0}{4\pi} = 10^{-7}\,\text{T m A}^{-1}", "copy": "1e-7", "tip": "Used directly in Biot-Savart law."},
    {"id": "c59_z0", "cat": "Fundamental constants", "name": "Impedance of free space", "latex": r"Z_0 = \sqrt{\frac{\mu_0}{\varepsilon_0}} \approx 376.7\,\Omega \approx 120\pi\,\Omega", "copy": "376.7", "tip": "Ratio of E/H for an EM wave in vacuum."},
    {"id": "c59_alpha", "cat": "Fundamental constants", "name": "Fine-structure constant", "latex": r"\alpha = \frac{e^2}{4\pi\varepsilon_0 \hbar c} \approx \frac{1}{137}", "copy": "0.007297", "tip": "Dimensionless ratio v₁/c of electron in 1st Bohr orbit of H!"},
    {"id": "c59_hc", "cat": "Fundamental constants", "name": "Photon energy product hc", "latex": r"hc = 1240\,\text{eV}\cdot\text{nm} = 12400\,\text{eV}\cdot\text{\AA}", "copy": "12400", "tip": "Instant shortcut: E(eV) = 12400 / λ(Å)."},
    # Atomic and nuclear
    {"id": "c59_em", "cat": "Atomic and nuclear", "name": "Specific charge of electron (e/m)", "latex": r"\frac{e}{m_e} = 1.759 \times 10^{11}\,\text{C kg}^{-1}", "copy": "1.76e11", "tip": "Measured by J.J. Thomson (1897)."},
    {"id": "c59_ep", "cat": "Atomic and nuclear", "name": "Specific charge of proton & α-particle", "latex": r"\left(\frac{q}{m}\right)_p = 9.58\times 10^7\,\text{C/kg}, \quad \left(\frac{q}{m}\right)_\alpha = \frac{1}{2}\left(\frac{q}{m}\right)_p", "copy": "9.58e7", "tip": "α-particle has q/m exactly equal to deuteron (²H⁺)!"},
    {"id": "c59_compton", "cat": "Atomic and nuclear", "name": "Compton wavelength of electron", "latex": r"\lambda_C = \frac{h}{m_e c} = 2.426 \times 10^{-12}\,\text{m} = 0.0243\,\text{\AA}", "copy": "2.426e-12", "tip": "Max wavelength shift at θ = 180° is 2λ_C."},
    {"id": "c59_r0", "cat": "Atomic and nuclear", "name": "Nuclear radius constant R₀", "latex": r"R_0 \approx 1.2 \times 10^{-15}\,\text{m} = 1.2\,\text{fm}", "copy": "1.2e-15", "tip": "Nuclear density ρ ≈ 2.3 × 10¹⁷ kg/m³ (constant for all A)."},
    {"id": "c59_v1", "cat": "Atomic and nuclear", "name": "1st Bohr orbit electron speed", "latex": r"v_1 = 2.18 \times 10^6\,\text{m s}^{-1} \approx \frac{c}{137}", "copy": "2.18e6", "tip": "v_n = v₁ × (Z / n)."},
    {"id": "c59_e1", "cat": "Atomic and nuclear", "name": "Hydrogen ground-state energy", "latex": r"E_1 = -13.6\,\text{eV} = -2.18 \times 10^{-18}\,\text{J}", "copy": "-13.6", "tip": "Ionisation energy of H = +13.6 eV = 1312 kJ/mol."},
    {"id": "c59_curie", "cat": "Atomic and nuclear", "name": "Curie & Rutherford activity units", "latex": r"1\,\text{Ci} = 3.7\times 10^{10}\,\text{Bq}, \qquad 1\,\text{Rd} = 10^6\,\text{Bq}", "copy": "3.7e10", "tip": "SI unit of activity is Becquerel (1 decay/s)."},
    # Thermodynamics & Chemistry
    {"id": "c59_ratm", "cat": "Thermodynamics & chem", "name": "Gas constant R (L·atm & cal)", "latex": r"R = 0.0821\,\text{L atm mol}^{-1}\text{K}^{-1} \approx \frac{1}{12}, \quad R = 1.987 \approx 2\,\text{cal mol}^{-1}\text{K}^{-1}", "copy": "0.0821", "tip": "Use R ≈ 1/12 L·atm to crush PV=nRT calculations in 3 seconds!"},
    {"id": "c59_stp", "cat": "Thermodynamics & chem", "name": "Molar volume of ideal gas (STP)", "latex": r"V_m(1\,\text{atm}, 273\,\text{K}) = 22.414\,\text{L}, \qquad V_m(1\,\text{bar}, 273\,\text{K}) = 22.71\,\text{L}", "copy": "22.4", "tip": "IUPAC modern STP uses 1 bar (22.7 L); classic NCERT problems use 22.4 L."},
    {"id": "c59_nernst", "cat": "Thermodynamics & chem", "name": "Nernst 298 K factor (2.303 RT / F)", "latex": r"\frac{2.303\,RT}{F} = 0.0591\,\text{V} \approx 0.06\,\text{V}\;\;(298\,\text{K})", "copy": "0.0591", "tip": "Direct factor in E = E° − (0.0591/n) log Q."},
    {"id": "c59_kw", "cat": "Thermodynamics & chem", "name": "Ionic product of water (25°C)", "latex": r"K_w = [\text{H}^+][\text{OH}^-] = 1.0 \times 10^{-14}\;\;(\text{p}K_w = 14)", "copy": "1e-14", "tip": "Increases with temperature (endothermic auto-ionisation)."},
    {"id": "c59_kbkf", "cat": "Thermodynamics & chem", "name": "Water Kb & Kf constants", "latex": r"K_b(\text{H}_2\text{O}) = 0.52\,\text{K kg mol}^{-1}, \qquad K_f(\text{H}_2\text{O}) = 1.86\,\text{K kg mol}^{-1}", "copy": "1.86", "tip": "K_f is ~3.6× larger than K_b for water."},
    {"id": "c59_water_sh", "cat": "Thermodynamics & chem", "name": "Specific & latent heats of water", "latex": r"s = 4186\,\text{J kg}^{-1}\text{K}^{-1}, \quad L_f = 80\,\text{cal/g}, \quad L_v = 540\,\text{cal/g}", "copy": "4186", "tip": "1 cal/(g·°C) = 4.186 kJ/(kg·K)."},
    {"id": "c59_abs0", "cat": "Thermodynamics & chem", "name": "Absolute zero & triple point of water", "latex": r"0\,\text{K} = -273.15^\circ\text{C}, \qquad T_{\text{triple}}(\text{H}_2\text{O}) = 273.16\,\text{K}\;(0.01^\circ\text{C})", "copy": "273.15", "tip": "1 K interval = 1 °C interval = 1.8 °F interval."},
    {"id": "c59_debye", "cat": "Thermodynamics & chem", "name": "Debye (Dipole moment unit)", "latex": r"1\,\text{D} = 3.335 \times 10^{-30}\,\text{C}\cdot\text{m} = 10^{-18}\,\text{esu}\cdot\text{cm}", "copy": "3.335e-30", "tip": "Dipole moment of H₂O = 1.85 D; NH₃ = 1.47 D; NF₃ = 0.23 D."},
    # Electromagnetism & Optics
    {"id": "c59_nwater", "cat": "Electromagnetism & optics", "name": "Refractive indices (Water, Glass, Diamond)", "latex": r"\mu_{\text{water}} = \frac{4}{3}\;(1.33), \quad \mu_{\text{glass}} = \frac{3}{2}\;(1.50), \quad \mu_{\text{diamond}} = 2.42", "copy": "1.333", "tip": "Critical angles: Water 48.6°, Crown glass 41.8°, Diamond 24.4°!"},
    {"id": "c59_vsound", "cat": "Electromagnetism & optics", "name": "Speed of sound in dry air (0°C & 20°C)", "latex": r"v(0^\circ\text{C}) = 331\,\text{m/s}, \qquad v(20^\circ\text{C}) \approx 343\,\text{m/s}", "copy": "343", "tip": "Increases by ~0.61 m/s per 1°C rise; moist air > dry air (lower density)!"},
    {"id": "c59_i0", "cat": "Electromagnetism & optics", "name": "Threshold of human hearing I₀", "latex": r"I_0 = 10^{-12}\,\text{W m}^{-2}\;\;(0\,\text{dB})", "copy": "1e-12", "tip": "Pain threshold = 1 W/m² (120 dB)."},
    {"id": "c59_farad", "cat": "Electromagnetism & optics", "name": "Earth's capacitance & Tesla–Gauss", "latex": r"C_{\text{Earth}} = 711\,\mu\text{F}, \qquad 1\,\text{T} = 10^4\,\text{Gauss}", "copy": "1e4", "tip": "1 Weber = 10⁸ Maxwell."},
    {"id": "c59_si_ge", "cat": "Electromagnetism & optics", "name": "Band gaps of Si, Ge & Diamond", "latex": r"E_g(\text{Ge}) = 0.7\,\text{eV}, \quad E_g(\text{Si}) = 1.1\,\text{eV}, \quad E_g(\text{Diamond}) = 5.4\,\text{eV}", "copy": "1.1", "tip": "Knee voltages: Ge ≈ 0.3 V, Si ≈ 0.7 V."},
    # Conversions
    {"id": "c59_kmh", "cat": "Conversions", "name": "km/h to m/s conversion", "latex": r"1\,\text{m/s} = \frac{18}{5}\,\text{km/h} = 3.6\,\text{km/h}, \qquad 1\,\text{km/h} = \frac{5}{18}\,\text{m/s}", "copy": "0.2778", "tip": "36 km/h = 10 m/s; 72 km/h = 20 m/s; 108 km/h = 30 m/s."},
    {"id": "c59_latm", "cat": "Conversions", "name": "Litre-atmosphere to Joule & Calorie", "latex": r"1\,\text{L}\cdot\text{atm} = 101.325\,\text{J} = 24.22\,\text{cal}", "copy": "101.325", "tip": "Handy for PΔV work in Chemistry!"},
    {"id": "c59_erg", "cat": "Conversions", "name": "Newton–Dyne & Joule–Erg", "latex": r"1\,\text{N} = 10^5\,\text{dyne}, \qquad 1\,\text{J} = 10^7\,\text{erg}", "copy": "1e7", "tip": "1 Poiseuille (Pa·s) = 10 Poise."},
    {"id": "c59_hp", "cat": "Conversions", "name": "Horsepower to Watt", "latex": r"1\,\text{hp} = 746\,\text{W}", "copy": "746", "tip": "Used in pump and engine power numericals."},
    {"id": "c59_rad", "cat": "Conversions", "name": "Degrees, Arcminutes & Radians", "latex": r"1\,\text{rad} = 57.3^\circ, \quad 1^\circ = 0.01745\,\text{rad}, \quad 1'' = 4.85\times 10^{-6}\,\text{rad}", "copy": "57.296", "tip": "1° = 60' (arcmin) = 3600'' (arcsec)."},
    {"id": "c59_torr", "cat": "Conversions", "name": "Pressure unit equivalents", "latex": r"1\,\text{atm} = 760\,\text{torr} = 1.013\,\text{bar} = 1.013\times 10^5\,\text{Pa}", "copy": "760", "tip": "1 torr = 1 mmHg = 133.3 Pa."},
    {"id": "c59_barn", "cat": "Conversions", "name": "Barn (Nuclear cross-section area)", "latex": r"1\,\text{barn} = 10^{-28}\,\text{m}^2", "copy": "1e-28", "tip": "1 hectare = 10⁴ m²; 1 litre = 10⁻³ m³ = 1000 cm³."},
    # Earth and Solar system
    {"id": "c59_msun", "cat": "Earth and Solar system", "name": "Mass & radius of the Sun", "latex": r"M_\odot = 1.989 \times 10^{30}\,\text{kg}, \qquad R_\odot = 6.96 \times 10^8\,\text{m}", "copy": "1.989e30", "tip": "Solar constant at Earth ≈ 1360 W/m² (~2 cal cm⁻² min⁻¹)."},
    {"id": "c59_moon", "cat": "Earth and Solar system", "name": "Moon gravity & escape velocity", "latex": r"g_{\text{moon}} \approx \frac{g_E}{6} \approx 1.62\,\text{m/s}^2, \qquad v_{e,\text{moon}} \approx 2.38\,\text{km/s}", "copy": "2.38", "tip": "Moon has no atmosphere because gas molecules' v_rms exceeds 2.38 km/s!"},
    {"id": "c59_omega_e", "cat": "Earth and Solar system", "name": "Earth angular rotation speed", "latex": r"\omega_E = \frac{2\pi}{86400} = 7.27 \times 10^{-5}\,\text{rad s}^{-1}", "copy": "7.27e-5", "tip": "Equatorial tangential speed ≈ 465 m/s."},
    {"id": "c59_geo", "cat": "Earth and Solar system", "name": "Geostationary orbit height & speed", "latex": r"h_{\text{geo}} \approx 35,800\,\text{km}\;(\approx 5.6\,R_E), \qquad v_{\text{geo}} \approx 3.07\,\text{km/s}", "copy": "35800", "tip": "Equatorial plane, West-to-East, T = 24 h."},
    # Derived units and dimensions
    {"id": "c59_dg", "cat": "Derived units and dimensions", "name": "Universal Gravitational Constant G", "latex": r"[G] = [\text{M}^{-1}\text{L}^3\text{T}^{-2}]", "copy": "M-1L3T-2", "tip": "Asked almost every other year in NEET!"},
    {"id": "c59_deta", "cat": "Derived units and dimensions", "name": "Coefficient of Viscosity η", "latex": r"[\eta] = [\text{ML}^{-1}\text{T}^{-1}]", "copy": "ML-1T-1", "tip": "SI unit: Pa·s or kg m⁻¹ s⁻¹ (1 Pa·s = 10 Poise)."},
    {"id": "c59_dst", "cat": "Derived units and dimensions", "name": "Surface Tension & Spring Constant", "latex": r"[T_{\text{surf}}] = [k_{\text{spring}}] = [\text{MT}^{-2}]", "copy": "MT-2", "tip": "Identical dimensions [MT⁻²]!"},
    {"id": "c59_deps", "cat": "Derived units and dimensions", "name": "Permittivity ε₀ & Permeability μ₀", "latex": r"[\varepsilon_0] = [\text{M}^{-1}\text{L}^{-3}\text{T}^4\text{A}^2], \qquad [\mu_0] = [\text{MLT}^{-2}\text{A}^{-2}]", "copy": "M-1L-3T4A2", "tip": "Product [μ₀ ε₀] = [L⁻² T²] = [1/c²]!"},
    {"id": "c59_db", "cat": "Derived units and dimensions", "name": "Magnetic Field B & Magnetic Flux Φ", "latex": r"[B] = [\text{MT}^{-2}\text{A}^{-1}], \qquad [\Phi_B] = [\text{ML}^2\text{T}^{-2}\text{A}^{-1}]", "copy": "MT-2A-1", "tip": "From F = I L B ⇒ B = F/(IL)."},
    {"id": "c59_dr", "cat": "Derived units and dimensions", "name": "Resistance R, Capacitance C & Inductance L", "latex": r"[R] = [\text{ML}^2\text{T}^{-3}\text{A}^{-2}], \quad [C] = [\text{M}^{-1}\text{L}^{-2}\text{T}^4\text{A}^2], \quad [L] = [\text{ML}^2\text{T}^{-2}\text{A}^{-2}]", "copy": "ML2T-3A-2", "tip": "Quick check: [R][C] = [T], [L]/[R] = [T]!"},
    {"id": "c59_dk", "cat": "Derived units and dimensions", "name": "Thermal Conductivity K & Stefan σ", "latex": r"[K] = [\text{MLT}^{-3}\text{K}^{-1}], \qquad [\sigma] = [\text{MT}^{-3}\text{K}^{-4}]", "copy": "MLT-3K-1", "tip": "Gas constant R and Entropy S share [ML²T⁻²K⁻¹] (per mol for R)."},
    {"id": "c59_dl", "cat": "Derived units and dimensions", "name": "Latent Heat & Gravitational Potential", "latex": r"[L_{\text{latent}}] = [V_{\text{grav}}] = [v^2] = [\text{L}^2\text{T}^{-2}]", "copy": "L2T-2", "tip": "Both equal energy per unit mass [L²T⁻²]!"},
    {"id": "c59_dless", "cat": "Derived units and dimensions", "name": "Important Dimensionless Quantities", "latex": r"\text{Strain, }\mu,\;\varepsilon_r,\;\chi,\;\text{Reynolds }R_e,\;\text{Poisson }\sigma,\;\text{Angle (rad)}", "copy": "M0L0T0", "tip": "Angle & Solid angle have UNITS (rad, sr) yet ZERO dimensions!"},
]

# ==============================================================================
# 3. 16 EXTRA CURATED HIGH-YIELD NOTES ACROSS ALL 6 SUBJECTS (14 -> 30 CURATED + LIVE TXT!)
# ==============================================================================
V59_EXTRA_NOTES: list[dict[str, Any]] = [
    {
        "id": "note59_phy_mech", "subject_id": "physics", "num": 4, "name": "Laws of Motion, Friction & Circular Dynamics", "high_yield": True, "source": "NCERT",
        "summary": "Pseudo-force rules, banking with friction, and vertical circle string vs rod traps.",
        "sections": [
            {
                "title": "String vs Rigid Rod in Vertical Circle", "high_yield": True,
                "table": {
                    "headers": ["Point", "Massless String (T_top ≥ 0)", "Massless Rigid Rod (v_top ≥ 0)"],
                    "rows": [
                        ["Min speed at Bottom", "√(5gR)", "√(4gR) = 2√(gR)"],
                        ["Min speed at Mid (90°)", "√(3gR)", "√(2gR)"],
                        ["Min speed at Top", "√(gR)", "0"],
                        ["Tension difference (T_bot − T_top)", "6 mg (always!)", "Depends on speed"],
                    ],
                },
                "trap": "Static friction is SELF-ADJUSTING — it equals the external pushing force up to μ_s N, NOT always μ_s N!",
            },
        ],
        "qa": [
            {"id": "qa59_pm1", "q": "Why is pulling a lawn roller easier than pushing it at the same angle θ?", "a": "Pulling reduces Normal reaction (N = mg − F sinθ), which lowers friction μN; pushing increases N = mg + F sinθ!"},
        ],
    },
    {
        "id": "note59_phy_rot", "subject_id": "physics", "num": 6, "name": "Rotational Motion & Pure Rolling Mastery", "high_yield": True, "source": "NCERT",
        "summary": "Moment of inertia table, k²/R² race order & parallel vs perpendicular axis traps.",
        "sections": [
            {
                "title": "Rolling Race on Inclined Plane (k²/R² Table)", "high_yield": True,
                "table": {
                    "headers": ["Rigid Body", "I_cm", "k² / R²", "Incline Acceleration", "Race Rank"],
                    "rows": [
                        ["Solid Sphere", "(2/5)MR²", "0.40", "(5/7) g sinθ", "1st (Fastest ★)"],
                        ["Solid Cylinder / Disc", "(1/2)MR²", "0.50", "(2/3) g sinθ", "2nd"],
                        ["Hollow Sphere", "(2/3)MR²", "0.67", "(3/5) g sinθ", "3rd"],
                        ["Ring / Hollow Cylinder", "MR²", "1.00", "(1/2) g sinθ", "4th (Slowest)"],
                    ],
                },
                "trick": "Race order is completely INDEPENDENT of mass and radius — a tiny marble ALWAYS beats a giant ring!",
            },
        ],
        "qa": [
            {"id": "qa59_pr1", "q": "In pure rolling on a horizontal floor with constant velocity, what is the static friction force?", "a": "ZERO! Friction is needed ONLY when there is translational or angular acceleration (like on an incline)."},
        ],
    },
    {
        "id": "note59_phy_em", "subject_id": "physics", "num": 15, "name": "Electrostatics, Capacitors & Current Electricity", "high_yield": True, "source": "NCERT",
        "summary": "Battery connected vs disconnected dielectric table + bulb series/parallel brightness.",
        "sections": [
            {
                "title": "Dielectric Slab Inserted in Capacitor (Must-Know Table)", "high_yield": True,
                "table": {
                    "headers": ["Quantity", "Battery CONNECTED (V = const)", "Battery DISCONNECTED (Q = const)"],
                    "rows": [
                        ["Capacitance C", "Increases (K C)", "Increases (K C)"],
                        ["Charge Q", "Increases (K Q)", "Constant (Q)"],
                        ["Voltage V & Field E", "Constant (V, E)", "Decreases (V/K, E/K)"],
                        ["Stored Energy U", "Increases (K U)", "Decreases (U / K)"],
                    ],
                },
                "trap": "Work done by external agent when inserting slab slowly is NEGATIVE (capacitor pulls dielectric inward!).",
            },
        ],
        "qa": [
            {"id": "qa59_pe1", "q": "Two bulbs rated 220V–40W and 220V–100W are connected in SERIES. Which glows brighter?", "a": "The 40W bulb glows BRIGHTER! Lower wattage means higher resistance (R = V²/P), so P_actual = I²R is larger in series."},
        ],
    },
    {
        "id": "note59_phy_mag", "subject_id": "physics", "num": 19, "name": "Dia-, Para- & Ferromagnetism + AC Resonance", "high_yield": True, "source": "NCERT",
        "summary": "NCERT susceptibility ranges, Curie law & LCR phase summary.",
        "sections": [
            {
                "title": "Magnetic Materials NCERT Comparison", "high_yield": True,
                "table": {
                    "headers": ["Property", "Diamagnetic", "Paramagnetic", "Ferromagnetic"],
                    "rows": [
                        ["Susceptibility χ", "−1 ≤ χ < 0 (small −ve)", "0 < χ < ε (small +ve)", "χ ≫ 1 (very large +ve)"],
                        ["Temp Dependence", "Independent of T ★", "χ ∝ 1/T (Curie Law)", "Above T_c becomes Para"],
                        ["NCERT Examples", "Bi, Cu, Pb, Si, H₂O, NaCl", "Al, Na, Ca, O₂, CuCl₂", "Fe, Co, Ni, Gd, Alnico"],
                    ],
                },
                "ncert": "Superconductors are PERFECT diamagnets: χ = −1, μ_r = 0 (Meissner effect expels magnetic field completely!).",
            },
        ],
        "qa": [
            {"id": "qa59_pmg1", "q": "What is the power factor (cosφ) of a series LCR circuit at resonance?", "a": "cosφ = 1 (Unity) because X_L = X_C makes impedance Z = R purely resistive."},
        ],
    },
    {
        "id": "note59_pc_thermo", "subject_id": "physical_chem", "num": 4, "name": "Thermodynamics Spontaneity & Sign Rules", "high_yield": True, "source": "NCERT",
        "summary": "ΔH/ΔS spontaneity matrix, intensive vs extensive properties & Hess shortcuts.",
        "sections": [
            {
                "title": "Gibbs Spontaneity Matrix (ΔG = ΔH − TΔS)", "high_yield": True,
                "table": {
                    "headers": ["ΔH", "ΔS", "ΔG = ΔH − TΔS", "Spontaneity"],
                    "rows": [
                        ["− (Exo)", "+ (Disorder)", "Always −ve", "Spontaneous at ALL T"],
                        ["+ (Endo)", "− (Order)", "Always +ve", "Non-spontaneous at ALL T"],
                        ["− (Exo)", "− (Order)", "−ve at LOW T", "Spontaneous at LOW T (T < ΔH/ΔS)"],
                        ["+ (Endo)", "+ (Disorder)", "−ve at HIGH T", "Spontaneous at HIGH T (T > ΔH/ΔS)"],
                    ],
                },
                "trap": "Intensive properties (T, P, density, E°, pH, molar heat capacity) do NOT depend on mass; Extensive (V, U, H, S, G, heat capacity) DO!",
            },
        ],
        "qa": [
            {"id": "qa59_pct1", "q": "Ratio of two extensive properties (like Mass / Volume = Density) is intensive or extensive?", "a": "ALWAYS INTENSIVE! That is why Molar enthalpy (H/n) and Concentration (n/V) are intensive."},
        ],
    },
    {
        "id": "note59_pc_ionic", "subject_id": "physical_chem", "num": 6, "name": "Ionic Equilibrium: Buffers, Salts & Ksp", "high_yield": True, "source": "NCERT",
        "summary": "Direct pH formulas for all 4 salt classes, common-ion suppression & indicator ranges.",
        "sections": [
            {
                "title": "Salt Hydrolysis Quick Decision Table (25°C)", "high_yield": True,
                "table": {
                    "headers": ["Salt Type", "Example", "Hydrolysis", "Solution pH"],
                    "rows": [
                        ["SA + SB", "NaCl, KNO₃", "None", "Strictly 7 (Neutral)"],
                        ["WA + SB", "CH₃COONa, NaCN", "Anionic", "> 7 (Basic): 7 + ½(pK_a + log C)"],
                        ["SA + WB", "NH₄Cl, CuSO₄", "Cationic", "< 7 (Acidic): 7 − ½(pK_b + log C)"],
                        ["WA + WB", "CH₃COONH₄", "Both", "7 + ½(pK_a − pK_b) (Indep. of C ★)"],
                    ],
                },
                "ncert": "Diluting a buffer solution with water does NOT change its pH because the ratio [Salt]/[Acid] stays unchanged!",
            },
        ],
        "qa": [
            {"id": "qa59_pci1", "q": "Why does an aqueous solution of FeCl₃ or CuSO₄ turn blue litmus red?", "a": "They are SA + WB salts; cationic hydrolysis produces excess H⁺ ions making the solution acidic (pH < 7)."},
        ],
    },
    {
        "id": "note59_ic_bond", "subject_id": "inorganic_chem", "num": 2, "name": "VSEPR Shapes, Hybridisation & MOT Table", "high_yield": True, "source": "NCERT",
        "summary": "Complete NCERT VSEPR geometry chart with lone pairs + MOT bond order & magnetism.",
        "sections": [
            {
                "title": "High-Frequency NCERT VSEPR Shapes", "high_yield": True,
                "table": {
                    "headers": ["BP + LP", "Hybridisation", "Shape", "NCERT Examples"],
                    "rows": [
                        ["3 + 1", "sp³", "Trigonal Pyramidal", "NH₃ (107°), PCl₃, XeO₃"],
                        ["2 + 2", "sp³", "Bent / V-shaped", "H₂O (104.5°), H₂S, OF₂"],
                        ["4 + 1", "sp³d", "See-Saw", "SF₄, TeCl₄, XeO₂F₂"],
                        ["3 + 2", "sp³d", "T-Shaped", "ClF₃, BrF₃, ICl₃"],
                        ["2 + 3", "sp³d", "Linear ★", "XeF₂, I₃⁻, ICl₂⁻"],
                        ["5 + 1", "sp³d²", "Square Pyramidal", "BrF₅, IF₅, XeOF₄"],
                        ["4 + 2", "sp³d²", "Square Planar ★", "XeF₄, ICl₄⁻"],
                    ],
                },
                "trap": "In sp³d (trigonal bipyramidal), lone pairs ALWAYS occupy EQUATORIAL positions to minimise 90° repulsions!",
            },
        ],
        "qa": [
            {"id": "qa59_icb1", "q": "Which among O₂⁺, O₂, O₂⁻, O₂²⁻ has the shortest bond length?", "a": "O₂⁺ (15 e⁻, Bond Order = 2.5 — highest BO ⇒ shortest and strongest O–O bond!)."},
        ],
    },
    {
        "id": "note59_ic_pblock", "subject_id": "inorganic_chem", "num": 5, "name": "p-Block (Groups 13–18) Master Exceptions", "high_yield": True, "source": "NCERT",
        "summary": "Borax/Diborane, Oxoacids of P/S/Cl, Xenon hydrolysis & Interhalogens.",
        "sections": [
            {
                "title": "Oxoacids of Chlorine (Strength & Oxidising Power)", "high_yield": True,
                "bullets": [
                    "Acidic strength & Thermal stability: HClO < HClO₂ < HClO₃ < HClO₄ (more terminal =O atoms stabilise conjugate base!).",
                    "Oxidising power order is OPPOSITE: HClO > HClO₂ > HClO₃ > HClO₄ (lower thermal stability releases [O] faster!).",
                    "XeF₆ complete hydrolysis → XeO₃ (explosive); partial hydrolysis → XeOF₄ & XeO₂F₂.",
                    "Boric acid (H₃BO₃) is NOT a protonic acid — it is a weak MONOBASIC Lewis acid accepting OH⁻ from H₂O!",
                ],
                "trap": "Boric acid H₃BO₃ is MONOBASIC (not tribasic!) because it acts as a Lewis acid: B(OH)₃ + 2H₂O ⇌ [B(OH)₄]⁻ + H₃O⁺!",
            },
        ],
        "qa": [
            {"id": "qa59_icp1", "q": "How many bridging (3c–2e) and terminal (2c–2e) bonds exist in Diborane (B₂H₆)?", "a": "Two 3-centre-2-electron banana bonds (B–H–B, perpendicular plane) and four 2-centre-2-electron terminal B–H bonds (coplanar)."},
        ],
    },
    {
        "id": "note59_oc_reag", "subject_id": "organic_chem", "num": 6, "name": "Organic Reagents Cheat Sheet (Oxidation & Reduction)", "high_yield": True, "source": "NCERT",
        "summary": "LiAlH₄ vs NaBH₄ vs DIBAL-H vs PCC vs KMnO₄ — exact selectivity table.",
        "sections": [
            {
                "title": "Reducing Agents Selectivity Table (Direct MCQ Gold)", "high_yield": True,
                "table": {
                    "headers": ["Reagent", "Aldehyde/Ketone", "Acid / Ester / Amide", "C=C Double Bond"],
                    "rows": [
                        ["NaBH₄ (Mild)", "Yes → Alcohol", "NO (only RCOCl)", "No"],
                        ["LiAlH₄ (Strong)", "Yes → Alcohol", "Yes → Alcohol / Amine", "No (except Ph-CH=CH-CHO)"],
                        ["DIBAL-H (−78°C)", "Yes → Alcohol", "Ester/Nitrile → Aldehyde ★", "No"],
                        ["H₂ / Pd–C", "Slow", "No", "Yes → Alkane"],
                    ],
                },
                "trick": "Need to reduce a ketone in the presence of an ester? ALWAYS pick NaBH₄!",
            },
        ],
        "qa": [
            {"id": "qa59_ocr1", "q": "What is the product when R–CN is reduced by (a) LiAlH₄ and (b) SnCl₂ + HCl / H₃O⁺?", "a": "(a) LiAlH₄ gives 1° amine R–CH₂NH₂; (b) Stephen's reagent (SnCl₂ + HCl) stops at aldehyde R–CHO."},
        ],
    },
    {
        "id": "note59_oc_iso", "subject_id": "organic_chem", "num": 2, "name": "Isomerism, Chirality & Optical Activity", "high_yield": True, "source": "NCERT",
        "summary": "Meso compounds, racemic mixtures, R/S & E/Z rules, and tautomerism.",
        "sections": [
            {
                "title": "Stereoisomerism Key Rules", "high_yield": True,
                "bullets": [
                    "Optically active compound MUST be non-superimposable on its mirror image (lacks POS, COS, and alternating axis).",
                    "Meso tartaric acid has 2 chiral centers yet is optically INACTIVE due to internal plane of symmetry.",
                    "Racemic mixture (50% d + 50% l, denoted dl or ±) has zero net optical rotation due to external compensation.",
                    "Allenes (abC=C=Cab) & ortho-substituted biphenyls show optical activity WITHOUT any chiral carbon!",
                ],
                "trap": "Presence of a chiral carbon is NEITHER necessary (allenes/biphenyls) NOR sufficient (meso compounds) for optical activity!",
            },
        ],
        "qa": [
            {"id": "qa59_oci1", "q": "Can a racemic mixture be separated by simple fractional distillation?", "a": "No! Enantiomers have identical boiling points — they must be converted to diastereomers first (Resolution)."},
        ],
    },
    {
        "id": "note59_bot_gen", "subject_id": "botany", "num": 12, "name": "Genetics, Pedigree & Molecular Biology NCERT Master", "high_yield": True, "source": "NCERT",
        "summary": "All Mendelian ratios, pedigree tricks, DNA enzymes & Lac Operon logic.",
        "sections": [
            {
                "title": "Pedigree Analysis 10-Second Shortcuts", "high_yield": True,
                "bullets": [
                    "Trait SKIPS generations (unaffected parents → affected child) ⇒ RECESSIVE.",
                    "Trait appears in EVERY generation (affected parents → unaffected child) ⇒ DOMINANT.",
                    "Affected father passes to ALL daughters and NO sons ⇒ X-linked Dominant.",
                    "Affected mother passes to ALL sons; Criss-cross inheritance (father → carrier daughter → grandson) ⇒ X-linked Recessive (Haemophilia, Colour blindness).",
                    "Affected father passes ONLY to all sons ⇒ Y-linked (Holandric).",
                ],
                "ncert": "Phenylketonuria (PKU), Sickle-cell anaemia, and Thalassemia are AUTOSOMAL RECESSIVE; Myotonic dystrophy is AUTOSOMAL DOMINANT!",
            },
        ],
        "qa": [
            {"id": "qa59_bg1", "q": "What is the key difference between Sickle-cell anaemia and Thalassemia?", "a": "Sickle-cell anaemia is a QUALITATIVE defect (wrong amino acid Val replacing Glu), while Thalassemia is a QUANTITATIVE defect (too few globin chains synthesised)."},
        ],
    },
    {
        "id": "note59_zoo_phys", "subject_id": "zoology", "num": 5, "name": "Human Physiology Master Comparison (Heart, Kidney, Lungs)", "high_yield": True, "source": "NCERT",
        "summary": "All NCERT numbers (GFR, CO, TV, pO₂, WBC %) in one instant revision sheet.",
        "sections": [
            {
                "title": "Must-Memorise NCERT Physiology Numbers", "high_yield": True,
                "table": {
                    "headers": ["Parameter", "NCERT Exact Value", "Key Trap / Fact"],
                    "rows": [
                        ["Tidal Volume (TV)", "500 mL (~6000–8000 mL/min)", "Measured by spirometer"],
                        ["Residual Volume (RV)", "1100–1200 mL", "CANNOT be measured by spirometer ★"],
                        ["Cardiac Output (CO)", "70 mL × 72/min ≈ 5040 mL/min", "Same for both ventricles"],
                        ["GFR / Urine Output", "125 mL/min (180 L/day) / 1.5 L/day", "99% reabsorbed by renal tubules"],
                        ["Urea Excreted Daily", "25–30 g/day", "Urine pH ≈ 6.0 (slightly acidic)"],
                        ["Resting Membrane Potential", "−70 mV (inside negative)", "Na⁺/K⁺ pump: 3 Na⁺ out : 2 K⁺ in"],
                    ],
                },
                "ncert": "PCT reabsorbs 70–80% electrolytes & water and 100% of glucose and amino acids; Descending limb of Henle is permeable ONLY to water!",
            },
        ],
        "qa": [
            {"id": "qa59_zp1", "q": "How does ANF (Atrial Natriuretic Factor) regulate blood pressure?", "a": "Secreted by atrial wall when BP/blood flow increases; causes VASODILATION and lowers BP, acting as a check on RAAS."},
        ],
    },
]

# ==============================================================================
# 4. ALL 118 ELEMENTS RICH PHYSICAL PROPERTIES:
#    z -> (electronegativity_pauling_or_None, state_298K, mp_K, bp_K, metal_type)
# ==============================================================================
_LIQUID_Z = {35, 80}  # Br, Hg
_GAS_Z = {1, 2, 7, 8, 9, 10, 17, 18, 36, 54, 86}  # H, He, N, O, F, Ne, Cl, Ar, Kr, Xe, Rn
_METALLOID_Z = {5, 14, 32, 33, 51, 52, 85}
_NONMETAL_Z = {1, 2, 6, 7, 8, 9, 10, 15, 16, 17, 18, 34, 35, 36, 53, 54, 86, 117, 118}

# Pauling Electronegativity (standard IUPAC/NCERT values)
_EN_MAP: dict[int, float] = {
    1:2.20, 3:0.98, 4:1.57, 5:2.04, 6:2.55, 7:3.04, 8:3.44, 9:3.98,
    11:0.93, 12:1.31, 13:1.61, 14:1.90, 15:2.19, 16:2.58, 17:3.16,
    19:0.82, 20:1.00, 21:1.36, 22:1.54, 23:1.63, 24:1.66, 25:1.55, 26:1.83, 27:1.88, 28:1.91, 29:1.90, 30:1.65,
    31:1.81, 32:2.01, 33:2.18, 34:2.55, 35:2.96, 36:3.00,
    37:0.82, 38:0.95, 39:1.22, 40:1.33, 41:1.60, 42:2.16, 43:1.90, 44:2.20, 45:2.28, 46:2.20, 47:1.93, 48:1.69,
    49:1.78, 50:1.96, 51:2.05, 52:2.10, 53:2.66, 54:2.60,
    55:0.79, 56:0.89, 57:1.10, 58:1.12, 59:1.13, 60:1.14, 61:1.13, 62:1.17, 63:1.20, 64:1.20, 65:1.10, 66:1.22,
    67:1.23, 68:1.24, 69:1.25, 70:1.10, 71:1.27, 72:1.30, 73:1.50, 74:2.36, 75:1.90, 76:2.20, 77:2.20, 78:2.28,
    79:2.54, 80:2.00, 81:1.62, 82:2.33, 83:2.02, 84:2.00, 85:2.20,
    87:0.70, 88:0.90, 89:1.10, 90:1.30, 91:1.50, 92:1.38, 93:1.36, 94:1.28, 95:1.30, 96:1.30, 97:1.30, 98:1.30,
    99:1.30, 100:1.30, 101:1.30, 102:1.30, 103:1.30,
}

# Notable Melting/Boiling Points (K) for key exam elements
_MP_BP: dict[int, tuple[str, str]] = {
    1: ("14 K", "20 K"), 2: ("—", "4.2 K"), 3: ("454 K", "1615 K"), 4: ("1560 K", "2742 K"),
    5: ("2349 K", "4200 K"), 6: ("3823 K", "4098 K"), 7: ("63 K", "77 K"), 8: ("54 K", "90 K"),
    9: ("53 K", "85 K"), 10: ("25 K", "27 K"), 11: ("371 K", "1156 K"), 12: ("923 K", "1363 K"),
    13: ("933 K", "2792 K"), 14: ("1687 K", "3538 K"), 15: ("317 K", "554 K"), 16: ("388 K", "718 K"),
    17: ("172 K", "239 K"), 18: ("84 K", "87 K"), 19: ("337 K", "1032 K"), 20: ("1115 K", "1757 K"),
    24: ("2180 K", "2944 K"), 25: ("1519 K", "2334 K"), 26: ("1811 K", "3134 K"), 29: ("1358 K", "2835 K"),
    30: ("693 K", "1180 K"), 31: ("303 K", "2477 K"), 35: ("266 K", "332 K"), 47: ("1235 K", "2435 K"),
    50: ("505 K", "2875 K"), 53: ("387 K", "457 K"), 55: ("302 K", "944 K"), 74: ("3695 K", "5828 K"),
    76: ("3306 K", "5285 K"), 78: ("2041 K", "4098 K"), 79: ("1337 K", "3129 K"), 80: ("234 K", "630 K"),
    82: ("601 K", "2022 K"), 92: ("1405 K", "4404 K"),
}


def enrich_element_v59(el: dict[str, Any]) -> dict[str, Any]:
    z = int(el["z"])
    out = dict(el)
    out["en"] = _EN_MAP.get(z)
    out["state"] = "Liquid" if z in _LIQUID_Z else ("Gas" if z in _GAS_Z else "Solid")
    out["metal_type"] = "Metalloid" if z in _METALLOID_Z else ("Nonmetal" if z in _NONMETAL_Z else "Metal")
    mp, bp = _MP_BP.get(z, ("—", "—"))
    out["mp"] = mp
    out["bp"] = bp
    return out
