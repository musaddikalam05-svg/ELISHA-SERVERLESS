# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v66.0 (2X MEGA PACK) — +16 Bonus Formulas (1,012 Total), +60 Named Reactions (165 Total),
+60 Constants & 10th Group (165 Total) & +24 Rich High-Yield NCERT+Exam Notes Chapters (1,800+ Points!)."""
from __future__ import annotations
from typing import Any


def _f(fid: str, title: str, latex: str, sec: str, exp: str, vars_t: str = "", *, key: bool = False, trap: str = "", trick: str = "") -> dict[str, Any]:
    return {"id": fid, "title": title, "latex": latex, "section": sec, "explanation": exp, "vars": vars_t, "key": key, "trap": trap, "trick": trick, "source": "NCERT"}


def _rxn(rid: str, sid: str, ch: str, name: str, latex: str, mech: str, *, reagent: str = "", cond: str = "", trap: str = "", trick: str = "", key: bool = False) -> dict[str, Any]:
    return {"id": rid, "subject_id": sid, "chapter": ch, "name": name, "latex": latex, "mechanism": mech, "reagent": reagent, "cond": cond, "trap": trap, "trick": trick, "key": key, "source": "NCERT"}


def _c(cid: str, cat: str, name: str, latex: str, copy_v: str, tip: str, *, key: bool = False) -> dict[str, Any]:
    return {"id": cid, "cat": cat, "name": name, "latex": latex, "copy": copy_v, "tip": tip, "key": key, "source": "NCERT"}


# ═══════════════════════════════════════════════════════════════════════════════
# 0. +16 BONUS HIGH-YIELD FORMULAS -> PUSHES TOTAL FORMULAS TO 1,012+!
# ═══════════════════════════════════════════════════════════════════════════════
V66_BONUS_FORMULAS: dict[str, list[dict[str, Any]]] = {
    "phy_03": [_f("f66_b_p03", "Maximum Range & Height Relation at 45°", r"R_{\max} = \frac{u^2}{g}\;(\theta=45^\circ), \qquad H_{\text{at }45^\circ} = \frac{R_{\max}}{4}", "Projectile", "At θ = 45°, Range is exactly 4× maximum height; at θ = 76° (tanθ = 4), R = H!", "", key=True)],
    "phy_05": [_f("f66_b_p05", "Power Delivered by Force & Motor Pumping Water", r"P = \vec{F}\cdot\vec{v} = Fv\cos\theta, \qquad P_{\text{pump}} = \frac{dm}{dt}\left(gh + \frac{1}{2}v^2\right)", "Power", "1 Horsepower (HP) = 746 W; 1 kWh = 3.6 × 10⁶ J!", "", key=True)],
    "phy_06": [_f("f66_b_p06", "Standard Moment of Inertia Table (Key Shapes)", r"\text{Ring: }MR^2 \mid \text{Disc/Solid Cyl: }\tfrac{1}{2}MR^2 \mid \text{Solid Sphere: }\tfrac{2}{5}MR^2 \mid \text{Hollow Sphere: }\tfrac{2}{3}MR^2 \mid \text{Rod (mid): }\tfrac{1}{12}ML^2", "Moment of Inertia", "Solid sphere has the SMALLEST k²/R² (2/5 = 0.4) → rolls fastest down every incline!", "", key=True)],
    "phy_15": [_f("f66_b_p15", "Electric Field of Uniform Solid Non-Conducting Sphere", r"E_{\text{in}} = \frac{kQr}{R^3} = \frac{\rho r}{3\varepsilon_0} \propto r, \qquad E_{\text{out}} = \frac{kQ}{r^2}", "Gauss's Law", "Inside a uniformly charged insulating sphere, E increases linearly with r (zero at center, max at surface)!", "", key=True)],
    "phy_17": [_f("f66_b_p17", "Temperature Dependence of Resistance & Resistivity", r"R_T = R_0(1 + \alpha\Delta T), \qquad \rho_T = \rho_0(1 + \alpha\Delta T)", "Resistance", "Metals: α > 0; Semiconductors (Si, Ge) & Electrolytes: α < 0; Manganin/Constantan: α ≈ 0 (standard resistors)!", "", key=True)],
    "phy_18": [_f("f66_b_p18", "Velocity Selector & Hall / Force on Current Wire", r"v = \frac{E}{B}\;(\text{Crossed }\vec{E}\perp\vec{B}), \qquad \vec{F} = I(\vec{L}_{\text{eff}}\times\vec{B})", "Magnetic Force", "For ANY closed planar current loop in a uniform magnetic field B, net magnetic force is strictly ZERO!", "", key=True)],
    "phy_23": [_f("f66_b_p23", "Mirror & Lens Magnification Quick Shortcuts", r"m_{\text{mirror}} = \frac{f}{f - u} = \frac{f - v}{f}, \qquad m_{\text{lens}} = \frac{f}{f + u} = \frac{f - v}{f}", "Optics", "Real image is always INVERTED (m < 0); Virtual image is always ERECT (m > 0)!", "", key=True)],
    "phy_27": [_f("f66_b_p27", "Binding Energy per Nucleon & Nuclear Stability", r"\text{BE}/A = \frac{[Zm_p + (A-Z)m_n - M_{\text{nuc}}]c^2}{A}", "Nucleus", "Light nuclei (A < 30) gain stability via FUSION; heavy nuclei (A > 170) via FISSION; ⁵⁶Fe sits at peak (~8.75 MeV)!", "", key=True)],
    "pc_04": [_f("f66_b_pc04", "Hess's Law & Kirchhoff's Equation", r"\Delta H_{\text{total}} = \Delta H_1 + \Delta H_2 + \dots, \qquad \frac{\Delta H_2 - \Delta H_1}{T_2 - T_1} = \Delta C_p", "Thermochemistry", "Enthalpy is a STATE function — total ΔH is completely independent of the path or number of intermediate steps!", "", key=True)],
    "pc_06": [_f("f66_b_pc06", "pH of Strong Acid/Base Mixtures", r"N_{\text{mix}} = \frac{|N_1V_1 - N_2V_2|}{V_1 + V_2} \implies \text{Excess }H^+: \text{pH} = -\log N_{\text{mix}}", "pH Mixtures", "For dibasic H₂SO₄ (0.05 M): Normality = 0.1 N ⇒ pH = 1!", "", key=True)],
    "pc_09": [_f("f66_b_pc09", "Specific Conductivity κ & Cell Constant G*", r"\kappa = \frac{1}{R}\cdot G^*, \qquad G^* = \frac{l}{A}, \qquad \Lambda_m = \frac{\kappa \times 1000}{M}", "Conductance", "Units: κ in S cm⁻¹; Λ_m in S cm² mol⁻¹; G* in cm⁻¹!", "", key=True)],
    "ic_02": [_f("f66_b_ic02", "Formal Charge & Bond Angle Ordering", r"\text{FC} = V - L - \frac{1}{2}S \qquad|\qquad \text{CH}_4(109.5^\circ) > \text{NH}_3(107^\circ) > \text{H}_2\text{O}(104.5^\circ)", "VSEPR", "Lone pair–lone pair repulsion > lp–bp > bp–bp compresses the bond angle by ~2.5° per lone pair!", "", key=True)],
    "ic_07": [_f("f66_b_ic07", "Effective Atomic Number (EAN / Sidgwick Rule)", r"\text{EAN} = Z - \text{Ox.State} + 2\times\text{CN}", "Coordination", "Metal carbonyls obey EAN = Noble gas (36, 54, 86): e.g. [Fe(CO)₅] = 26 − 0 + 10 = 36 (Kr)!", "", key=True)],
    "oc_01": [_f("f66_b_oc01", "Hybridisation & Electronegativity of Carbon", r"\%s\text{-char}: sp\;(50\%) > sp^2\;(33.3\%) > sp^3\;(25\%) \implies \text{Acidity: HC}\!\equiv\!\text{CH} > \text{H}_2\text{C}=\text{CH}_2 > \text{CH}_3\text{–CH}_3", "GOC", "Higher %s-character holds electrons closer to nucleus → shorter bond length & higher acidity!", "", key=True)],
    "bot_08": [_f("f66_b_bot08", "Calvin Cycle 3 Stages (Carboxylation–Reduction–Regeneration)", r"\text{RuBP (5C) + CO}_2 \xrightarrow{\text{RuBisCO}} 2\,\text{PGA (3C)} \xrightarrow{2\text{ ATP, }2\text{ NADPH}} \text{Triose-P} \xrightarrow{1\text{ ATP}} \text{RuBP}", "Calvin Cycle", "Per CO₂ fixed in C₃ cycle: 3 ATP + 2 NADPH; 6 turns make 1 Glucose (18 ATP + 12 NADPH)!", "", key=True)],
    "zoo_04": [_f("f66_b_zoo04", "Double Circulation Path (Pulmonary vs Systemic)", r"\text{RA} \xrightarrow{\text{Tricuspid}} \text{RV} \to \text{Lungs} \to \text{LA} \xrightarrow{\text{Bicuspid/Mitral}} \text{LV} \to \text{Aorta} \to \text{Body}", "Circulation", "Left ventricle has the THICKEST muscular wall because it pumps blood across the entire systemic circuit!", "", key=True)],
}


# ═══════════════════════════════════════════════════════════════════════════════
# 1. +60 VERIFIED NAMED REACTIONS (105 -> 165 TOTAL — 2X+ OF ORIGINAL 80!)
# ═══════════════════════════════════════════════════════════════════════════════
V66_EXTRA_REACTIONS: list[dict[str, Any]] = [
    # ── HIGH-PRIORITY ORGANIC REACTIONS (+42) ──
    _rxn("rxn66_reimer_tiemann", "organic_chem", "Alcohols, Phenols & Ethers", "Reimer–Tiemann Reaction",
         r"\text{Phenol} + \text{CHCl}_3 + \text{aq. NaOH} \xrightarrow{\text{H}^+} o\text{-Hydroxybenzaldehyde (Salicylaldehyde)}",
         "Electrophile is neutral DICHLOROCARBENE (:CCl₂)! With CCl₄ instead of CHCl₃, gives Salicylic acid!",
         reagent="CHCl₃ + aq. NaOH", cond="340 K then H⁺", key=True, trap="Electrophile is :CCl₂ (neutral, 6 e⁻), NOT CCl₃⁻!"),
    _rxn("rxn66_kolbe_schmitt", "organic_chem", "Alcohols, Phenols & Ethers", "Kolbe–Schmitt Reaction (Salicylic Acid)",
         r"\text{PhONa} + \text{CO}_2 \xrightarrow[\text{(ii) H}^+]{\text{400 K, 4–7 atm}} o\text{-Hydroxybenzoic acid (Salicylic acid)}",
         "Phenoxide ion undergoes electrophilic substitution by weak electrophile CO₂ selectively at ortho position.",
         reagent="NaOH + CO₂ then H⁺", cond="400 K, 4–7 atm", key=True),
    _rxn("rxn66_finkelstein", "organic_chem", "Haloalkanes & Haloarenes", "Finkelstein Reaction (Alkyl Iodide)",
         r"\text{R–Cl/Br} + \text{NaI} \xrightarrow{\text{Dry Acetone}} \text{R–I} + \text{NaCl/NaBr}\!\downarrow",
         "SN2 halide exchange driven forward by precipitation of NaCl/NaBr in dry acetone (Le Chatelier's principle!).",
         reagent="NaI / Dry Acetone", cond="SN2 Inversion", key=True),
    _rxn("rxn66_swarts", "organic_chem", "Haloalkanes & Haloarenes", "Swarts Reaction (Alkyl Fluoride)",
         r"\text{CH}_3\text{Br} + \text{AgF} \longrightarrow \text{CH}_3\text{F} + \text{AgBr}\!\downarrow",
         "Best method to prepare alkyl fluorides using heavy metal fluorides (AgF, Hg₂F₂, CoF₂, SbF₃).",
         reagent="AgF / Hg₂F₂ / SbF₃", cond="Heat", key=True),
    _rxn("rxn66_sandmeyer", "organic_chem", "Amines", "Sandmeyer Reaction (ArX / ArCN)",
         r"\text{ArN}_2^+\text{Cl}^- \xrightarrow{\text{Cu}_2\text{Cl}_2/\text{HCl or Cu}_2\text{Br}_2\text{ or CuCN}} \text{Ar–Cl / Ar–Br / Ar–CN} + \text{N}_2\!\uparrow",
         "Cu(I) salt replaces diazonium group with –Cl, –Br, or –CN cleanly.",
         reagent="Cu₂Cl₂ / Cu₂Br₂ / CuCN", cond="Warm", key=True),
    _rxn("rxn66_gattermann", "organic_chem", "Amines", "Gattermann Reaction (Cu Powder)",
         r"\text{ArN}_2^+\text{Cl}^- \xrightarrow{\text{Cu powder / HCl or HBr}} \text{Ar–Cl / Ar–Br} + \text{N}_2\!\uparrow",
         "Modification of Sandmeyer using Copper powder + HX instead of Cu₂X₂ (Sandmeyer usually gives better yield!).",
         reagent="Cu powder + HCl/HBr", cond="Warm"),
    _rxn("rxn66_balz_schiemann", "organic_chem", "Amines", "Balz–Schiemann Reaction (Fluorobenzene)",
         r"\text{ArN}_2^+\text{Cl}^- \xrightarrow{\text{HBF}_4} \text{ArN}_2^+\text{BF}_4^-\!\downarrow \xrightarrow{\Delta} \text{Ar–F} + \text{BF}_3 + \text{N}_2",
         "Standard laboratory method to synthesize aryl fluorides (Ph–F).",
         reagent="HBF₄ then Δ", cond="Thermal decomposition", key=True),
    _rxn("rxn66_wurtz", "organic_chem", "Hydrocarbons", "Wurtz Reaction (Symmetrical Alkanes)",
         r"2\,\text{R–X} + 2\,\text{Na} \xrightarrow{\text{Dry Ether}} \text{R–R} + 2\,\text{NaX}",
         "Best for SYMMETRICAL even-carbon alkanes; CH₄ (Methane) CANNOT be prepared by Wurtz reaction!",
         reagent="Na / Dry Ether", cond="Free radical / anionic", key=True, trap="3° alkyl halides give ALKENES (elimination), not Wurtz coupling!"),
    _rxn("rxn66_wurtz_fittig", "organic_chem", "Haloalkanes & Haloarenes", "Wurtz–Fittig & Fittig Reactions",
         r"\text{Ar–X} + \text{R–X} + 2\,\text{Na} \xrightarrow{\text{Dry Ether}} \text{Ar–R (Wurtz–Fittig)} \;\;|\;\; 2\,\text{Ar–X} \to \text{Ar–Ar (Fittig)}",
         "Couples aryl halide + alkyl halide (Toluene) or two aryl halides (Biphenyl).",
         reagent="Na / Dry Ether", cond="Coupling", key=True),
    _rxn("rxn66_stephen", "organic_chem", "Aldehydes, Ketones & Acids", "Stephen Reduction (Nitrile → Aldehyde)",
         r"\text{R–C}\!\equiv\!\text{N} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) SnCl}_2 + \text{HCl}} \text{R–CHO}",
         "Reduces nitriles via imine hydrochloride intermediate cleanly to aldehydes (ketones cannot be made!).",
         reagent="SnCl₂ + HCl then H₃O⁺", cond="Boiling", key=True),
    _rxn("rxn66_friedel_crafts", "organic_chem", "Hydrocarbons", "Friedel–Crafts Alkylation & Acylation",
         r"\text{C}_6\text{H}_6 + \text{R–Cl/RCOCl} \xrightarrow{\text{anh. AlCl}_3} \text{Ph–R (rearranges!)} \;/\; \text{Ph–COR (NO rearr.!)}",
         "Acylation avoids carbocation rearrangement AND polysubstitution (acyl group deactivates ring)!",
         reagent="anh. AlCl₃", cond="EAS", key=True),
    _rxn("rxn66_perkin", "organic_chem", "Aldehydes, Ketones & Acids", "Perkin Condensation (Cinnamic Acid)",
         r"\text{Ph–CHO} + (\text{CH}_3\text{CO})_2\text{O} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) CH}_3\text{COONa},\;\Delta} \text{Ph–CH}=\text{CH–COOH}\;\text{(Cinnamic acid)}",
         "Aromatic aldehyde + aliphatic acid anhydride + sodium salt of same acid → α,β-unsaturated aromatic acid.",
         reagent="Ac₂O + AcONa", cond="453 K", key=True),
    _rxn("rxn66_benzoin", "organic_chem", "Aldehydes, Ketones & Acids", "Benzoin Condensation",
         r"2\,\text{Ph–CHO} \xrightarrow{\text{alc. KCN / }\Delta} \text{Ph–CH(OH)–CO–Ph}\;\text{(Benzoin)}",
         "Cyanide ion acts as a specific Umpolung catalyst (reverses carbonyl polarity) on aromatic aldehydes.",
         reagent="alc. KCN / EtOH", cond="Reflux"),
    _rxn("rxn66_wittig", "organic_chem", "Aldehydes, Ketones & Acids", "Wittig Reaction (Carbonyl → Alkene)",
         r"\text{R}_2\text{C}=\text{O} + \text{Ph}_3\text{P}=\text{CHR'} \longrightarrow \text{R}_2\text{C}=\text{CHR'} + \text{Ph}_3\text{P}=\text{O}",
         "Regiospecific conversion of aldehydes/ketones into alkenes with ZERO double-bond migration!",
         reagent="Phosphorus Ylide (Ph₃P=CHR')", cond="THF / Ether", key=True),
    _rxn("rxn66_beckmann", "organic_chem", "Amines", "Beckmann Rearrangement (Oxime → Amide)",
         r"\text{R}_1\text{R}_2\text{C}=\text{N–OH} \xrightarrow{\text{H}_2\text{SO}_4\text{ / PCl}_5} \text{R}_1\text{CONHR}_2\;\text{(Anti-group migrates!)}",
         "Group strictly ANTI (trans) to the –OH group migrates to Nitrogen! Cyclohexanone oxime → Caprolactam (Nylon-6)!",
         reagent="conc. H₂SO₄ / PCl₅", cond="Anti migration", key=True),
    _rxn("rxn66_baeyer_villiger", "organic_chem", "Aldehydes, Ketones & Acids", "Baeyer–Villiger Oxidation (Ketone → Ester)",
         r"\text{R–CO–R'} \xrightarrow{\text{m-CPBA / RCO}_3\text{H}} \text{R–COO–R'}\;\text{(Migratory: H > 3° > 2° > Ph > 1° > Me)}",
         "Peroxyacid inserts oxygen next to the group with HIGHER migratory aptitude (cyclic ketones → lactones!).",
         reagent="m-CPBA / CF₃CO₃H", cond="Retention of configuration", key=True),
    _rxn("rxn66_hunsdiecker", "organic_chem", "Haloalkanes & Haloarenes", "Borodine–Hunsdiecker Reaction",
         r"\text{R–COOAg} + \text{Br}_2 \xrightarrow{\text{CCl}_4,\;\Delta} \text{R–Br (1 C less!)} + \text{CO}_2\!\uparrow + \text{AgBr}\!\downarrow",
         "Free-radical decarboxylative bromination of silver carboxylates (with I₂ gives ester — Birnbaum-Simonini!).",
         reagent="Br₂ / CCl₄", cond="Reflux (1 C step-down)", key=True),
    _rxn("rxn66_corey_house", "organic_chem", "Hydrocarbons", "Corey–House Synthesis (Unsymmetrical Alkanes)",
         r"\text{R}_2\text{CuLi (Gilman)} + \text{R'–X (1°)} \longrightarrow \text{R–R'} + \text{RCu} + \text{LiX}",
         "Best synthesis for UNSYMMETRICAL alkanes (even odd-carbon alkanes!) without Wurtz side-products!",
         reagent="R₂CuLi (Gilman Reagent)", cond="Ether, SN2", key=True),
    _rxn("rxn66_frankland", "organic_chem", "Hydrocarbons", "Frankland Reaction",
         r"2\,\text{R–X} + \text{Zn} \xrightarrow{\Delta} \text{R–R} + \text{ZnX}_2",
         "Zinc-mediated coupling of alkyl halides similar to Wurtz reaction.",
         reagent="Zn dust", cond="Heat"),
    _rxn("rxn66_ullmann", "organic_chem", "Haloalkanes & Haloarenes", "Ullmann Biaryl Synthesis",
         r"2\,\text{Ar–I} + 2\,\text{Cu} \xrightarrow{\Delta} \text{Ar–Ar (Biphenyl)} + 2\,\text{CuI}",
         "Copper-promoted coupling of aryl iodides to form symmetrical biaryls.",
         reagent="Cu powder", cond="High temp (473 K)"),
    _rxn("rxn66_dow", "organic_chem", "Alcohols, Phenols & Ethers", "Dow's Process (Chlorobenzene → Phenol)",
         r"\text{Ph–Cl} + \text{NaOH} \xrightarrow[\text{(ii) H}^+]{\text{623 K, 300 atm}} \text{Ph–OH}\;\text{(via Benzyne intermediate)}",
         "Nucleophilic aromatic substitution under harsh conditions (electron-withdrawing –NO₂ at o/p drastically eases it!).",
         reagent="aq. NaOH then H⁺", cond="623 K, 300 atm", key=True),
    _rxn("rxn66_schotten_baumann", "organic_chem", "Alcohols, Phenols & Ethers", "Schotten–Baumann Benzoylation",
         r"\text{Ph–OH / Ph–NH}_2 + \text{Ph–COCl} \xrightarrow{\text{aq. NaOH}} \text{Ph–OCOPh / Ph–NHCOPh}",
         "Benzoylation of phenols, alcohols or amines using benzoyl chloride in aqueous alkali.",
         reagent="PhCOCl + aq. NaOH", cond="Room temp"),
    _rxn("rxn66_fries", "organic_chem", "Alcohols, Phenols & Ethers", "Fries Rearrangement",
         r"\text{Ph–OCOCH}_3 \xrightarrow{\text{anh. AlCl}_3} o\text{-Hydroxyacetophenone (High T)} + p\text{-Hydroxyacetophenone (Low T)}",
         "Lewis acid rearranges phenyl esters to ortho- (thermodynamic, H-bonded at >433 K) or para-hydroxy ketones (low T).",
         reagent="anh. AlCl₃", cond="Temperature controlled"),
    _rxn("rxn66_claisen_rearr", "organic_chem", "Alcohols, Phenols & Ethers", "Claisen Rearrangement (Allyl Phenyl Ether)",
         r"\text{Ph–O–CH}_2\text{CH}=\text{CH}_2 \xrightarrow{473\text{ K}} o\text{-Allylphenol}\;\text{([3,3]-Sigmatropic shift)}",
         "Intramolecular thermal rearrangement via cyclic 6-membered transition state (if both ortho blocked → migrates to para!).",
         reagent="Heat (Δ) only", cond="473 K (Pericyclic)"),
    _rxn("rxn66_tishchenko", "organic_chem", "Aldehydes, Ketones & Acids", "Tishchenko Reaction (All Aldehydes → Ester)",
         r"2\,\text{R–CHO} \xrightarrow{\text{Al(OEt)}_3} \text{R–COO–CH}_2\text{R}\;\text{(Ester)}",
         "Works on ALL aldehydes (both WITH and WITHOUT α-H!) — modified Cannizzaro yielding esters directly!",
         reagent="Aluminium ethoxide Al(OEt)₃", cond="No α-H restriction", key=True),
    _rxn("rxn66_knoevenagel", "organic_chem", "Aldehydes, Ketones & Acids", "Knoevenagel Condensation",
         r"\text{R–CHO} + \text{CH}_2(\text{COOEt})_2 \xrightarrow{\text{Pyridine / Piperidine}} \text{R–CH}=\text{C(COOEt)}_2",
         "Condensation of aldehydes/ketones with active methylene compounds (malonic ester, cyanoacetic ester).",
         reagent="Weak base (Pyridine/Amine)", cond="Active –CH₂–"),
    _rxn("rxn66_reformatsky", "organic_chem", "Aldehydes, Ketones & Acids", "Reformatsky Reaction (β-Hydroxy Ester)",
         r"\text{R}_2\text{CO} + \text{BrCH}_2\text{COOEt} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) Zn / Ether}} \text{R}_2\text{C(OH)–CH}_2\text{COOEt}",
         "Organozinc enolate adds selectively to aldehydes/ketones WITHOUT attacking the ester group!",
         reagent="Zn + α-Bromoester", cond="Dry Ether/Benzene"),
    _rxn("rxn66_michael", "organic_chem", "Aldehydes, Ketones & Acids", "Michael 1,4-Conjugate Addition",
         r"\text{Enolate (Donor)} + \text{CH}_2=\text{CH–COR (Acceptor)} \xrightarrow{\text{EtONa}} \text{1,5-Dicarbonyl compound}",
         "Soft stabilised nucleophiles add to the β-carbon (1,4-addition) of α,β-unsaturated carbonyls.",
         reagent="Base + α,β-Unsat. Carbonyl", cond="1,4-Addition"),
    _rxn("rxn66_robinson", "organic_chem", "Aldehydes, Ketones & Acids", "Robinson Annulation",
         r"\text{Ketone} + \text{Methyl Vinyl Ketone} \xrightarrow{\text{Base},\;\Delta} \text{Fused 6-Membered Cyclohexenone}",
         "Sequential Michael 1,4-addition followed immediately by intramolecular Aldol condensation!",
         reagent="NaOH / EtONa + Δ", cond="Michael + Aldol"),
    _rxn("rxn66_mannich", "organic_chem", "Aldehydes, Ketones & Acids", "Mannich Reaction (β-Amino Carbonyl)",
         r"\text{RCOCH}_3 + \text{HCHO} + \text{R'}_2\text{NH} \xrightarrow{\text{H}^+} \text{RCOCH}_2\text{CH}_2\text{NR'}_2",
         "Three-component aminoalkylation of enolisable ketone with formaldehyde and 2° amine.",
         reagent="HCHO + R₂NH + H⁺", cond="Mannich base"),
    _rxn("rxn66_oppenauer", "organic_chem", "Alcohols, Phenols & Ethers", "Oppenauer Oxidation (2° Alcohol → Ketone)",
         r"\text{R}_2\text{CHOH} + (\text{CH}_3)_2\text{CO} \xrightarrow{\text{Al(O}^i\text{Pr)}_3} \text{R}_2\text{C}=\text{O} + (\text{CH}_3)_2\text{CHOH}",
         "Mild selective oxidation of 2° alcohols to ketones (exact reverse of MPV reduction!).",
         reagent="Al(OⁱPr)₃ + Excess Acetone", cond="Mild, C=C safe"),
    _rxn("rxn66_mpv", "organic_chem", "Aldehydes, Ketones & Acids", "Meerwein–Ponndorf–Verley (MPV) Reduction",
         r"\text{R}_2\text{C}=\text{O} + (\text{CH}_3)_2\text{CHOH} \xrightarrow{\text{Al(O}^i\text{Pr)}_3} \text{R}_2\text{CHOH} + (\text{CH}_3)_2\text{CO}\!\uparrow",
         "Selective reduction of aldehydes/ketones to alcohols leaving C=C, –NO₂, and esters completely untouched!",
         reagent="Al(OⁱPr)₃ + Isopropanol", cond="Distill off acetone"),
    _rxn("rxn66_mendius", "organic_chem", "Amines", "Mendius Reduction (Nitrile → 1° Amine)",
         r"\text{R–C}\!\equiv\!\text{N} + 4[\text{H}] \xrightarrow{\text{Na / C}_2\text{H}_5\text{OH}} \text{R–CH}_2\text{NH}_2",
         "Step-up reduction adding one CH₂–NH₂ group from alkyl cyanide (compare with Stephen → aldehyde!).",
         reagent="Na / EtOH (or LiAlH₄)", cond="1° Amine"),
    _rxn("rxn66_schmidt", "organic_chem", "Amines", "Schmidt Reaction (Acid → 1° Amine)",
         r"\text{R–COOH} + \text{HN}_3 \xrightarrow{\text{conc. H}_2\text{SO}_4} \text{R–NH}_2\;\text{(1 C less!)} + \text{CO}_2 + \text{N}_2",
         "Step-down conversion of carboxylic acid directly into 1° amine via acyl azide & isocyanate intermediate.",
         reagent="Hydrazoic acid HN₃ / H₂SO₄", cond="1 C step-down"),
    _rxn("rxn66_curtius", "organic_chem", "Amines", "Curtius Rearrangement",
         r"\text{R–CON}_3 \xrightarrow{\Delta} \text{R–N}=\text{C}=\text{O (Isocyanate)} \xrightarrow{\text{H}_2\text{O}} \text{R–NH}_2 + \text{CO}_2",
         "Thermal rearrangement of acyl azides with complete retention of stereochemistry at migrating carbon.",
         reagent="Heat then H₂O", cond="Retention of config"),
    _rxn("rxn66_schiemann_coupl", "organic_chem", "Amines", "Azo Dye Coupling Reaction (NCERT)",
         r"\text{PhN}_2^+\text{Cl}^- + \text{PhOH} \xrightarrow{\text{pH 9–10}} p\text{-Hydroxyazobenzene (Orange Dye)}",
         "Electrophilic substitution by weak electrophile PhN₂⁺: Phenol (mildly alkaline, Orange) & Aniline (mildly acidic pH 4–5, Yellow)!",
         reagent="NaOH (Phenol) / H⁺ (Aniline)", cond="0–5°C", key=True),
    _rxn("rxn66_bischler_skraup", "organic_chem", "Hydrocarbons", "Diels–Alder [4+2] Cycloaddition",
         r"\text{1,3-Butadiene (Diene)} + \text{Ethene (Dienophile)} \xrightarrow{\Delta} \text{Cyclohexene}",
         "Concerted syn-addition favoured by EDG on diene and EWG on dienophile (forms 6-membered ring in 1 step!).",
         reagent="Heat (Δ)", cond="[4+2] Pericyclic", key=True),
    _rxn("rxn66_sab_send", "organic_chem", "Hydrocarbons", "Sabatier–Senderens Hydrogenation",
         r"\text{R–CH}=\text{CH}_2 + \text{H}_2 \xrightarrow{\text{Ni / Pd / Pt, 473–573 K}} \text{R–CH}_2\text{CH}_3",
         "Catalytic syn-addition of H₂ across alkenes/alkynes (Raney Ni works at room temp!).",
         reagent="H₂ / Ni (or Pd, Pt)", cond="Syn-addition"),
    _rxn("rxn66_kolbe_elec", "organic_chem", "Hydrocarbons", "Kolbe's Electrolytic Decarboxylation",
         r"2\,\text{RCOONa} + 2\,\text{H}_2\text{O} \xrightarrow{\text{Electrolysis}} \text{R–R} + 2\,\text{CO}_2\text{ (Anode)} + \text{H}_2 + 2\,\text{NaOH (Cathode)}",
         "pH of solution INCREASES during electrolysis (NaOH forms); CH₄ CANNOT be prepared!",
         reagent="Electrolysis", cond="Free radical", key=True),
    _rxn("rxn66_arndt_eistert", "organic_chem", "Aldehydes, Ketones & Acids", "Arndt–Eistert Homologation (Step-Up Acid)",
         r"\text{R–COCl} \xrightarrow{\text{CH}_2\text{N}_2} \text{RCOCHN}_2 \xrightarrow{\text{Ag}_2\text{O / H}_2\text{O}} \text{R–CH}_2\text{COOH}\;\text{(+1 C!)}",
         "Adds exactly one –CH₂– carbon to a carboxylic acid via Wolff rearrangement of diazoketone → ketene.",
         reagent="CH₂N₂ then Ag₂O / H₂O", cond="+1 C step-up"),
    _rxn("rxn66_dakin", "organic_chem", "Alcohols, Phenols & Ethers", "Dakin Oxidation",
         r"o\text{/}p\text{-HO–C}_6\text{H}_4\text{–CHO} + \text{H}_2\text{O}_2 \xrightarrow{\text{NaOH}} \text{Catechol / Hydroquinone}",
         "Alkaline H₂O₂ oxidises ortho- or para-hydroxybenzaldehydes directly into dihydric phenols!",
         reagent="H₂O₂ + aq. NaOH", cond="Mild"),
    _rxn("rxn66_swern", "organic_chem", "Alcohols, Phenols & Ethers", "Swern Oxidation (1° Alcohol → Aldehyde)",
         r"\text{R–CH}_2\text{OH} \xrightarrow[\text{-60°C, Et}_3\text{N}]{\text{DMSO + (COCl)}_2} \text{R–CHO}",
         "Metal-free, ultra-mild oxidation stopping strictly at aldehyde with zero over-oxidation.",
         reagent="DMSO + (COCl)₂ + Et₃N", cond="−60°C"),

    # ── HIGH-PRIORITY INORGANIC & PRACTICAL REACTIONS (+18) ──
    _rxn("rxn66_baeyer", "inorganic_chem", "d-Block & Metallurgy", "Baeyer's Process (Red Bauxite Leaching)",
         r"\text{Al}_2\text{O}_3 + 2\,\text{NaOH} + 3\,\text{H}_2\text{O} \to 2\,\text{Na}[\text{Al(OH)}_4] \xrightarrow{\text{CO}_2} \text{Al}_2\text{O}_3\cdot x\text{H}_2\text{O}\!\downarrow",
         "Removes Fe₂O₃ & TiO₂ impurities from bauxite by selectively dissolving amphoteric Al₂O₃ in hot conc. NaOH!",
         reagent="conc. NaOH then CO₂", cond="473–523 K", key=True),
    _rxn("rxn66_macarthur", "inorganic_chem", "d-Block & Metallurgy", "MacArthur–Forrest Cyanide Process (Ag & Au)",
         r"4\,\text{Au} + 8\,\text{CN}^- + 2\,\text{H}_2\text{O} + \text{O}_2 \to 4[\text{Au(CN)}_2]^- + 4\,\text{OH}^- \xrightarrow{\text{Zn}} \text{Au}\!\downarrow",
         "Hydrometallurgical leaching of native Gold/Silver with NaCN + air, followed by displacement with Zinc dust!",
         reagent="dil. NaCN + O₂, then Zn", cond="Hydrometallurgy", key=True),
    _rxn("rxn66_thermite", "inorganic_chem", "d-Block & Metallurgy", "Goldschmidt Aluminothermic (Thermite) Process",
         r"\text{Fe}_2\text{O}_3 + 2\,\text{Al} \xrightarrow{\Delta} 2\,\text{Fe (molten)} + \text{Al}_2\text{O}_3 \quad (\text{Highly Exothermic!})",
         "Used to weld broken railway tracks and extract Cr & Mn from Cr₂O₃ / Mn₃O₄!",
         reagent="Al powder + Mg ribbon igniter", cond="Thermite", key=True),
    _rxn("rxn66_bessemer", "inorganic_chem", "d-Block & Metallurgy", "Copper Auto-Reduction (Blister Copper)",
         r"2\,\text{Cu}_2\text{O} + \text{Cu}_2\text{S} \xrightarrow{\Delta} 6\,\text{Cu (Blister)} + \text{SO}_2\!\uparrow",
         "Escaping SO₂ bubbles give solidified copper its characteristic blistered appearance (~98% pure)!",
         reagent="Self-reduction in Bessemer converter", cond="No external reductant", key=True),
    _rxn("rxn66_parkes", "inorganic_chem", "d-Block & Metallurgy", "Cupellation & Pattinson/Parkes Process (Ag)",
         r"\text{Argentiferous Lead (Pb+Ag)} \xrightarrow{\text{Molten Zn / Air blast}} \text{Pure Silver (Ag)}",
         "Cupellation oxidises Pb impurity to volatile PbO leaving noble Silver behind.",
         reagent="Air blast in bone-ash cupel", cond="Refining"),
    _rxn("rxn66_castner", "inorganic_chem", "s-Block Elements", "Castner–Kellner Cell (NaOH Manufacture)",
         r"2\,\text{NaCl} + 2\,\text{H}_2\text{O} \xrightarrow[\text{Hg cathode}]{\text{Electrolysis}} 2\,\text{NaOH} + \text{H}_2 + \text{Cl}_2",
         "Brine electrolysis using Mercury cathode (forms Na-amalgam) and Carbon anode (evolves Cl₂)!",
         reagent="Brine + Hg cathode", cond="Industrial NaOH", key=True),
    _rxn("rxn66_downs", "inorganic_chem", "s-Block Elements", "Down's Process (Sodium Metal)",
         r"2\,\text{NaCl (molten)} \xrightarrow[\text{CaCl}_2\text{ lowers MP to 850 K}]{\text{Electrolysis}} 2\,\text{Na (Cathode)} + \text{Cl}_2\text{ (Anode)}",
         "CaCl₂ + KF lowers melting point of NaCl from 1081 K down to ~850 K!",
         reagent="Molten NaCl + CaCl₂", cond="850 K"),
    _rxn("rxn66_holmes", "inorganic_chem", "p-Block (Group 15)", "Holme's Signal (PH₃ Spontaneous Combustion)",
         r"\text{Ca}_3\text{P}_2 + 6\,\text{H}_2\text{O} \to 2\,\text{PH}_3\!\uparrow\text{ (+ P}_2\text{H}_4\text{ ignites!)} \;\;|\;\; \text{CaC}_2 + 2\,\text{H}_2\text{O} \to \text{C}_2\text{H}_2",
         "Traces of P₂H₄ ignite PH₃ spontaneously on sea surface, burning acetylene to guide ships!",
         reagent="Ca₃P₂ + CaC₂ + Seawater", cond="Marine signal", key=True),
    _rxn("rxn66_birkeland", "inorganic_chem", "p-Block (Group 15)", "Preparation of Pure N₂ (Azide Thermal Decomposition)",
         r"\text{Ba(N}_3)_2 \xrightarrow{\Delta} \text{Ba} + 3\,\text{N}_2\!\uparrow\;\text{(Ultra-pure N}_2\text{!)}",
         "Heating Sodium or Barium azide produces VERY PURE nitrogen gas (NCERT exact line!).",
         reagent="Ba(N₃)₂ / NaN₃", cond="Thermal decomposition", key=True),
    _rxn("rxn66_dichromate_prep", "inorganic_chem", "d-Block & Metallurgy", "K₂Cr₂O₇ Preparation from Chromite Ore",
         r"4\,\text{FeCr}_2\text{O}_4 + 8\,\text{Na}_2\text{CO}_3 + 7\,\text{O}_2 \to 8\,\text{Na}_2\text{CrO}_4\text{ (Yellow)} \xrightarrow{\text{H}^+,\;\text{KCl}} \text{K}_2\text{Cr}_2\text{O}_7\text{ (Orange)}",
         "K₂Cr₂O₇ is less soluble than Na₂Cr₂O₇, so adding KCl precipitates orange K₂Cr₂O₇ crystals!",
         reagent="Na₂CO₃ + O₂ → H₂SO₄ → KCl", cond="3-step NCERT prep", key=True),
    _rxn("rxn66_kmno4_prep", "inorganic_chem", "d-Block & Metallurgy", "KMnO₄ Preparation from Pyrolusite (MnO₂)",
         r"2\,\text{MnO}_2 + 4\,\text{KOH} + \text{O}_2 \to 2\,\text{K}_2\text{MnO}_4\text{ (Dark Green)} \xrightarrow{\text{Electrolysis / H}^+} \text{KMnO}_4\text{ (Purple)}",
         "Green Manganate (MnO₄²⁻, paramagnetic, 1 unpaired e⁻) disproportionates in neutral/acidic solution to Purple Permanganate (MnO₄⁻, diamagnetic) + MnO₂!",
         reagent="KOH + O₂/KNO₃ then Electrolysis", cond="2-step NCERT prep", key=True),
    _rxn("rxn66_cl2_naoh", "inorganic_chem", "p-Block (Group 17)", "Cl₂ With Cold Dilute vs Hot Conc. NaOH (NCERT)",
         r"\text{Cold dil: } \text{Cl}_2 + 2\text{NaOH} \to \text{NaCl} + \text{NaOCl} \;\;|\;\; \text{Hot conc: } 3\text{Cl}_2 + 6\text{NaOH} \to 5\text{NaCl} + \text{NaClO}_3",
         "Classic disproportionation trap: Cold gives Hypochlorite (+1); Hot gives Chlorate (+5)!",
         reagent="Cold dil. vs Hot conc. NaOH", cond="Disproportionation", key=True),
    _rxn("rxn66_nh3_cl2", "inorganic_chem", "p-Block (Group 17)", "NH₃ + Cl₂ (Excess NH₃ vs Excess Cl₂)",
         r"\text{Excess NH}_3: 8\text{NH}_3 + 3\text{Cl}_2 \to 6\text{NH}_4\text{Cl} + \text{N}_2 \;\;|\;\; \text{Excess Cl}_2: \text{NH}_3 + 3\text{Cl}_2 \to \text{NCl}_3\text{ (Explosive!)} + 3\text{HCl}",
         "Super-high-yield NCERT p-block contrast!",
         reagent="NH₃ + Cl₂", cond="Stoichiometry-dependent", key=True),
    _rxn("rxn66_cu_hno3", "inorganic_chem", "p-Block (Group 15)", "Cu & Zn With Dilute vs Conc. HNO₃ (NCERT)",
         r"\text{Cu + dil. HNO}_3 \to \text{NO} \mid \text{Cu + conc. HNO}_3 \to \text{NO}_2 \mid \text{Zn + dil. HNO}_3 \to \text{N}_2\text{O ★}",
         "Zn with dil. HNO₃ gives LAUGHING GAS (N₂O), whereas Cu with dil. HNO₃ gives NO! Both give brown NO₂ with conc. HNO₃!",
         reagent="dil. vs conc. HNO₃", cond="NCERT favourite", key=True),
    _rxn("rxn66_nessler", "inorganic_chem", "Salt Analysis", "Nessler's Reagent Test (NH₄⁺ Ion)",
         r"2\,\text{K}_2[\text{HgI}_4] + \text{NH}_3 + 3\,\text{KOH} \to \text{H}_2\text{N–Hg–O–Hg–I}\!\downarrow\;\text{(Iodide of Millon's base — Brown ppt)}",
         "Alkaline K₂[HgI₄] is the ultra-sensitive confirmatory test for Ammonia / Ammonium ion (Zero group)!",
         reagent="K₂[HgI₄] + KOH", cond="Reddish-brown ppt", key=True),
    _rxn("rxn66_prussian", "inorganic_chem", "Salt Analysis", "Prussian Blue vs Turnbull's Blue (Fe³⁺ / Fe²⁺)",
         r"4\,\text{Fe}^{3+} + 3[\text{Fe(CN)}_6]^{4-} \to \text{Fe}_4[\text{Fe(CN)}_6]_3\;\text{(Prussian Blue)}",
         "Fe³⁺ + KSCN gives BLOOD-RED [Fe(SCN)(H₂O)₅]²⁺ complex!",
         reagent="K₄[Fe(CN)₆] or KSCN", cond="Fe³⁺ confirmation"),
    _rxn("rxn66_borax_bead", "inorganic_chem", "The p-Block Elements", "Borax Bead Heating Reaction",
         r"\text{Na}_2\text{B}_4\text{O}_7\cdot 10\text{H}_2\text{O} \xrightarrow{\Delta} \text{Na}_2\text{B}_4\text{O}_7 \xrightarrow{\Delta} 2\,\text{NaBO}_2 + \text{B}_2\text{O}_3\;\text{(Glassy Bead)}",
         "CoO + B₂O₃ → Co(BO₂)₂ (Deep BLUE bead); Cu²⁺ → Blue-green; Cr³⁺ → Green; Mn²⁺ → Violet!",
         reagent="Borax + Pt loop flame", cond="Transition metal test"),
    _rxn("rxn66_xe_hydrolysis", "inorganic_chem", "The p-Block Elements", "XeF₂, XeF₄ & XeF₆ Hydrolysis (NCERT)",
         r"6\text{XeF}_4 + 12\text{H}_2\text{O} \to 4\text{Xe} + 2\text{XeO}_3 + 24\text{HF} + 3\text{O}_2 \;\;|\;\; \text{XeF}_6 + 3\text{H}_2\text{O} \to \text{XeO}_3 + 6\text{HF}",
         "Partial hydrolysis of XeF₆ gives XeOF₄ (Sq. Pyramidal) and XeO₂F₂ (See-saw); XeF₆ hydrolysis is NON-redox!",
         reagent="H₂O", cond="Complete vs Partial", key=True),
]


# ═══════════════════════════════════════════════════════════════════════════════
# 2. +60 VERIFIED CONSTANTS & NEW 10TH GROUP "Chemistry & Lab Values" (105 -> 165!)
# ═══════════════════════════════════════════════════════════════════════════════
V66_EXTRA_CONSTANTS: list[dict[str, Any]] = [
    # ── NEW 10TH GROUP: Chemistry & Lab Values (+20) ──
    _c("c66_kw", "Chemistry & Lab Values", "Ionic Product of Water (Kw at 25°C)", r"K_w = [H^+][OH^-] = 1.0 \times 10^{-14}\;\text{mol}^2\text{L}^{-2} \quad (pK_w = 14)", "1e-14", "Increases with temperature (endothermic!) → at 90°C neutral water has pH ≈ 6.1, still neutral!", key=True),
    _c("c66_kb_kf_h2o", "Chemistry & Lab Values", "Water Ebullioscopic Kb & Cryoscopic Kf", r"K_b(\text{H}_2\text{O}) = 0.52\,\text{K kg mol}^{-1}, \qquad K_f(\text{H}_2\text{O}) = 1.86\,\text{K kg mol}^{-1}", "0.52 / 1.86", "Most frequently used colligative constants in NEET Solutions numericals!", key=True),
    _c("c66_nernst_const", "Chemistry & Lab Values", "Nernst Factor at 298 K (2.303 RT / F)", r"\frac{2.303\,RT}{F} = 0.0591\,\text{V}\;\;(\approx 0.059\,\text{V})", "0.0591", "Use 0.06 V for quick MCQ mental estimation!", key=True),
    _c("c66_stp_vol", "Chemistry & Lab Values", "Molar Gas Volume at STP (1 atm vs 1 bar)", r"V_m(273.15\text{ K}, 1\text{ atm}) = 22.414\,\text{L}, \qquad V_m(273.15\text{ K}, 1\text{ bar}) = 22.71\,\text{L}", "22.4", "At 298 K & 1 atm (RTP): V_m ≈ 24.46 L/mol!", key=True),
    _c("c66_neut_dh", "Chemistry & Lab Values", "Enthalpy of Neutralisation (Strong Acid + Base)", r"\Delta H_{\text{neut}}^\circ = -57.1\,\text{kJ mol}^{-1} = -13.7\,\text{kcal mol}^{-1}", "-57.1", "Lower magnitude for weak acids/bases (part of heat used for ionisation); HIGHER for HF (−68.6 kJ/mol)!", key=True),
    _c("c66_rt_298", "Chemistry & Lab Values", "RT & 2.303 RT Values at 298 K", r"RT = 2.478\,\text{kJ mol}^{-1}, \qquad 2.303\,RT = 5.706\,\text{kJ mol}^{-1}", "5.706", "Speeds up ΔG° = −2.303 RT log K calculations dramatically!", key=True),
    _c("c66_r_units", "Chemistry & Lab Values", "Universal Gas Constant R in All 4 Units", r"R = 8.314\,\text{J} = 0.0821\,\text{L atm} = 0.0831\,\text{L bar} = 1.987 \approx 2\,\text{cal K}^{-1}\text{mol}^{-1}", "8.314", "Use 0.0821 ≈ 1/12 L·atm for ultra-fast PV = nRT approximations!", key=True),
    _c("c66_c_c_len", "Chemistry & Lab Values", "Carbon–Carbon Bond Lengths (pm)", r"\text{C–C}: 154\,\text{pm} \mid \text{Benzene}: 139\,\text{pm} \mid \text{C}=\text{C}: 134\,\text{pm} \mid \text{C}\!\equiv\!\text{C}: 120\,\text{pm}", "154/134/120", "Higher bond order ⇒ shorter & stronger bond!", key=True),
    _c("c66_h2o_molar", "Chemistry & Lab Values", "Molarity of Pure Liquid Water", r"M(\text{Pure H}_2\text{O}) = \frac{1000\,\text{g/L}}{18\,\text{g/mol}} = 55.55\,\text{mol L}^{-1}", "55.55", "Direct 1-mark NEET question — density 1 g/mL ÷ 18 g/mol!", key=True),
    _c("c66_f2_e0", "Chemistry & Lab Values", "Extreme Standard Reduction Potentials (Li vs F₂)", r"E^\circ(\text{Li}^+/\text{Li}) = -3.05\,\text{V}, \qquad E^\circ(\text{F}_2/\text{F}^-) = +2.87\,\text{V}", "-3.05 / +2.87", "Li = strongest aqueous reducing agent; F₂ = strongest oxidising agent!", key=True),
    _c("c66_cu_zn_e0", "Chemistry & Lab Values", "Daniell Cell Standard EMF (Zn–Cu)", r"E^\circ(\text{Zn}^{2+}/\text{Zn}) = -0.76\,\text{V}, \quad E^\circ(\text{Cu}^{2+}/\text{Cu}) = +0.34\,\text{V} \implies E^\circ_{\text{cell}} = 1.10\,\text{V}", "1.10", "Applying external voltage > 1.1 V reverses Daniell cell into an electrolytic cell!"),
    _c("c66_pka_acetic", "Chemistry & Lab Values", "pKa of Acetic Acid & pKb of Ammonia", r"pK_a(\text{CH}_3\text{COOH}) = 4.76, \qquad pK_b(\text{NH}_4\text{OH}) = 4.75", "4.76", "That is why aqueous CH₃COONH₄ has pH ≈ 7.00 (neutral)!"),
    _c("c66_benz_res", "Chemistry & Lab Values", "Resonance Stabilisation Energy of Benzene", r"\Delta H_{\text{res}}(\text{C}_6\text{H}_6) = 150\,\text{kJ mol}^{-1} \approx 36\,\text{kcal mol}^{-1}", "150", "Difference between theoretical cyclohexatriene (−360) and actual benzene hydrogenation (−208 kJ/mol)!"),
    _c("c66_sucrose_rot", "Chemistry & Lab Values", "Specific Optical Rotations (Sucrose, Glucose, Fructose)", r"\text{Sucrose: }+66.5^\circ \mid \text{Glucose: }+52.5^\circ \mid \text{Fructose: }-92.4^\circ", "+66.5", "Hydrolysis turns dextrorotatory sucrose into laevorotatory Invert Sugar!"),
    _c("c66_ind_ph", "Chemistry & Lab Values", "Acid–Base Indicator Transition pH Ranges", r"\text{Methyl Orange: }3.1\text{–}4.4 \mid \text{Methyl Red: }4.2\text{–}6.3 \mid \text{Phenolphthalein: }8.3\text{–}10.0", "8.3-10.0", "Use Phenolphthalein for WA+SB; Methyl Orange for SA+WB; Either for SA+SB; None for WA+WB!"),
    _c("c66_packing", "Chemistry & Lab Values", "Crystal Lattice Packing Efficiencies", r"\text{Simple Cubic: }52.4\% \mid \text{BCC: }68\% \mid \text{FCC / CCP / HCP: }74\%", "74%", "FCC/CCP has Z = 4, CN = 12, 4 octahedral & 8 tetrahedral voids!"),
    _c("c66_dipole_unit", "Chemistry & Lab Values", "1 Debye Unit in SI (Coulomb-metre)", r"1\,\text{D} = 3.33564 \times 10^{-30}\,\text{C m} = 10^{-18}\,\text{esu cm}", "3.336e-30", "Dipole moment of H₂O = 1.85 D; NH₃ = 1.47 D; NF₃ = 0.23 D; CO₂/CCl₄/BF₃ = 0 D!"),
    _c("c66_hbond_en", "Chemistry & Lab Values", "Hydrogen Bond vs Covalent Bond Energy", r"\text{H-bond: }10\text{–}40\,\text{kJ mol}^{-1} \qquad|\qquad \text{Covalent: }200\text{–}500\,\text{kJ mol}^{-1}", "10-40", "Strongest H-bond occurs in [F–H···F]⁻ (KHF₂)!"),
    _c("c66_ka_h2o", "Chemistry & Lab Values", "Acid Dissociation Constant Ka of Pure Water", r"K_a(\text{H}_2\text{O}) = \frac{10^{-14}}{55.55} = 1.8 \times 10^{-16} \quad (pK_a = 15.74)", "1.8e-16", "Proves Ethanol (pKa ≈ 16) is slightly WEAKER acid than Water (pKa = 15.7), while Methanol (15.5) is slightly stronger!"),
    _c("c66_e_cell_she", "Chemistry & Lab Values", "Standard Hydrogen Electrode (SHE) Potential", r"E^\circ(\text{H}^+ / \text{H}_2) = 0.00\,\text{V}\;\text{at ALL temperatures (by convention)}", "0.00", "Measured at 1 bar H₂ gas & 1 M H⁺ solution over platinised Pt electrode!"),

    # ── EXPANSION ACROSS ALL EXISTING 9 GROUPS (+40) ──
    _c("c66_hc_ev", "Fundamental constants", "Planck–Light Product (hc in eV·Å & eV·nm)", r"hc = 12400\,\text{eV}\cdot\text{\AA} = 1240\,\text{eV}\cdot\text{nm} = 1.986\times 10^{-25}\,\text{J m}", "12400", "Fastest shortcut in Photoelectric & Bohr Atom questions!", key=True),
    _c("c66_k_coulomb", "Electromagnetism & optics", "Coulomb's Constant k = 1/(4πε₀)", r"k = \frac{1}{4\pi\varepsilon_0} = 8.988 \approx 9 \times 10^9\,\text{N m}^2\text{C}^{-2}", "9e9", "Always check dielectric medium: divide k by K (ε_r)!", key=True),
    _c("c66_mu0_4pi", "Electromagnetism & optics", "Magnetic Constant μ₀ / 4π & Speed c Link", r"\frac{\mu_0}{4\pi} = 10^{-7}\,\text{T m A}^{-1}, \qquad \frac{1}{\sqrt{\mu_0\varepsilon_0}} = c = 3\times 10^8\,\text{m/s}", "1e-7", "Dimensional favourite: [1 / √(μ₀ε₀)] = [LT⁻¹] = Velocity!", key=True),
    _c("c66_z0_vac", "Electromagnetism & optics", "Impedance of Free Space Z₀ = √(μ₀/ε₀)", r"Z_0 = \sqrt{\frac{\mu_0}{\varepsilon_0}} \approx 377\,\Omega", "377", "Exact dimensions of Electrical Resistance [ML²T⁻³A⁻²]!"),
    _c("c66_r_bohr", "Atomic and nuclear", "First Bohr Radius a₀ (Hydrogen)", r"a_0 = \frac{\varepsilon_0 h^2}{\pi m_e e^2} = 0.529\,\text{\AA} = 52.9\,\text{pm}", "0.529", "Scale to any orbit via r_n = 0.529 × n² / Z Å!", key=True),
    _c("c66_v_bohr", "Atomic and nuclear", "Electron Speed in First Bohr Orbit (v₁)", r"v_1 = \frac{c}{137} = 2.188 \times 10^6\,\text{m s}^{-1}", "2.188e6", "Fine structure constant α = 1/137 is dimensionless!"),
    _c("c66_r0_nuc", "Atomic and nuclear", "Nuclear Radius Constant R₀ & 1 Fermi", r"R_0 \approx 1.2\times 10^{-15}\,\text{m} = 1.2\,\text{fm}, \qquad 1\,\text{fm} = 10^{-15}\,\text{m}", "1.2e-15", "Nuclear volume ∝ A ⇒ nuclear density is constant for all nuclei!"),
    _c("c66_e_m_ratio", "Atomic and nuclear", "Specific Charge of Electron (e / m_e)", r"\frac{e}{m_e} = 1.7588 \times 10^{11}\,\text{C kg}^{-1}", "1.76e11", "Measured by J.J. Thomson; ~1836× larger than proton's e/m!"),
    _c("c66_alpha_q", "Atomic and nuclear", "Alpha Particle Mass & Charge", r"q_\alpha = +2e, \qquad m_\alpha \approx 4 m_p \approx 6.64\times 10^{-27}\,\text{kg}", "6.64e-27", "Deuteron (²H⁺): q = +e, m = 2 m_p!"),
    _c("c66_compton", "Atomic and nuclear", "Compton Wavelength of Electron", r"\lambda_C = \frac{h}{m_e c} = 0.02426\,\text{\AA} = 2.426\,\text{pm}", "0.02426", "Max shift at θ = 180° is 2 λ_C = 0.0485 Å."),
    _c("c66_cal_j", "Conversions", "Calorie, Electron-Volt, Erg & kWh to Joules", r"1\text{ cal} = 4.186\text{ J}, \quad 1\text{ eV} = 1.6\times 10^{-19}\text{ J}, \quad 1\text{ J} = 10^7\text{ erg}, \quad 1\text{ kWh} = 3.6\times 10^6\text{ J}", "4.186", "Core energy conversions tested across Physics & Chemistry!", key=True),
    _c("c66_kmh_ms", "Conversions", "Speed, Angle & Pressure Fast Conversions", r"1\,\text{m/s} = \frac{18}{5}\,\text{km/h} = 3.6\,\text{km/h}, \qquad 1\,\text{rad} = 57.3^\circ, \qquad 1\,\text{bar} = 10^5\,\text{Pa}", "3.6", "Multiply km/h by 5/18 to get m/s (e.g. 72 km/h = 20 m/s)!", key=True),
    _c("c66_ang_nm", "Conversions", "Angstrom, Micron, Fermi & Barn", r"1\,\text{\AA} = 10^{-10}\text{ m}, \quad 1\,\mu\text{m} = 10^{-6}\text{ m}, \quad 1\,\text{nm} = 10^{-9}\text{ m}, \quad 1\,\text{barn} = 10^{-28}\text{ m}^2", "1e-10", "1 nm = 10 Å; Barn measures nuclear cross-section area!"),
    _c("c66_gauss_t", "Conversions", "Tesla–Gauss & Weber–Maxwell", r"1\,\text{T} = 10^4\,\text{Gauss}, \qquad 1\,\text{Wb} = 10^8\,\text{Maxwell}", "1e4", "1 Oersted = 1000 / (4π) A/m."),
    _c("c66_hp_w", "Conversions", "Horsepower, Poise & Dyne", r"1\,\text{HP} = 746\,\text{W}, \qquad 1\,\text{Pa s} = 10\,\text{Poise}, \qquad 1\,\text{N} = 10^5\,\text{dyne}", "746", "CGS unit of viscosity is Poise; SI unit is Pa·s (decapoise)!"),
    _c("c66_d_G", "Derived units and dimensions", "Dimensions of G, η (Viscosity) & k (Thermal Cond.)", r"[G] = [\text{M}^{-1}\text{L}^3\text{T}^{-2}], \quad [\eta] = [\text{ML}^{-1}\text{T}^{-1}], \quad [K_{\text{th}}] = [\text{MLT}^{-3}\text{K}^{-1}]", "M-1L3T-2", "Three of the most frequently repeated NEET dimension questions!", key=True),
    _c("c66_d_rc_lr", "Derived units and dimensions", "Time-Dimension Circuit Triplet (RC, L/R, √LC)", r"[RC] = \left[\frac{L}{R}\right] = \left[\sqrt{LC}\right] = [\text{T}]", "T", "Guaranteed NEET/JEE dimension identity — ALL THREE equal pure Time [T]!", key=True),
    _c("c66_d_b_phi", "Derived units and dimensions", "Dimensions of Magnetic Field B & Flux Φ", r"[B] = [\text{MT}^{-2}\text{A}^{-1}], \qquad [\Phi_B] = [\text{ML}^2\text{T}^{-2}\text{A}^{-1}]", "MT-2A-1", "Derive instantly from F = I L B ⇒ [B] = [MLT⁻²] / ([A][L])!"),
    _c("c66_d_r_c_l", "Derived units and dimensions", "Dimensions of Resistance R, Capacitance C & Inductance L", r"[R] = [\text{ML}^2\text{T}^{-3}\text{A}^{-2}], \quad [C] = [\text{M}^{-1}\text{L}^{-2}\text{T}^4\text{A}^2], \quad [L] = [\text{ML}^2\text{T}^{-2}\text{A}^{-2}]", "ML2T-3A-2", "Notice [L] = [R]·[T] and [C] = [T]/[R]!"),
    _c("c66_d_surf_en", "Derived units and dimensions", "Dimensions of Surface Tension & Spring Constant", r"[T_{\text{surf}}] = [k_{\text{spring}}] = [\text{MT}^{-2}]", "MT-2", "Surface tension = Force/Length = Energy/Area!"),
    _c("c66_d_eps_mu", "Derived units and dimensions", "Dimensions of Permittivity ε₀ & Permeability μ₀", r"[\varepsilon_0] = [\text{M}^{-1}\text{L}^{-3}\text{T}^4\text{A}^2], \qquad [\mu_0] = [\text{MLT}^{-2}\text{A}^{-2}]", "M-1L-3T4A2", "Check: [μ₀ ε₀] = [L⁻² T²] = [1/c²]!"),
    _c("c66_re_me", "Earth and Solar system", "Earth Mass, Radius & Mean Density", r"M_E = 5.97\times 10^{24}\,\text{kg}, \quad R_E = 6.37\times 10^6\,\text{m}\;(6400\text{ km}), \quad \rho_E \approx 5515\,\text{kg m}^{-3}", "6.37e6", "Mean density of Earth is ~5.5× water!"),
    _c("c66_moon", "Earth and Solar system", "Moon Gravity, Radius & Escape Speed", r"g_{\text{moon}} \approx \frac{g_E}{6} = 1.62\,\text{m/s}^2, \qquad v_{e,\text{moon}} = 2.38\,\text{km/s}", "2.38", "Moon has NO atmosphere because gas v_rms > v_e(Moon)!"),
    _c("c66_sun_const", "Earth and Solar system", "Solar Constant & Sun Surface Temperature", r"S_{\text{solar}} \approx 1361\,\text{W m}^{-2}\;(\approx 1.4\,\text{kW m}^{-2}), \qquad T_{\text{Sun}} \approx 5800\,\text{K}", "1361", "Earth receives energy at ~1.4 kW/m² outside atmosphere!"),
    _c("c66_geo_orb", "Earth and Solar system", "Geostationary Orbit Radius & Speed", r"r_{\text{geo}} \approx 42,200\,\text{km}\;(h \approx 35,800\,\text{km}), \qquad v_{\text{geo}} \approx 3.07\,\text{km/s}", "35800", "Must orbit in EQUATORIAL plane moving West → East with T = 24 hours!"),
    _c("c66_v_sound", "Thermodynamics & chem", "Speed of Sound in Air, Water & Steel", r"v_{\text{air}}(0^\circ\text{C}) = 331\,\text{m/s}\;(20^\circ\text{C}: 343), \quad v_{\text{water}} \approx 1480, \quad v_{\text{steel}} \approx 5100\,\text{m/s}", "343", "Speed in air rises by ~0.61 m/s per +1°C rise in temperature!"),
    _c("c66_lat_h2o", "Thermodynamics & chem", "Latent Heat of Ice Fusion & Water Vaporisation", r"L_f(\text{ice}) = 80\,\text{cal/g} = 334\,\text{kJ/kg}, \qquad L_v(\text{steam}) = 540\,\text{cal/g} = 2260\,\text{kJ/kg}", "80 / 540", "Steam at 100°C burns far worse than boiling water at 100°C due to extra 540 cal/g latent heat!", key=True),
    _c("c66_c_ice_h2o", "Thermodynamics & chem", "Specific Heats of Water, Ice & Steam", r"c_{\text{water}} = 1.0\,\text{cal/g}^\circ\text{C}\;(4186\,\text{J/kg K}), \qquad c_{\text{ice}} = c_{\text{steam}} \approx 0.5\,\text{cal/g}^\circ\text{C}", "4186", "Water has one of the highest specific heats → moderates coastal climates!"),
    _c("c66_triple_h2o", "Thermodynamics & chem", "Triple Point of Water (Exact)", r"T_{\text{tp}} = 273.16\,\text{K}\;(0.01^\circ\text{C}), \qquad P_{\text{tp}} = 611.657\,\text{Pa}\;(4.58\,\text{mmHg})", "273.16", "Unique temperature & pressure where solid, liquid and vapour coexist in equilibrium!"),
    _c("c66_n_glass", "Electromagnetism & optics", "Refractive Indices (Air, Water, Crown Glass, Diamond)", r"n_{\text{water}} = 1.33\;(\tfrac{4}{3}) \mid n_{\text{glass}} = 1.5\;(\tfrac{3}{2}) \mid n_{\text{diamond}} = 2.42\;(i_c \approx 24.4^\circ)", "1.33/1.5/2.42", "Diamond sparkles due to very small critical angle (24.4°) causing repeated TIR!"),
    _c("c66_vis_spec", "Electromagnetism & optics", "Visible Light Wavelength Range (Violet → Red)", r"\lambda_{\text{Violet}} \approx 400\,\text{nm}\;(4000\,\text{\AA}) \longrightarrow \lambda_{\text{Red}} \approx 700\,\text{nm}\;(7000\,\text{\AA})", "400-700 nm", "Red bends LEAST in prism (smallest μ); Violet bends MOST (largest μ)!"),
    _c("c66_bio_lung", "Biology & NEET Benchmarks", "Human Lung Volumes Exact NCERT Table (mL)", r"\text{TV}: 500 \mid \text{IRV}: 2500\text{–}3000 \mid \text{ERV}: 1000\text{–}1100 \mid \text{RV}: 1100\text{–}1200\,\text{mL}", "500/3000/1100", "Healthy adult breathes 12–16 times/minute (Minute volume ≈ 6000–8000 mL/min)!", key=True),
    _c("c66_bio_bones", "Biology & NEET Benchmarks", "Human Skeleton Bones & Muscle Counts", r"\text{Bones} = 206\;(80\text{ Axial} + 126\text{ App.}), \quad \text{Ribs} = 12\text{ pairs}, \quad \text{Muscles} \approx 40\text{–}50\%\text{ body wt}", "206", "Cranium = 8, Face = 14, Ear ossicles = 6 (Malleus, Incus, Stapes), Hyoid = 1!", key=True),
    _c("c66_bio_dental", "Biology & NEET Benchmarks", "Human Adult & Child Dental Formulas", r"\text{Adult (32): } \frac{2123}{2123} \times 2, \qquad \text{Milk Teeth (20): } \frac{2102}{2102} \times 2", "2123/2123", "Premolars and last molars (wisdom teeth) are ABSENT in milk teeth!"),
    _c("c66_bio_nerves", "Biology & NEET Benchmarks", "Human Cranial & Spinal Nerves Count", r"\text{Cranial Nerves} = 12\text{ pairs (Frog: 10 pairs)}, \qquad \text{Spinal Nerves} = 31\text{ pairs}", "12 / 31", "Longest cranial nerve = Vagus (X); largest = Trigeminal (V)!"),
    _c("c66_bio_hgp", "Biology & NEET Benchmarks", "Human Genome & Chromosomes Exact Numbers", r"2n = 46\;(44 + XX/XY), \quad \text{Genes} \approx 30,000, \quad \text{Coding DNA} < 2\%, \quad \text{SNPs} \approx 1.4\times 10^6", "46 / 30000", "Chromosome 1 has max genes (2968); Y chromosome has fewest (231)!"),
    _c("c66_bio_ecol", "Biology & NEET Benchmarks", "Global Biodiversity & NPP Landmarks (NCERT)", r"\text{Global NPP} = 170\,\text{B tons (Oceans: 55)}, \quad \text{Hotspots} = 34\;(3\text{ India}), \quad \text{May est.} = 7\,\text{M species}", "170B / 34", "India = 2.4% land area, 8.1% global biodiversity (~45,000 plants, ~90,000 animals)!"),
    _c("c66_bio_temp", "Biology & NEET Benchmarks", "Human Body Temp & Cryopreservation", r"T_{\text{body}} = 37^\circ\text{C} = 98.6^\circ\text{F} = 310\,\text{K}, \qquad \text{Liquid N}_2\text{ Cryo} = -196^\circ\text{C}", "37 C / -196 C", "Scrotal testis temperature stays 2–2.5°C lower (~34.5°C) for spermatogenesis!"),
    _c("c66_si_mole", "SI base units", "2019 SI Exact Defining Constants (c, h, e, kB, NA)", r"c = 299792458, \quad h = 6.62607015\times 10^{-34}, \quad N_A = 6.02214076\times 10^{23}", "6.022e23", "All 7 SI base units are now defined via exact fundamental constants!"),
    _c("c66_si_supp", "SI base units", "SI Supplementary Units (Plane & Solid Angle)", r"\text{Plane angle: Radian (rad) } = \frac{s}{r}, \qquad \text{Solid angle: Steradian (sr) } = \frac{dA}{r^2}", "rad / sr", "Both have SI units yet are completely DIMENSIONLESS [M⁰L⁰T⁰]!"),
]


# ═══════════════════════════════════════════════════════════════════════════════
# 3. +24 DEEP HIGH-YIELD NCERT + EXAM MASTERY NOTES CHAPTERS (+790+ POINTS -> 1,800+ TOTAL!)
# ═══════════════════════════════════════════════════════════════════════════════
V66_EXTRA_NOTES: list[dict[str, Any]] = [
    # ── PHYSICS (+6 DEEP CHAPTERS) ──
    {
        "id": "note66_phy_units_err", "subject_id": "physics", "num": 1, "name": "Units, Errors, Vernier Callipers & Screw Gauge Mastery", "high_yield": True, "source": "NCERT",
        "summary": "Zero error sign rules, Dimensional Analysis limits, Significant figures & NEET error propagation traps.",
        "sections": [
            {
                "title": "Vernier Callipers vs Screw Gauge Complete Rules", "high_yield": True,
                "table": {
                    "headers": ["Parameter", "Vernier Callipers", "Screw Gauge (Micrometer)"],
                    "rows": [
                        ["Least Count (LC)", "1 MSD − 1 VSD = 1 MSD / N (usually 0.01 cm)", "Pitch / Total CSD (usually 0.01 mm = 0.001 cm)"],
                        ["Measured Reading", "MSR + (VSR × LC)", "PSR + (CSR × LC)"],
                        ["Positive Zero Error", "Vernier 0 is RIGHT of Main 0 → SUBTRACT", "Circular 0 is BELOW reference line → SUBTRACT"],
                        ["Negative Zero Error", "Vernier 0 is LEFT of Main 0 → ADD", "Circular 0 is ABOVE reference line → ADD"],
                        ["True Reading", "Observed − (± Zero Error)", "Observed − (± Zero Error)"],
                    ],
                },
                "bullets": [
                    "Dimensional homogeneity: only quantities with IDENTICAL dimensions can be added, subtracted or equated.",
                    "Dimensions CANNOT find dimensionless constants (like 2π, ½), trigonometric/log/exponential functions, or formulas with >3 variables.",
                    "Percentage error in Z = AᵃBᵇ/Cᶜ: ALWAYS add a(%A) + b(%B) + c(%C) — NEVER subtract denominator errors!",
                    "For small errors (<5%): Δ(xⁿ)/xⁿ = n (Δx/x); for large errors (>10%): use exact [(x₂ⁿ − x₁ⁿ)/x₁ⁿ] × 100%!",
                    "More significant figures ⇒ HIGHER precision; closer to true value ⇒ HIGHER accuracy.",
                ],
                "trap": "In Negative Zero Error of Vernier, error = −(N − coinciding VSD) × LC, NOT −(coinciding VSD) × LC!",
                "trick": "Sign rule mnemonic: ALWAYS do 'Observed − Error (with sign)'!",
            },
        ],
        "qa": [
            {"id": "qa66_ue1", "q": "If radius of a sphere has 2% error, what is the maximum % error in its volume and surface area?", "a": "Volume (∝ r³) = 3 × 2% = 6%; Surface Area (∝ r²) = 2 × 2% = 4%!"},
            {"id": "qa66_ue2", "q": "Name 3 physical quantities that have units but NO dimensions.", "a": "Plane angle (radian), Solid angle (steradian), and Angular displacement!"},
            {"id": "qa66_ue3", "q": "Why can't dimensional analysis derive s = ut + ½at²?", "a": "Because it has a sum of two terms and a dimensionless constant ½."},
            {"id": "qa66_ue4", "q": "What are the dimensions of a and b in van der Waals equation (P + a/V²)(V − b) = RT?", "a": "[a] = [PV²] = [ML⁵T⁻²]; [b] = [V] = [L³]!"},
        ],
    },
    {
        "id": "note66_phy_wep_coll", "subject_id": "physics", "num": 5, "name": "Work, Energy, Power, Vertical Circle & Collisions Mastery", "high_yield": True, "source": "NCERT",
        "summary": "Work-Energy theorem, spring potential, conservative forces, oblique elastic collisions & restitution.",
        "sections": [
            {
                "title": "Collision Types Comparison Table (NCERT + Exam)", "high_yield": True,
                "table": {
                    "headers": ["Type", "Restitution (e)", "Momentum", "Kinetic Energy", "Key Example"],
                    "rows": [
                        ["Perfectly Elastic", "e = 1", "Conserved", "Conserved", "Gas molecules, atomic collisions"],
                        ["Inelastic", "0 < e < 1", "Conserved", "Partially lost as heat/sound", "Real bouncing balls"],
                        ["Perfectly Inelastic", "e = 0", "Conserved", "MAX KE loss (stick together!)", "Bullet embedded in wooden block"],
                    ],
                },
                "bullets": [
                    "Work–Energy Theorem (W_all forces = ΔK) applies to ALL forces — conservative, non-conservative, friction, AND pseudo forces!",
                    "Kinetic Energy & Momentum: K = p² / 2m. If p increases by 100% (doubles), K becomes 4× (+300% increase)!",
                    "If two bodies have equal momentum p, the LIGHTER body has MORE kinetic energy (K ∝ 1/m)!",
                    "If two bodies have equal KE, the HEAVIER body has MORE momentum (p ∝ √m)!",
                    "Head-on elastic collision of equal masses at rest: incident stops dead, target moves with incident's full speed; in 2D oblique elastic collision of equal masses (one at rest), they fly off at EXACTLY 90°!",
                    "Vertical circle: string slacks between mid and top if √(2gR) < u < √(5gR); rod needs only u = √(4gR) to loop!",
                ],
                "trap": "Work done by STATIC friction can be positive, negative, or zero! Work done by KINETIC friction can also be positive in a moving frame!",
                "trick": "Vertical circle tension difference T_bottom − T_top = 6mg ALWAYS!",
            },
        ],
        "qa": [
            {"id": "qa66_wc1", "q": "A light and a heavy body have equal kinetic energy. Which has greater momentum?", "a": "The HEAVIER body (p = √(2mK) ∝ √m)!"},
            {"id": "qa66_wc2", "q": "In a perfectly elastic 1D collision of a very light ball hitting a massive stationary wall at speed u, what is the ball's rebound speed?", "a": "Same speed u in the opposite direction (Δp = 2mu)!"},
            {"id": "qa66_wc3", "q": "What is the minimum speed at the bottom for a bead on a rigid massless rod to complete a vertical circle?", "a": "√(4gR) = 2√(gR) (since a rigid rod cannot go slack, v_top can be 0, unlike a string which needs √(5gR))!"},
        ],
    },
    {
        "id": "note66_phy_emi_ac", "subject_id": "physics", "num": 20, "name": "EMI, Eddy Currents, Transformers & AC Power Traps", "high_yield": True, "source": "NCERT",
        "summary": "Lenz's law, motional EMF, self/mutual inductance, LCR resonance, Q-factor & transformer losses.",
        "sections": [
            {
                "title": "AC Pure Elements Phase & Reactance Master Table", "high_yield": True,
                "table": {
                    "headers": ["Element", "Reactance / Z", "Phase (V vs I)", "Power Factor (cosφ)", "Avg Power"],
                    "rows": [
                        ["Pure Resistor (R)", "R (indep. of f)", "In phase (0°)", "1", "V_rms · I_rms"],
                        ["Pure Inductor (L)", "X_L = ωL = 2πfL", "V LEADS I by 90°", "0", "0 (Wattless ★)"],
                        ["Pure Capacitor (C)", "X_C = 1/(ωC)", "I LEADS V by 90°", "0", "0 (Wattless ★)"],
                        ["Series LCR (Resonance)", "Z_min = R", "In phase (0°)", "1 (Max power!)", "V²_rms / R"],
                    ],
                },
                "bullets": [
                    "DC (f = 0): Ideal inductor acts as SHORT CIRCUIT (X_L = 0); Ideal capacitor acts as OPEN CIRCUIT (X_C = ∞)!",
                    "Transformer 4 energy losses: Flux leakage (close winding), Copper/Joule loss (thick Cu wire), Eddy currents (laminated soft iron core), Hysteresis loss (low-hysteresis soft iron core).",
                    "Induced EMF ε = −dΦ/dt depends on rate of flux change, whereas Induced Charge q = ΔΦ/R depends ONLY on total flux change (independent of time!).",
                    "Eddy current applications: Magnetic braking in trains, Induction furnace, Electromagnetic damping in galvanometers, Electric power meters.",
                    "A choke coil controls AC current with almost ZERO power dissipation (uses high L, tiny R so cosφ ≈ 0).",
                ],
                "trap": "In a step-up transformer, Voltage increases so Current DECREASES (V_s I_s = V_p I_p) — power is NEVER amplified!",
                "trick": "CIVIL mnemonic: In C, I leads V; in L, V leads I!",
            },
        ],
        "qa": [
            {"id": "qa66_ea1", "q": "Why is a transformer core laminated with soft iron sheets?", "a": "Lamination cuts down Eddy current losses, and soft iron minimises Hysteresis losses!"},
            {"id": "qa66_ea2", "q": "In series LCR circuit at resonance, if V_R = 100 V, V_L = 200 V, V_C = 200 V, what is the source voltage?", "a": "100 V! Because V_L and V_C are 180° out of phase and cancel completely (V = √[V_R² + (V_L − V_C)²])!"},
            {"id": "qa66_ea3", "q": "What happens to a bulb in series with an inductor when a soft iron rod is inserted into the coil?", "a": "Inductance L increases ⇒ X_L increases ⇒ impedance Z rises ⇒ current drops ⇒ bulb becomes DIMMER!"},
        ],
    },
    {
        "id": "note66_phy_mag_curr", "subject_id": "physics", "num": 18, "name": "Moving Charges, Magnetism & Galvanometer Conversions", "high_yield": True, "source": "NCERT",
        "summary": "Biot-Savart, Ampere's law, Cyclotron/Lorentz force, Parallel wires & Ammeter/Voltmeter shortcuts.",
        "sections": [
            {
                "title": "Ammeter vs Voltmeter Conversion Master Table", "high_yield": True,
                "table": {
                    "headers": ["Feature", "Ammeter", "Voltmeter"],
                    "rows": [
                        ["Connection to Galvanometer", "Small Shunt S in PARALLEL", "High Resistance R in SERIES"],
                        ["Formula", "S = I_g G / (I − I_g)", "R = (V / I_g) − G"],
                        ["Circuit Connection", "Always in SERIES", "Always in PARALLEL"],
                        ["Effective Resistance", "Very LOW (Ideal = 0)", "Very HIGH (Ideal = ∞)"],
                    ],
                },
                "bullets": [
                    "Magnetic Lorentz force F = q(v × B) is ALWAYS perpendicular to velocity v → speed & kinetic energy NEVER change (Work = 0)!",
                    "Path of charged particle in uniform B: θ = 0°/180° → Straight line; θ = 90° → Circle (r = mv/qB); other θ → Helix!",
                    "Ampere's Circuital Law inside a thick solid current-carrying wire: B_in ∝ r (zero at center, max at surface); B_out ∝ 1/r!",
                    "For a hollow cylindrical pipe carrying current along its wall: B_inside = ZERO everywhere!",
                    "Increasing current sensitivity (N↑) does NOT automatically increase voltage sensitivity because resistance R also rises proportionally with turns N!",
                ],
                "trap": "Two parallel beams of PROTONS moving in the same direction REPEL (electrostatic repulsion dominates magnetic attraction at v << c)!",
            },
        ],
        "qa": [
            {"id": "qa66_mc1", "q": "A proton, deuteron & α-particle accelerated through the SAME potential V enter a perpendicular B-field. What is the ratio of their circular radii?", "a": "r ∝ √(m/q) ⇒ r_p : r_d : r_α = 1 : √2 : √2 (deuteron and alpha have the EXACT SAME radius!)"},
            {"id": "qa66_mc2", "q": "Why is a radial magnetic field used in a moving coil galvanometer?", "a": "So that the plane of the coil always remains parallel to B (sin 90° = 1), making deflection θ strictly linear with current I!"},
        ],
    },
    {
        "id": "note66_phy_ktg_thermo", "subject_id": "physics", "num": 12, "name": "Kinetic Theory of Gases, Degrees of Freedom & Heat Transfer", "high_yield": True, "source": "NCERT",
        "summary": "Gas laws, Equipartition, Speed ratios, Radiation laws & Blackbody spectrum curves.",
        "sections": [
            {
                "title": "Degrees of Freedom f, Cv, Cp & γ Quick Table", "high_yield": True,
                "table": {
                    "headers": ["Gas Type", "Examples", "f (No vib)", "Cv", "Cp", "γ = Cp/Cv"],
                    "rows": [
                        ["Monoatomic", "He, Ne, Ar", "3", "3R/2", "5R/2", "5/3 = 1.67"],
                        ["Diatomic / Linear", "H₂, N₂, O₂, CO₂", "5", "5R/2", "7R/2", "7/5 = 1.40"],
                        ["Non-linear Poly", "H₂O, NH₃, CH₄", "6", "3R", "4R", "4/3 = 1.33"],
                    ],
                },
                "bullets": [
                    "Internal energy U of an ideal gas depends ONLY on temperature (and moles n, f) — zero intermolecular PE!",
                    "Good absorbers are ALWAYS good emitters at the same wavelength & temperature (Kirchhoff's Law: e_λ / a_λ = E_λ)!",
                    "Stefan's law: if absolute temperature T of a blackbody doubles (2T), radiated power becomes 16× (2⁴)!",
                    "Wien's law: peak wavelength λ_m shifts to SHORTER wavelengths (higher frequency) as temperature increases.",
                    "Rate of cooling dT/dt ∝ A / (m·c) ∝ 1 / r (for solid spheres of same material) → SMALLER sphere cools faster!",
                ],
                "trap": "Always convert °C to KELVIN before applying Stefan's Law (T⁴), Wien's Law (λ_m T), Carnot Efficiency, or v_rms ∝ √T!",
            },
        ],
        "qa": [
            {"id": "qa66_kt1", "q": "A solid and a hollow copper sphere of the SAME outer radius are heated to the same temperature. Which cools faster?", "a": "The HOLLOW sphere cools faster! Both radiate at the same rate (same area A), but the hollow sphere has much smaller mass m (dT/dt ∝ 1/m)!"},
            {"id": "qa66_kt2", "q": "What is the value of γ for an equimolar mixture of He (monoatomic) and O₂ (diatomic)?", "a": "Cv_mix = (3R/2 + 5R/2)/2 = 2R ⇒ Cp_mix = 3R ⇒ γ_mix = 3/2 = 1.50!"},
        ],
    },
    {
        "id": "note66_phy_em_dual", "subject_id": "physics", "num": 25, "name": "EM Waves, Dual Nature, Photoelectric Graphs & X-Rays", "high_yield": True, "source": "NCERT",
        "summary": "All 5 NCERT Photoelectric graphs, Wave-Particle duality, Davisson-Germer & EM Spectrum.",
        "sections": [
            {
                "title": "All 4 Must-Know Photoelectric Graphs (NCERT)", "high_yield": True,
                "bullets": [
                    "1. Photocurrent vs Intensity (at fixed ν > ν₀): Straight line passing through ORIGIN (I ∝ Intensity)!",
                    "2. Photocurrent vs Collector Potential (different Intensities, same ν): Same stopping potential −V₀, higher saturation current for higher intensity!",
                    "3. Photocurrent vs Collector Potential (different Frequencies, same Intensity): SAME saturation current, MORE negative stopping potential for higher frequency!",
                    "4. Stopping Potential V₀ vs Frequency ν: Straight line with universal slope h/e (same for ALL metals!), x-intercept = ν₀, y-intercept = −φ₀/e!",
                    "Davisson–Germer experiment (54 V electrons on Nickel crystal at θ = 50°): confirmed wave nature of electrons (λ ≈ 1.67 Å)!",
                    "Alkali metals (Cs, K, Na) have the lowest work function φ₀ → emit electrons even with visible light (Cs is best for photocells!).",
                ],
                "ncert": "Wave theory of light FAILED to explain: (1) instantaneous emission, (2) existence of threshold frequency ν₀, and (3) K_max independence of intensity!",
            },
        ],
        "qa": [
            {"id": "qa66_ed1", "q": "If the distance of a point light source from a photocell is halved, how do saturation current and stopping potential change?", "a": "Intensity becomes 4× (I ∝ 1/d²), so saturation current becomes 4× while stopping potential V₀ stays COMPLETELY UNCHANGED!"},
            {"id": "qa66_ed2", "q": "Which EM wave has the highest penetrating power and shortest wavelength?", "a": "Gamma (γ) rays (produced by radioactive nuclear transitions)!"},
        ],
    },

    # ── PHYSICAL CHEMISTRY (+4 DEEP CHAPTERS) ──
    {
        "id": "note66_pc_chem_eq", "subject_id": "physical_chem", "num": 5, "name": "Chemical Equilibrium, Le Chatelier & van't Hoff Master", "high_yield": True, "source": "NCERT",
        "summary": "Kp/Kc tricks, Inert gas effects, Temperature shifts & Industrial Haber/Contact optimisation.",
        "sections": [
            {
                "title": "Le Chatelier Shift Matrix (Zero-Mistake Table)", "high_yield": True,
                "table": {
                    "headers": ["Disturbance", "Equilibrium Shift Direction", "Effect on Value of K"],
                    "rows": [
                        ["Pressure ↑ (Volume ↓)", "Toward FEWER gas moles", "NO change"],
                        ["Inert gas at Const. V", "NO shift ★", "NO change"],
                        ["Inert gas at Const. P", "Toward MORE gas moles (V expands!)", "NO change"],
                        ["Temperature ↑ (Exothermic)", "BACKWARD (reactants)", "K DECREASES ★"],
                        ["Temperature ↑ (Endothermic)", "FORWARD (products)", "K INCREASES ★"],
                        ["Catalyst added", "NO shift (reaches faster)", "NO change"],
                    ],
                },
                "bullets": [
                    "ONLY Temperature can change the numerical value of equilibrium constant K!",
                    "K > 10³: reaction proceeds nearly to completion; K < 10⁻³: reaction barely proceeds; 10⁻³ ≤ K ≤ 10³: appreciable amounts of both.",
                    "Haber process (N₂ + 3H₂ ⇌ 2NH₃, ΔH < 0, Δn_g = −2): favoured by HIGH pressure & LOW temperature (practical ~700 K with Fe catalyst for speed).",
                    "Melting of Ice (H₂O(s) ⇌ H₂O(l), V_ice > V_water): increasing pressure LOWERS melting point of ice (skating works!).",
                ],
                "trap": "Adding a pure solid reactant/product NEVER shifts equilibrium (active mass = 1)!",
            },
        ],
        "qa": [
            {"id": "qa66_eq1", "q": "For N₂O₄(g) ⇌ 2NO₂(g), what happens if Argon gas is pumped in at constant pressure?", "a": "Total volume expands (partial pressures drop), so equilibrium shifts FORWARD (toward more gas moles: 1 → 2)!"},
            {"id": "qa66_eq2", "q": "If K_c = 4 for A ⇌ B, what is K_c for 2B ⇌ 2A?", "a": "(1/4)² = 1/16!"},
        ],
    },
    {
        "id": "note66_pc_redox", "subject_id": "physical_chem", "num": 7, "name": "Redox Reactions, n-Factor & Titration Mastery", "high_yield": True, "source": "NCERT",
        "summary": "Paradoxical oxidation states, KMnO₄/K₂Cr₂O₇ titrations, Iodometry vs Iodimetry & Balancing.",
        "sections": [
            {
                "title": "Must-Know Redox n-Factors (Direct NEET Shortcuts)", "high_yield": True,
                "table": {
                    "headers": ["Reagent", "Medium / Product", "n-Factor", "Key Note"],
                    "rows": [
                        ["KMnO₄", "Acidic → Mn²⁺ (Colourless)", "5 ★", "Self-indicator (pale pink endpoint!)"],
                        ["KMnO₄", "Neutral / Faintly Basic → MnO₂", "3", "Oxidises I⁻ → IO₃⁻ ★"],
                        ["KMnO₄", "Strongly Basic → MnO₄²⁻ (Green)", "1", "Manganate ion"],
                        ["K₂Cr₂O₇", "Acidic → 2 Cr³⁺ (Green)", "6 ★", "Not a self-indicator (uses Diphenylamine)"],
                        ["H₂C₂O₄ / C₂O₄²⁻", "→ 2 CO₂", "2", "Titrated warm (~60°C) with KMnO₄"],
                        ["Na₂S₂O₃ (Hypo)", "With I₂ → S₄O₆²⁻", "1", "Iodometric titration (Starch indicator)"],
                        ["FeSO₄ / Mohr's Salt", "→ Fe³⁺", "1", "Primary standard in redox titration"],
                    ],
                },
                "bullets": [
                    "HCl is NOT used to acidify KMnO₄ titrations because KMnO₄ oxidises Cl⁻ into Cl₂ gas (always use dil. H₂SO₄!).",
                    "In alkaline medium, KMnO₄ oxidises I⁻ to Iodate (IO₃⁻), whereas in acidic medium it oxidises I⁻ to I₂!",
                    "Iodimetry uses standard I₂ directly; Iodometry liberates I₂ first (e.g. Cu²⁺ + KI → I₂) and then titrates liberated I₂ with Na₂S₂O₃!",
                    "Bleaching powder Ca(OCl)Cl has two Cl atoms with +1 and −1 oxidation states (average 0).",
                ],
                "trap": "In CrO₅, oxidation state of Cr is +6 (two peroxo –O–O– bonds + one =O), NEVER +10!",
            },
        ],
        "qa": [
            {"id": "qa66_rx1", "q": "How many moles of KMnO₄ are needed to completely oxidise 1 mole of Ferrous Oxalate (FeC₂O₄) in acidic medium?", "a": "3/5 = 0.6 mol! Because Fe²⁺→Fe³⁺ (1 e⁻) + C₂O₄²⁻→2CO₂ (2 e⁻) = total n-factor 3 for FeC₂O₄; 3/5 = 0.6!"},
            {"id": "qa66_rx2", "q": "Which halogen CANNOT undergo disproportionation in alkaline solution?", "a": "Fluorine (F₂) — it only shows 0 and −1 oxidation states!"},
        ],
    },
    {
        "id": "note66_pc_states", "subject_id": "physical_chem", "num": 3, "name": "States of Matter: Real Gases, Z-Curves & Liquefaction", "high_yield": True, "source": "NCERT",
        "summary": "van der Waals corrections, Z vs P graphs, Critical constants & Liquid viscosity/surface tension.",
        "sections": [
            {
                "title": "Compressibility Factor Z Behaviour at Different Pressures", "high_yield": True,
                "bullets": [
                    "At LOW pressure (V large, b negligible): Z = 1 − a / (RTV) < 1 (Negative deviation, attractive forces dominate, gas is MORE compressible!).",
                    "At HIGH pressure (P large, a/V² negligible): Z = 1 + Pb / RT > 1 (Positive deviation, excluded volume b dominates, gas is LESS compressible!).",
                    "H₂ and He have tiny 'a' so at room temp Z > 1 at ALL pressures (they dip below 1 only at very low temperatures!).",
                    "Higher critical temperature T_c ⇒ stronger intermolecular forces ⇒ EASIER to liquefy (NH₃ > CO₂ > CH₄ > O₂ > N₂ > H₂ > He)!",
                    "Above T_c, a gas CANNOT be liquefied no matter how much pressure is applied!",
                    "Boyle Temperature T_B = a / Rb: temperature at which a real gas obeys ideal gas law over an appreciable pressure range.",
                ],
                "ncert": "Excluded volume b = 4 × actual volume of 1 mole of gas molecules!",
            },
        ],
        "qa": [
            {"id": "qa66_sm1", "q": "Arrange NH₃, CO₂, O₂, H₂ in decreasing order of van der Waals constant 'a' (ease of liquefaction).", "a": "NH₃ (H-bonding) > CO₂ > O₂ > H₂!"},
            {"id": "qa66_sm2", "q": "What is the unit of van der Waals constant 'a' and 'b'?", "a": "a: atm L² mol⁻² (or Pa m⁶ mol⁻²); b: L mol⁻¹ (or m³ mol⁻¹)!"},
        ],
    },
    {
        "id": "note66_pc_solutions_collig", "subject_id": "physical_chem", "num": 8, "name": "Solutions Master: Henry's Law, Osmosis & van't Hoff Traps", "high_yield": True, "source": "NCERT",
        "summary": "Bends/Anoxia, Reverse osmosis, Isotonic/Hypertonic blood cells & Abnormal molar mass shortcuts.",
        "sections": [
            {
                "title": "Real-Life NCERT Applications of Solutions", "high_yield": True,
                "bullets": [
                    "Scuba Divers ('Bends'): High underwater pressure dissolves N₂ in blood; rapid ascent releases N₂ bubbles blocking capillaries → tanks diluted with Helium (11.7% He, 56.2% N₂, 32.1% O₂)!",
                    "High Altitude ('Anoxia'): Low O₂ partial pressure causes low blood O₂ → weakness and inability to think clearly.",
                    "0.9% (w/v) NaCl (Normal Saline) is ISOTONIC with human RBC fluid: >0.9% (Hypertonic) causes RBCs to SHRINK (plasmolysis); <0.9% (Hypotonic) causes RBCs to SWELL & BURST!",
                    "Reverse Osmosis (Desalination of seawater): Applying pressure P > π on solution side forces pure water out through Cellulose Acetate membrane!",
                    "Comparing boiling point / freezing point of equimolar solutions: ALWAYS multiply concentration by van't Hoff factor i (e.g. 0.1 M Al₂(SO₄)₃ has i = 5 → highest BP & lowest FP)!",
                ],
                "trap": "Equimolar Urea (i=1) < NaCl (i=2) < BaCl₂ (i=3) < K₄[Fe(CN)₆] (i=5) in ΔT_b, ΔT_f & π — BUT FREEZING POINT order is REVERSED (Urea has HIGHEST FP, K₄[Fe(CN)₆] has LOWEST FP)!",
            },
        ],
        "qa": [
            {"id": "qa66_sc1", "q": "Which 0.1 M aqueous solution has the HIGHEST freezing point: Glucose, NaCl, CaCl₂, or AlCl₃?", "a": "Glucose! Lowest i (1) means smallest depression ΔT_f → HIGHEST actual freezing point!"},
            {"id": "qa66_sc2", "q": "What is the van't Hoff factor i for ethanoic acid undergoing 80% dimerisation in benzene?", "a": "i = 1 − (1 − 1/2)(0.8) = 1 − 0.4 = 0.6!"},
        ],
    },

    # ── INORGANIC CHEMISTRY (+4 DEEP CHAPTERS) ──
    {
        "id": "note66_ic_sblock_h", "subject_id": "inorganic_chem", "num": 4, "name": "Hydrogen & s-Block Elements: Complete NCERT Exceptions", "high_yield": True, "source": "NCERT",
        "summary": "Anomalous Li & Be, Liquid NH₃ blue solutions, Solvay, Cement, POP & Biological Na/K/Mg/Ca.",
        "sections": [
            {
                "title": "s-Block Trend Exceptions (Direct NEET Questions)", "high_yield": True,
                "table": {
                    "headers": ["Property", "Expected Trend", "Actual NCERT Exception"],
                    "rows": [
                        ["Density (Group 1)", "Li < Na < K < Rb < Cs", "K < Na ★ (Empty 3d orbital increases K volume!)"],
                        ["Hydrated Ionic Radius", "Li⁺ smallest", "Li⁺(aq) is LARGEST → LOWEST ionic mobility!"],
                        ["Reducing Power (aq)", "Cs strongest", "Li is STRONGEST (E° = −3.05 V due to hydration!)"],
                        ["Group 2 Density", "Increases down", "Ca < Mg < Be < Sr < Ba (Lowest at Ca!)"],
                        ["BeO & Be(OH)₂", "Basic like Group 2", "AMPHOTERIC ★ (Diagonal relation with Al!)"],
                    ],
                },
                "bullets": [
                    "Lithium is the ONLY alkali metal that reacts directly with N₂ to form nitride (Li₃N)!",
                    "Beryllium does NOT react with water even at red-hot temperature and forms covalent halides (BeCl₂).",
                    "Portland Cement composition: CaO (50–60%), SiO₂ (20–25%), Al₂O₃ (5–10%); Gypsum (2–3%) is added to SLOW DOWN setting time!",
                    "Quick lime = CaO; Slaked lime = Ca(OH)₂; Soda lime = NaOH + CaO; Bleaching powder = Ca(OCl)₂·CaCl₂·Ca(OH)₂·2H₂O.",
                    "H₂O₂ bleaches by OXIDATION (permanent), whereas SO₂ bleaches by REDUCTION (temporary)!",
                ],
                "ncert": "Baking soda (NaHCO₃) is a mild antiseptic and fire extinguisher; Washing soda = Na₂CO₃·10H₂O!",
            },
        ],
        "qa": [
            {"id": "qa66_sh1", "q": "Why does Potassium (K) have lower density than Sodium (Na)?", "a": "Unusual jump in atomic volume of K due to vacant 3d orbitals outweighs the increase in atomic mass!"},
            {"id": "qa66_sh2", "q": "Why is Gypsum added during Portland cement manufacture?", "a": "To slow down the setting process of cement so it gets sufficiently hardened!"},
        ],
    },
    {
        "id": "note66_ic_salt", "subject_id": "inorganic_chem", "num": 8, "name": "Qualitative Salt Analysis (Practical Chemistry NCERT Master)", "high_yield": True, "source": "NCERT",
        "summary": "All 6 Cation Groups, Anion tests, Flame colours, Precipitate colours & Common Ion Effect.",
        "sections": [
            {
                "title": "Complete Cation Analysis Groups (0 to VI)", "high_yield": True,
                "table": {
                    "headers": ["Group", "Group Reagent", "Cations Precipitated", "Precipitate Form"],
                    "rows": [
                        ["Zero", "NaOH (Δ) / Nessler's", "NH₄⁺", "NH₃ gas / Brown ppt"],
                        ["Group I", "dil. HCl", "Pb²⁺ (Ag⁺, Hg₂²⁺)", "White Chlorides (PbCl₂ sol. in hot water!)"],
                        ["Group II", "H₂S in dil. HCl (Low S²⁻!)", "Cu²⁺, Pb²⁺, Bi³⁺, Cd²⁺, As³⁺", "Sulphides (CuS Black, CdS Yellow, As₂S₃ Yellow)"],
                        ["Group III", "NH₄OH + NH₄Cl (Suppress OH⁻!)", "Fe³⁺, Al³⁺, Cr³⁺", "Hydroxides (Fe(OH)₃ Brown, Al(OH)₃ White gel)"],
                        ["Group IV", "H₂S in NH₄OH (High S²⁻!)", "Zn²⁺, Mn²⁺, Co²⁺, Ni²⁺", "Sulphides (ZnS White, MnS Buff/Pink, CoS/NiS Black)"],
                        ["Group V", "(NH₄)₂CO₃ + NH₄Cl + NH₄OH", "Ba²⁺, Sr²⁺, Ca²⁺", "White Carbonates (Tested strictly in order Ba → Sr → Ca!)"],
                        ["Group VI", "Na₂HPO₄ + NH₄OH", "Mg²⁺", "White Mg(NH₄)PO₄"],
                    ],
                },
                "bullets": [
                    "Why NH₄Cl is added BEFORE NH₄OH in Group III: Common ion effect (NH₄⁺) suppresses [OH⁻] so Group IV/Mg(OH)₂ do NOT precipitate prematurely!",
                    "Why dil. HCl is added BEFORE H₂S in Group II: Common ion (H⁺) suppresses [S²⁻] so ONLY low-K_sp Group II sulphides precipitate!",
                    "In Group V, Ba²⁺ is tested FIRST with K₂CrO₄ (Yellow BaCrO₄ ppt), Sr²⁺ with (NH₄)₂SO₄ (White SrSO₄), Ca²⁺ with (NH₄)₂C₂O₄ (White CaC₂O₄)!",
                    "Phosphates give bright CANARY YELLOW precipitate with Ammonium Molybdate + conc. HNO₃!",
                ],
                "trap": "PbCl₂ is soluble in HOT water, so Pb²⁺ appears in BOTH Group I and Group II!",
            },
        ],
        "qa": [
            {"id": "qa66_sa1", "q": "Why must Ba²⁺ be tested and removed before Sr²⁺ and Ca²⁺ in Group V?", "a": "Because Ba²⁺ also responds to sulphate and oxalate reagents used for Sr²⁺ and Ca²⁺!"},
            {"id": "qa66_sa2", "q": "What is the colour of Ni²⁺ + Dimethylglyoxime (DMG) complex in ammoniacal medium?", "a": "Bright ROSY-RED (square planar chelate complex [Ni(DMG)₂])!"},
        ],
    },
    {
        "id": "note66_ic_metallurgy", "subject_id": "inorganic_chem", "num": 6, "name": "Metallurgy: Ellingham Diagrams, Ores & Refining Methods", "high_yield": True, "source": "NCERT",
        "summary": "Concentration, Calcination vs Roasting, Blast Furnace zones & Zone/Vapour Refining.",
        "sections": [
            {
                "title": "Refining Methods Exact Metal Match (NCERT)", "high_yield": True,
                "table": {
                    "headers": ["Refining Method", "Principle", "Exact Metals (NCERT)"],
                    "rows": [
                        ["Distillation", "Low boiling point metals", "Zn, Hg (Cd)"],
                        ["Liquation", "Low melting point flows down slope", "Sn (Tin), Pb, Bi"],
                        ["Zone Refining", "Impurities more soluble in MELT than solid ★", "Ultra-pure Ge, Si, B, Ga, In (Semiconductors!)"],
                        ["Mond's Process", "Volatile carbonyl [Ni(CO)₄]", "Nickel (Ni)"],
                        ["van Arkel Method", "Volatile tetraiodide (ZrI₄ / TiI₄)", "Zirconium (Zr), Titanium (Ti)"],
                        ["Electrolytic Refining", "Impure Anode, Pure thin Cathode", "Cu, Zn, Ag, Au (Anode mud = Au, Ag, Pt, Se, Te!)"],
                    ],
                },
                "bullets": [
                    "Froth Floatation (Sulphide ores): Collectors (Pine oil / Xanthates) enhance non-wettability; Froth stabilisers (Cresols, Aniline); Depressant NaCN selectively prevents ZnS from frothing while PbS floats!",
                    "Calcination = heating in ABSENCE/limited air (for carbonates & hydrated oxides); Roasting = heating in EXCESS air (for sulphide ores).",
                    "Ellingham Diagram: A metal whose ΔG° curve lies LOWER can reduce the oxide of any metal lying ABOVE it! Below 983 K, CO is better reductant than C; above 983 K, C is better!",
                    "Cast iron (3% C) vs Wrought iron (purest commercial iron, <0.2% C, prepared in reverberatory furnace lined with haematite)!",
                ],
                "ncert": "In Zone Refining, impurities stay in the MOLTEN zone and get swept to one end!",
            },
        ],
        "qa": [
            {"id": "qa66_mt1", "q": "What is the role of NaCN depressant in froth floatation of an ore containing both ZnS and PbS?", "a": "NaCN selectively forms a soluble complex Na₂[Zn(CN)₄] on ZnS surface preventing it from forming froth, allowing PbS alone to float!"},
            {"id": "qa66_mt2", "q": "What is Copper Matte?", "a": "A molten mixture of Cu₂S and FeS formed during smelting of copper pyrites!"},
        ],
    },
    {
        "id": "note66_ic_fblock_ox", "subject_id": "inorganic_chem", "num": 6, "name": "f-Block, Oxoacids of P/S/Cl & Interhalogens Master Sheet", "high_yield": True, "source": "NCERT",
        "summary": "Structures of all NCERT oxoacids, Lanthanoid/Actinoid traps & Xenon compounds.",
        "sections": [
            {
                "title": "NCERT Oxoacids Structural Bonds Count (Direct NEET Table)", "high_yield": True,
                "table": {
                    "headers": ["Oxoacid", "Formula", "Central Ox. State", "Special Bond / Basicity"],
                    "rows": [
                        ["Hypophosphorous", "H₃PO₂", "+1", "1 P–OH (Monobasic), 2 P–H (Strong reductant!)"],
                        ["Orthophosphorous", "H₃PO₃", "+3", "2 P–OH (Dibasic), 1 P–H (Disproportionates on Δ)"],
                        ["Orthophosphoric", "H₃PO₄", "+5", "3 P–OH (Tribasic), 0 P–H (Non-reducing)"],
                        ["Pyrophosphoric", "H₄P₂O₇", "+5", "1 P–O–P bond, 4 P–OH"],
                        ["Caro's Acid", "H₂SO₅", "+6 ★", "1 Peroxo (–O–O–) bond"],
                        ["Marshall's Acid", "H₂S₂O₈", "+6 ★", "1 Peroxo (–O–O–) bond"],
                        ["Oleum", "H₂S₂O₇", "+6", "1 S–O–S bond (0 peroxo!)"],
                    ],
                },
                "bullets": [
                    "Lanthanoids with half/full f-shells: Eu²⁺ (4f⁷), Gd³⁺ (4f⁷), Tb⁴⁺ (4f⁷), Yb²⁺ (4f¹⁴), Lu³⁺ (4f¹⁴) — colourless ions: La³⁺(f⁰), Gd³⁺(f⁷), Lu³⁺(f¹⁴)!",
                    "Actinoid contraction is GREATER than Lanthanoid contraction because 5f electrons have even POORER shielding than 4f electrons!",
                    "First noble gas compound ever prepared (Neil Bartlett, 1962): O₂⁺[PtF₆]⁻ inspired red Xe⁺[PtF₆]⁻ because IE₁(Xe) ≈ IE₁(O₂) ≈ 1170 kJ/mol!",
                    "Structures: XeF₂ (Linear, 3 lp), XeF₄ (Square planar, 2 lp), XeF₆ (Distorted octahedral, 1 lp), XeOF₄ (Square pyramidal, 1 lp), XeO₃ (Pyramidal, 1 lp)!",
                ],
                "trap": "In H₃PO₃, there are 3 H atoms yet it is DIBASIC (only 2 H are attached to O; the 3rd is directly bonded to P)!",
            },
        ],
        "qa": [
            {"id": "qa66_fo1", "q": "How many S–O–S and O–O linkages are present in Oleum (H₂S₂O₇) vs Marshall's acid (H₂S₂O₈)?", "a": "Oleum: 1 S–O–S, 0 O–O; Marshall's acid: 0 S–O–S, 1 O–O peroxo linkage!"},
            {"id": "qa66_fo2", "q": "Why is Gd (Z=64) configuration [Xe] 4f⁷ 5d¹ 6s² instead of 4f⁸ 6s²?", "a": "Because half-filled 4f⁷ subshell provides extra exchange-energy stability!"},
        ],
    },

    # ── ORGANIC CHEMISTRY (+4 DEEP CHAPTERS) ──
    {
        "id": "note66_oc_hydro_halo", "subject_id": "organic_chem", "num": 3, "name": "Hydrocarbons & Haloalkanes: SN1/SN2/E1/E2 Decision Matrix", "high_yield": True, "source": "NCERT",
        "summary": "Complete mechanism comparison, Carbocation rearrangements, Aromaticity & EAS directing traps.",
        "sections": [
            {
                "title": "SN1 vs SN2 vs E1 vs E2 Master Decision Table", "high_yield": True,
                "table": {
                    "headers": ["Property", "SN1", "SN2", "E1", "E2"],
                    "rows": [
                        ["Kinetics", "1st Order: k[RX]", "2nd Order: k[RX][Nu]", "1st Order: k[RX]", "2nd Order: k[RX][Base]"],
                        ["Intermediate", "Carbocation (Rearranges!)", "Pentavalent TS (No rearr.)", "Carbocation (Rearranges!)", "Concerted TS (Anti-H)"],
                        ["Substrate Order", "3° > 2° > 1°", "CH₃ > 1° > 2° >> 3°", "3° > 2° > 1°", "3° > 2° > 1° (Saytzeff)"],
                        ["Stereochemistry", "Racemisation (±)", "100% Walden Inversion ★", "Non-stereospecific", "Anti-periplanar"],
                        ["Favoured Solvent", "Polar Protic (H₂O, ROH)", "Polar Aprotic (DMSO, DMF)", "Polar Protic + Heat", "Strong base + Heat"],
                    ],
                },
                "bullets": [
                    "Allyl (CH₂=CH–CH₂X) & Benzyl (Ph–CH₂X) halides are super-reactive in BOTH SN1 (resonance carbocation) and SN2!",
                    "Chlorobenzene resists nucleophilic substitution due to: (1) resonance partial double bond, (2) sp² carbon electronegativity, (3) unstable phenyl cation, (4) electron-rich ring repulsion.",
                    "Nitration of benzene uses conc. HNO₃ + conc. H₂SO₄ where H₂SO₄ acts as ACID and HNO₃ acts as BASE generating Nitronium ion (NO₂⁺)!",
                    "Aromaticity quick winners: Cyclopropenyl cation (2π), Cyclopentadienyl anion (6π), Benzene (6π), Pyridine (6π), Pyrrole/Furan/Thiophene (6π), Tropylium cation (6π), Naphthalene (10π)!",
                ],
                "trap": "Vinyl chloride (CH₂=CH–Cl) & Chlorobenzene do NOT give white ppt with aq. AgNO₃!",
            },
        ],
        "qa": [
            {"id": "qa66_hh1", "q": "Why is Cyclooctatetraene (8π electrons) NOT antiaromatic?", "a": "Because it adopts a non-planar TUB-SHAPED conformation to escape antiaromatic instability, making it NON-aromatic!"},
            {"id": "qa66_hh2", "q": "Why does (CH₃)₃C–Br + NaOEt give 2-methylpropene instead of an ether?", "a": "Because 3° halide + strong base (EtO⁻) overwhelmingly undergoes E2 elimination instead of SN2 substitution!"},
        ],
    },
    {
        "id": "note66_oc_alc_carb", "subject_id": "organic_chem", "num": 5, "name": "Alcohols, Phenols, Ethers, Aldehydes & Ketones Mastery", "high_yield": True, "source": "NCERT",
        "summary": "Dehydration temp traps, Lucas test, Ether HI cleavage, Aldol/Cannizzaro & Grignard products.",
        "sections": [
            {
                "title": "Grignard Reagent (R–MgX) Complete Product Chart (NCERT)", "high_yield": True,
                "table": {
                    "headers": ["Reactant With R–MgX (then H₃O⁺)", "Final Product", "Key Note"],
                    "rows": [
                        ["Active H (H₂O, ROH, RNH₂, RC≡CH)", "Alkane (R–H)", "Strictly anhydrous ether required!"],
                        ["HCHO (Formaldehyde)", "1° Alcohol (R–CH₂OH)", "+1 Carbon chain"],
                        ["Other Aldehyde (R'CHO)", "2° Alcohol (R'–CH(OH)–R)", "—"],
                        ["Ketone / Ester (excess RMgX)", "3° Alcohol", "Esters consume 2 eq RMgX"],
                        ["CO₂ (Dry Ice)", "Carboxylic Acid (R–COOH)", "+1 Carbon acid"],
                        ["Ethylene Oxide (Oxirane)", "1° Alcohol (R–CH₂CH₂OH)", "+2 Carbons!"],
                    ],
                },
                "bullets": [
                    "Ethanol + conc. H₂SO₄ temperature trap: at 413 K (140°C) → Diethyl ether (SN2); at 443 K (170°C) → Ethene (E1/E2)!",
                    "Alcohol dehydration ease: 3° > 2° > 1° (via carbocation intermediate — watch for 1,2-hydride/methyl shifts!).",
                    "Acidity order: H₂O > 1° ROH > 2° ROH > 3° ROH (EXCEPTION: Methanol CH₃OH is slightly MORE acidic than Water!).",
                    "Nucleophilic addition to C=O: HCHO > CH₃CHO > PhCHO > CH₃COCH₃ > PhCOCH₃ > PhCOPh!",
                    "2,4-DNP reacts with ALL aldehydes & ketones; NaHSO₃ reacts with aldehydes & methyl ketones (bulky ketones like PhCOPh do NOT react!).",
                ],
                "trap": "In Lucas test, Benzyl alcohol & Allyl alcohol are 1° yet give IMMEDIATE turbidity like 3° alcohols (stable resonance carbocation)!",
            },
        ],
        "qa": [
            {"id": "qa66_ac1", "q": "What happens when Anisole (Ph–O–CH₃) is heated with HI?", "a": "Always gives Phenol (Ph–OH) + Methyl iodide (CH₃I) because Ph–O bond has partial double-bond character and resists cleavage!"},
            {"id": "qa66_ac2", "q": "Why is Phenol a much stronger acid than Ethanol?", "a": "Because Phenoxide ion (PhO⁻) is strongly resonance-stabilised across the benzene ring, whereas Ethoxide ion (EtO⁻) is destabilised by +I effect of ethyl group!"},
        ],
    },
    {
        "id": "note66_oc_amines_bio", "subject_id": "organic_chem", "num": 7, "name": "Amines, Diazonium Salts & Biomolecules Complete NCERT", "high_yield": True, "source": "NCERT",
        "summary": "Basicity orders, Zwitterions, Reducing sugars, DNA/RNA structure, Vitamins & Denaturation.",
        "sections": [
            {
                "title": "Vitamins Complete NCERT Table 14.3 (Source & Deficiency)", "high_yield": True,
                "table": {
                    "headers": ["Vitamin", "Chemical Name", "Solubility", "Deficiency Disease (NCERT)"],
                    "rows": [
                        ["Vit A", "Retinol", "Fat-soluble", "Xerophthalmia (cornea hardening), Night blindness"],
                        ["Vit B₁", "Thiamine", "Water-soluble", "Beri-beri (loss of appetite, retarded growth)"],
                        ["Vit B₂", "Riboflavin", "Water-soluble", "Cheilosis (fissuring at mouth corners), digestive disorders"],
                        ["Vit B₆", "Pyridoxine", "Water-soluble", "Convulsions"],
                        ["Vit B₁₂", "Cyanocobalamin (Co ★)", "Water-soluble (Stored!)", "Pernicious anaemia (RBC deficient in Hb)"],
                        ["Vit C", "Ascorbic acid", "Water-soluble", "Scurvy (bleeding gums)"],
                        ["Vit D", "Calciferol", "Fat-soluble", "Rickets (children) & Osteomalacia (adults)"],
                        ["Vit E", "Tocopherol", "Fat-soluble", "Increased fragility of RBCs & muscular weakness"],
                        ["Vit K", "Phylloquinone", "Fat-soluble", "Increased blood clotting time"],
                    ],
                },
                "bullets": [
                    "Aniline is a MUCH weaker base than Ammonia & aliphatic amines because the N lone pair is delocalised into the benzene ring.",
                    "Aromatic diazonium salts (ArN₂⁺Cl⁻) are stable at 0–5°C due to resonance, whereas aliphatic diazonium salts decompose instantly to alcohols + N₂!",
                    "Disaccharides NCERT linkages: Sucrose (α-D-Glu C1–β-D-Fru C2, non-reducing), Maltose (α-D-Glu C1–C4, reducing), Lactose (β-D-Gal C1–β-D-Glu C4, reducing)!",
                    "Protein structures: 1° (amino acid sequence), 2° (α-helix & β-pleated sheet via H-bonds), 3° (3D folding via H-bonds, disulphide, van der Waals, electrostatic), 4° (multiple subunits like Hb).",
                ],
                "ncert": "Vitamin B₁₂ is the ONLY water-soluble vitamin that can be stored in the human body (liver)!",
            },
        ],
        "qa": [
            {"id": "qa66_ab1", "q": "Why does Aniline give 47% meta-nitroaniline on direct nitration with conc. HNO₃/H₂SO₄?", "a": "In strongly acidic medium, Aniline gets protonated to Anilinium ion (–NH₃⁺), which is strongly META-directing!"},
            {"id": "qa66_ab2", "q": "Which sugar is non-reducing among Glucose, Fructose, Maltose, Lactose, and Sucrose?", "a": "Sucrose! Because both reducing carbonyl carbons (C1 of glucose and C2 of fructose) are locked in the glycosidic bond!"},
        ],
    },
    {
        "id": "note66_oc_poc", "subject_id": "organic_chem", "num": 9, "name": "Purification & Practical Organic Chemistry (POC NCERT)", "high_yield": True, "source": "NCERT",
        "summary": "Lassaigne's tests, Dumas vs Kjeldahl, Carius, Chromatography & Functional Group Spot Tests.",
        "sections": [
            {
                "title": "Lassaigne's Sodium Fusion Extract Master Summary", "high_yield": True,
                "bullets": [
                    "Purpose of Sodium Fusion: converts covalent organic elements (N, S, X) into water-soluble IONIC sodium salts (NaCN, Na₂S, NaX)!",
                    "Nitrogen test: NaCN + FeSO₄ → Na₄[Fe(CN)₆] + Fe³⁺ → Fe₄[Fe(CN)₆]₃ (Prussian Blue / Ferriferrocyanide).",
                    "Sulphur test: (1) Sodium nitroprusside → Violet [Fe(CN)₅NOS]⁴⁻; (2) Acetic acid + Lead acetate → Black PbS ppt!",
                    "Both N + S (e.g. Thiourea): forms NaSCN → + Fe³⁺ gives BLOOD RED [Fe(SCN)]²⁺!",
                    "Halogens test: boil extract with conc. HNO₃ FIRST to expel HCN & H₂S (otherwise AgCN/Ag₂S interfere!), then add AgNO₃!",
                    "Dumas method estimates N in ALL organic compounds (as N₂ gas over KOH); Kjeldahl FAILS for Nitro, Azo & Pyridine!",
                ],
                "trap": "Hydrazine (NH₂–NH₂) contains N yet does NOT give Lassaigne's test for Nitrogen because it has NO Carbon to form NaCN!",
            },
        ],
        "qa": [
            {"id": "qa66_pc1", "q": "Why is Lassaigne's extract boiled with conc. HNO₃ before testing for halogens with AgNO₃?", "a": "To decompose NaCN and Na₂S into volatile HCN and H₂S so they don't give interfering AgCN/Ag₂S precipitates!"},
            {"id": "qa66_pc2", "q": "Which method works best to separate o-Nitrophenol from p-Nitrophenol?", "a": "Steam distillation! o-Nitrophenol has intramolecular H-bonding (steam volatile), whereas p-Nitrophenol has intermolecular H-bonding (non-volatile)!"},
        ],
    },

    # ── BOTANY (+3 DEEP CHAPTERS) ──
    {
        "id": "note66_bot_microbes_bio", "subject_id": "botany", "num": 14, "name": "Microbes in Human Welfare & Biomolecules Quick Revision", "high_yield": True, "source": "NCERT",
        "summary": "Complete industrial microbes, BOD, Biocontrol, Biofertilisers & Enzyme kinetics master table.",
        "sections": [
            {
                "title": "Microbes & Their Exact Products (NCERT High-Frequency Table)", "high_yield": True,
                "table": {
                    "headers": ["Microbe", "Type", "Product / Role (NCERT)"],
                    "rows": [
                        ["Aspergillus niger", "Fungus", "Citric acid"],
                        ["Acetobacter aceti", "Bacterium", "Acetic acid"],
                        ["Clostridium butylicum", "Bacterium", "Butyric acid"],
                        ["Lactobacillus", "Bacterium", "Lactic acid · Curd (+Vitamin B₁₂)"],
                        ["Saccharomyces cerevisiae", "Yeast (Fungus)", "Ethanol · Bread (Baker's & Brewer's yeast)"],
                        ["Streptococcus", "Bacterium", "Streptokinase ('Clot buster' for MI patients!)"],
                        ["Trichoderma polysporum", "Fungus", "Cyclosporin A (Immunosuppressant in transplants!)"],
                        ["Monascus purpureus", "Yeast", "Statins (Blood-cholesterol lowering agent!)"],
                        ["Bacillus thuringiensis", "Bacterium", "Bt toxin (Biocontrol of butterfly caterpillars)"],
                        ["Trichoderma (free-living)", "Fungus", "Root ecosystem biocontrol against plant pathogens"],
                    ],
                },
                "bullets": [
                    "Enzyme cofactors: (1) Prosthetic group (organic, TIGHTLY bound, e.g. Haem in Peroxidase & Catalase), (2) Coenzyme (organic, loosely/transiently bound, e.g. NAD/NADP with Niacin), (3) Metal ions (Zn²⁺ in Carboxypeptidase).",
                    "In competitive inhibition, inhibitor closely resembles substrate (e.g. Malonate inhibits Succinate dehydrogenase) → overcome by increasing substrate concentration!",
                    "BOD (Biochemical Oxygen Demand) = amount of O₂ consumed if all organic matter in 1 L of water were oxidised by bacteria!",
                ],
                "ncert": "Nucleopolyhedrovirus (Baculoviruses) have ZERO negative impacts on plants, mammals, birds, fish or non-target insects — ideal for IPM!",
            },
        ],
        "qa": [
            {"id": "qa66_mb1", "q": "How do Statins lower blood cholesterol levels?", "a": "By acting as a COMPETITIVE INHIBITOR of the enzyme responsible for cholesterol synthesis (HMG-CoA reductase)!"},
            {"id": "qa66_mb2", "q": "What is the catalytic role of Haem in Peroxidase and Catalase?", "a": "Haem is a tightly bound prosthetic group at the active site that catalyses breakdown of H₂O₂ into H₂O and O₂!"},
        ],
    },
    {
        "id": "note66_bot_mol_rep", "subject_id": "botany", "num": 13, "name": "Molecular Biology Master: Replication, Transcription & Lac Operon", "high_yield": True, "source": "NCERT",
        "summary": "Griffith/Hershey-Chase/Meselson-Stahl, Transcription unit, Splicing, Translation & Operon.",
        "sections": [
            {
                "title": "DNA vs RNA Stability & Landmark Experiments", "high_yield": True,
                "bullets": [
                    "Why DNA is better for storage while RNA is better for expression: DNA lacks reactive 2'-OH group, has Thymine (extra stability over Uracil), mutates slower, and is double-stranded with repair!",
                    "Hershey–Chase (1952): ³²P labelled DNA (found inside E. coli cells!) vs ³⁵S labelled Protein coat (remained in supernatant) → UNEQUIVOCAL proof DNA is genetic material!",
                    "Meselson–Stahl (1958, E. coli): Heavy ¹⁵N DNA grown in ¹⁴N gave 100% Hybrid after 20 min (Gen 1), 50% Hybrid + 50% Light after 40 min (Gen 2), 25% Hybrid + 75% Light after 60 min (Gen 3)!",
                    "Taylor (1958) proved semiconservative replication in EUKARYOTES (Vicia faba / Faba beans) using radioactive Thymidine!",
                    "Transcription Unit: Promoter (5'-end of coding strand), Structural gene, Terminator (3'-end of coding strand); Coding strand has SAME sequence as RNA (with T instead of U)!",
                    "Translation: Charging of tRNA (Aminoacylation) uses ATP; 23S rRNA in bacteria acts as RIBOZYME catalysing peptide bond formation!",
                ],
                "trap": "In a transcription unit, RNA is synthesised complementary to the TEMPLATE strand (3'→5'), so its sequence matches the CODING strand (5'→3', T→U)!",
            },
        ],
        "qa": [
            {"id": "qa66_mr1", "q": "If a coding strand is 5'-ATGCATGC-3', what is the mRNA sequence?", "a": "5'-AUGCAUGC-3' (identical to coding strand, just replace T with U)!"},
            {"id": "qa66_mr2", "q": "What is the role of Sigma (σ) and Rho (ρ) factors in bacterial transcription?", "a": "Sigma (σ) binds RNA polymerase for INITIATION at promoter; Rho (ρ) causes TERMINATION!"},
            {"id": "qa66_mr3", "q": "What happens in DNA fingerprinting steps?", "a": "Isolation → Digestion (RE) → Agarose Electrophoresis → Southern Blotting (Nylon/Nitrocellulose) → Hybridisation (VNTR probe) → Autoradiography!"},
        ],
    },
    {
        "id": "note66_bot_living_plant", "subject_id": "botany", "num": 1, "name": "Living World, Taxonomy & Plant Physiology Rapid-Fire Traps", "high_yield": True, "source": "NCERT",
        "summary": "All NCERT Botany rapid-fire statements, tricky exceptions & experiment scientists.",
        "sections": [
            {
                "title": "Photosynthesis Discovery Scientists (Exact NEET Match)", "high_yield": True,
                "table": {
                    "headers": ["Scientist", "Year", "Experiment / Discovery (NCERT)"],
                    "rows": [
                        ["Joseph Priestley", "1770 / 1774", "Bell jar (mint plant + mouse + candle) — discovered O₂!"],
                        ["Jan Ingenhousz", "1779", "Sunlight essential; Aquatic plant green parts release O₂ bubbles"],
                        ["Julius von Sachs", "1854", "Glucose made in green parts (chloroplasts), stored as Starch"],
                        ["T.W. Engelmann", "1882", "Prism + Cladophora + aerobic bacteria → First ACTION SPECTRUM (Blue & Red peaks!)"],
                        ["Cornelius van Niel", "1931", "Purple & green sulphur bacteria (H₂S → S) proved O₂ comes from H₂O, NOT CO₂!"],
                    ],
                },
                "bullets": [
                    "Kranz anatomy (wreath-like bundle sheath cells around vascular bundles): thick walls impervious to gases, NO intercellular spaces, abundant large agranal chloroplasts with RuBisCO!",
                    "In C₄ plants (Maize, Sorghum, Sugarcane): Primary CO₂ acceptor = PEP (3C) in Mesophyll via PEPcase; First stable product = OAA (4C); Calvin cycle runs strictly in Bundle sheath!",
                    "Respiratory substrates enter amphibolic pathway: Fats → Glycerol (PGAL) + Fatty acids (Acetyl-CoA); Proteins → Amino acids → Pyruvate / Acetyl-CoA / Krebs!",
                    "Absolute growth rate vs Relative growth rate: Two leaves of 5 cm² and 50 cm² both grow by +5 cm² → same absolute growth (+5), but smaller leaf has 10× higher relative growth (100% vs 10%)!",
                ],
                "ncert": "PEPcase enzyme has ZERO oxygenase activity — that is why C₄ plants completely avoid Photorespiration!",
            },
        ],
        "qa": [
            {"id": "qa66_lp1", "q": "Why did Engelmann use aerobic bacteria with Cladophora alga?", "a": "To detect the exact wavelengths (blue & red light) where maximum O₂ was evolved during photosynthesis!"},
            {"id": "qa66_lp2", "q": "Which enzyme is absent in mesophyll cells of C₄ plants and which is absent in bundle sheath cells?", "a": "RuBisCO is ABSENT in mesophyll cells; PEPcase is ABSENT in bundle sheath cells!"},
        ],
    },

    # ── ZOOLOGY (+3 DEEP CHAPTERS) ──
    {
        "id": "note66_zoo_breath_excr", "subject_id": "zoology", "num": 3, "name": "Breathing, Circulation & Excretion: Complete Numbers Sheet", "high_yield": True, "source": "NCERT",
        "summary": "Every NCERT Human Physiology number, curve shift, ECG defect & Nephron hormone in one page.",
        "sections": [
            {
                "title": "Human Physiology Vital Numbers (Direct NEET MCQs)", "high_yield": True,
                "table": {
                    "headers": ["Parameter", "Exact NCERT Value", "Clinical / Physiological Trap"],
                    "rows": [
                        ["Alveolar pO₂ / pCO₂", "104 mmHg / 40 mmHg", "Systemic oxygenated blood = 95 / 40 mmHg"],
                        ["Tissue pO₂ / pCO₂", "40 mmHg / 45 mmHg", "Promotes O₂ unloading (Bohr effect!)"],
                        ["O₂ delivered per 100 mL blood", "5 mL (Normal) · 15 mL (Strenuous)", "CO₂ delivered per 100 mL deoxy blood = 4 mL!"],
                        ["Heart Rate / Cardiac Cycle", "72 beats/min · 0.8 sec", "Stroke Volume = 70 mL → Cardiac Output ≈ 5 L/min"],
                        ["GFR / Urine Output", "125 mL/min (180 L/day) · 1.5 L/day", "~99% filtrate reabsorbed; 25–30 g Urea excreted/day"],
                        ["Medullary Gradient", "300 → 1200 mOsmol/L", "4× concentrated via Henle's loop + Vasa recta"],
                    ],
                },
                "bullets": [
                    "Inspiration is ACTIVE (Diaphragm contracts & flattens + External intercostals lift ribs → thoracic volume↑ → intrapulmonary pressure↓).",
                    "Normal expiration is PASSIVE (Diaphragm & external intercostals relax); forceful expiration uses Internal intercostals & abdominal muscles!",
                    "Heart disorders: CAD/Atherosclerosis (Ca, fat, cholesterol plaque), Angina (acute chest pain — insufficient O₂), Heart Failure (inadequate pumping), Cardiac Arrest (heart stops), Heart Attack (myocardial damage)!",
                    "Kidney accessory excretion: Lungs (~200 mL CO₂/min), Liver (Bilirubin, Biliverdin, Cholesterol, Vitamins via bile), Sweat glands (NaCl, small urea/lactic acid), Sebaceous glands (sterols, hydrocarbons, waxes).",
                ],
                "trap": "Heart Attack ≠ Cardiac Arrest ≠ Heart Failure! Know exact NCERT distinctions!",
            },
        ],
        "qa": [
            {"id": "qa66_be1", "q": "What does enlargement of the Q and R waves or flattening of the T-wave in an ECG signify?", "a": "Deviation from standard ECG shape indicates abnormality/disease; end of T-wave marks the end of ventricular systole!"},
            {"id": "qa66_be2", "q": "Which part of the nephron is impermeable to electrolytes yet permeable to water?", "a": "Descending limb of Loop of Henle (concentrates filtrate as it moves down into hyperosmotic medulla)!"},
        ],
    },
    {
        "id": "note66_zoo_health_drugs", "subject_id": "zoology", "num": 11, "name": "Human Health, Immunity, Cancer & Drugs Complete NCERT", "high_yield": True, "source": "NCERT",
        "summary": "All 4 Innate barriers, Active vs Passive immunity, Malaria life cycle, Cancer & Drug plants.",
        "sections": [
            {
                "title": "Four Barriers of Innate Immunity & Drug Plant Table", "high_yield": True,
                "table": {
                    "headers": ["Category", "NCERT Exact Examples"],
                    "rows": [
                        ["Physical Barriers", "Skin · Mucus coating of respiratory, GI & urogenital tracts"],
                        ["Physiological Barriers", "Stomach HCl · Saliva in mouth · Tears from eyes"],
                        ["Cellular Barriers", "PMNL (Neutrophils), Monocytes, Natural Killer (NK) lymphocytes, Macrophages"],
                        ["Cytokine Barriers", "Interferons (secreted by virus-infected cells to protect non-infected cells ★)"],
                        ["Opioids (Depressant)", "Papaver somniferum (Poppy latex) → Morphine, Heroin/Smack (Diacetylmorphine)"],
                        ["Cannabinoids (CV)", "Cannabis sativa (Inflorescence/leaves/resin) → Marijuana, Hashish, Charas, Ganja"],
                        ["Coca Alkaloids (Stimulant)", "Erythroxylum coca (South America) → Cocaine/Coke/Crack (Interferes with Dopamine!)"],
                        ["Hallucinogens", "Atropa belladonna, Datura (and high-dose Cocaine)"],
                    ],
                },
                "bullets": [
                    "Malaria (Plasmodium vivax, malariae, falciparum — malignant/most serious!): Sexual stages (Gametocytes) develop in HUMAN RBCs; Fertilisation & Sporozoite formation happen in MOSQUITO gut → salivary glands!",
                    "Autoimmune diseases: Rheumatoid arthritis (immune system attacks self-cells).",
                    "Active Immunity (slow, long-lasting — infection or vaccines like Hepatitis-B recombinant yeast vaccine!) vs Passive Immunity (fast, ready-made antibodies — Colostrum IgA, Foetus IgG, Anti-tetanus, Snake anti-venom!).",
                    "Nicotine (Tobacco) stimulates Adrenal gland to release Adrenaline & Noradrenaline → raises BP & heart rate; Smoking increases CO in blood reducing haembound O₂!",
                ],
                "ncert": "MALT (Mucosa-Associated Lymphoid Tissue) constitutes ~50% of all lymphoid tissue in the human body!",
            },
        ],
        "qa": [
            {"id": "qa66_hd1", "q": "Where do fertilisation and development of Plasmodium gametocytes occur?", "a": "Gametocytes form in human RBCs, while fertilisation and development occur inside the FEMALE ANOPHELES mosquito's gut!"},
            {"id": "qa66_hd2", "q": "Why are α-Interferons given to cancer patients?", "a": "As Biological Response Modifiers that activate the patient's immune system to detect and destroy tumour cells!"},
        ],
    },
    {
        "id": "note66_zoo_repro_art", "subject_id": "zoology", "num": 10, "name": "Human Reproduction, Hormonal Control & Reproductive Health", "high_yield": True, "source": "NCERT",
        "summary": "Hormone feedback graphs, Menstrual cycle peaks, Placenta, Contraceptive types & ART shortcuts.",
        "sections": [
            {
                "title": "Menstrual Cycle Hormonal Peaks & Ovarian Events", "high_yield": True,
                "table": {
                    "headers": ["Phase", "Days", "Pituitary Hormones", "Ovarian Hormones", "Uterine / Ovarian Event"],
                    "rows": [
                        ["Menstrual", "1–5", "LH & FSH low", "Estrogen & Prog. drop ★", "Endometrium breaks down & sheds"],
                        ["Follicular (Prolif.)", "6–13", "FSH & LH rise gradually", "Estrogen RISES sharply", "Primary → Graafian follicle; endometrium regenerates"],
                        ["Ovulatory", "~Day 14", "LH SURGE (Max!) & FSH peak", "Estrogen peaks", "Graafian follicle ruptures → releases 2° oocyte!"],
                        ["Luteal (Secretory)", "15–28", "LH & FSH decline", "PROGESTERONE peaks ★", "Corpus luteum maintains endometrium for implantation"],
                    ],
                },
                "bullets": [
                    "Spermiogenesis = transformation of Spermatids into Spermatozoa; Spermiation = release of sperms from Sertoli cells into seminiferous tubule lumen!",
                    "At puberty, only 60,000–80,000 primary follicles remain in each ovary (large degeneration called follicular atresia).",
                    "Human placenta is structural & functional unit between embryo and mother; connects via Umbilical cord; secretes hCG, hPL, Estrogens & Progestogens!",
                    "Copper IUDs (CuT, Cu7, Multiload 375) release Cu²⁺ suppressing sperm motility; Hormone IUDs (Progestasert, LNG-20) make uterus unsuitable for implantation!",
                    "Saheli (non-steroidal once-a-week pill developed at CDRI Lucknow) has very few side effects and high contraceptive value!",
                ],
                "trap": "Do NOT confuse Spermiogenesis (maturation of spermatid → sperm) with Spermiation (release of sperm from Sertoli cell)!",
            },
        ],
        "qa": [
            {"id": "qa66_ra1", "q": "What causes degeneration of Corpus Luteum and onset of menstruation if fertilisation does not occur?", "a": "Absence of hCG leads to Corpus Luteum degenerating into Corpus Albicans → sudden drop in Progesterone causes endometrial shedding!"},
            {"id": "qa66_ra2", "q": "What is the exact difference between ZIFT and IUT?", "a": "ZIFT transfers zygote or early embryo (UP TO 8 blastomeres) into Fallopian tube; IUT transfers embryo (>8 blastomeres) directly into Uterus!"},
        ],
    },
]
