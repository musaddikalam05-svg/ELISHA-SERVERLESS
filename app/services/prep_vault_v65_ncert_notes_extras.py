# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v65.0 — NCERT 1st-Priority High-Yield Notes (+22), Named Reactions (+25 -> 105) & Constants (+25 -> 105, 9 Groups)."""
from __future__ import annotations
from typing import Any


def _rxn(rid: str, sid: str, ch: str, name: str, latex: str, mech: str, *, reagent: str = "", cond: str = "", trap: str = "", trick: str = "", key: bool = False) -> dict[str, Any]:
    return {
        "id": rid, "subject_id": sid, "chapter": ch, "name": name, "latex": latex,
        "mechanism": mech, "reagent": reagent, "cond": cond, "trap": trap, "trick": trick, "key": key, "source": "NCERT",
    }


V65_EXTRA_REACTIONS: list[dict[str, Any]] = [
    _rxn("rxn65_pinacol", "organic_chem", "Alcohols, Phenols & Ethers", "Pinacol–Pinacolone Rearrangement",
         r"(\text{CH}_3)_2\text{C(OH)–C(OH)(CH}_3)_2 \xrightarrow{\text{H}^+,\;\Delta} (\text{CH}_3)_3\text{C–CO–CH}_3\;\text{(Pinacolone)}",
         "Acid-catalysed dehydration of vicinal diols via 1,2-alkyl/aryl shift (migratory aptitude: Ph > H ≈ 3° > 2° > Me).",
         reagent="dil. H₂SO₄", cond="Δ (Carbocation shift)", key=True),
    _rxn("rxn65_claisen_cond", "organic_chem", "Aldehydes, Ketones & Acids", "Claisen Ester Condensation",
         r"2\,\text{CH}_3\text{COOEt} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) EtONa / EtOH}} \text{CH}_3\text{COCH}_2\text{COOEt}\;\text{(Ethyl acetoacetate)}",
         "Self-condensation of esters having at least TWO α-hydrogens forming β-keto esters.",
         reagent="NaOEt / EtOH", cond="≥2 α-H required", key=True),
    _rxn("rxn65_dieckmann", "organic_chem", "Aldehydes, Ketones & Acids", "Dieckmann Cyclisation",
         r"\text{EtOOC–(CH}_2)_4\text{–COOEt} \xrightarrow[\text{H}_3\text{O}^+]{\text{NaOEt}} \text{2-Ethoxycarbonylcyclopentanone}",
         "Intramolecular Claisen condensation of 1,6- or 1,7-diesters yielding 5- or 6-membered cyclic β-keto esters.",
         reagent="NaOEt / Δ", cond="Intramolecular Claisen"),
    _rxn("rxn65_birch", "organic_chem", "Hydrocarbons", "Birch Reduction",
         r"\text{Benzene} \xrightarrow[\text{EtOH}]{\text{Na / liq. NH}_3} \text{1,4-Cyclohexadiene (Unconjugated)}",
         "Solvated electrons reduce benzene rings to 1,4-dienes; EDG stays ON the double bond, EWG stays OFF the double bond!",
         reagent="Na / liq. NH₃ / EtOH", cond="Anti-addition on alkynes → trans-alkene", key=True),
    _rxn("rxn65_carbylamine", "organic_chem", "Amines", "Carbylamine (Isocyanide) Test",
         r"\text{R–NH}_2 + \text{CHCl}_3 + 3\,\text{alc. KOH} \xrightarrow{\Delta} \text{R–NC (Foul smell)} + 3\,\text{KCl} + 3\,\text{H}_2\text{O}",
         "Exclusive confirmatory test for ALL 1° amines (both aliphatic & aromatic); 2° and 3° amines do NOT respond!",
         reagent="CHCl₃ + alc. KOH", cond="Δ (Dichlorocarbene :CCl₂ intermediate)", key=True),
    _rxn("rxn65_hinsberg", "organic_chem", "Amines", "Hinsberg Test (1°, 2°, 3° Amine Distinction)",
         r"\text{RNH}_2 + \text{PhSO}_2\text{Cl} \to \text{PhSO}_2\text{NHR}\;\text{(Soluble in KOH)} \;\;|\;\; \text{R}_2\text{NH} \to \text{Insoluble in KOH}",
         "Benzenesulphonyl chloride gives alkali-soluble sulphonamide with 1°, alkali-insoluble with 2°, and NO reaction with 3° amines!",
         reagent="PhSO₂Cl + aq. KOH", cond="Room temp", key=True),
    _rxn("rxn65_mustard_oil", "organic_chem", "Amines", "Hofmann Mustard Oil Reaction",
         r"\text{R–NH}_2 + \text{CS}_2 \xrightarrow{\text{HgCl}_2,\;\Delta} \text{R–N}=\text{C}=\text{S}\;\text{(Alkyl isothiocyanate, mustard odour)} + \text{HgS}\!\downarrow",
         "Distinguishes primary aliphatic amines by characteristic pungent mustard-oil odour.",
         reagent="CS₂ + HgCl₂", cond="Δ (1° aliphatic amines)"),
    _rxn("rxn65_haloform", "organic_chem", "Aldehydes, Ketones & Acids", "Haloform / Iodoform Reaction",
         r"\text{R–CO–CH}_3 + 3\,\text{I}_2 + 4\,\text{NaOH} \longrightarrow \text{CHI}_3\!\downarrow\;\text{(Yellow ppt)} + \text{RCOONa} + 3\,\text{NaI} + 3\,\text{H}_2\text{O}",
         "Given ONLY by compounds with CH₃–CO– or CH₃–CH(OH)– group (Acetaldehyde, Ethanol, 2-Propanol, Methyl ketones)!",
         reagent="I₂ + NaOH (or NaOI)", cond="Yellow antiseptic ppt", key=True,
         trap="Acetic acid, Acetamide, Ethyl acetate & Methanol do NOT give positive Iodoform test!"),
    _rxn("rxn65_tollens", "organic_chem", "Aldehydes, Ketones & Acids", "Tollens' Silver Mirror Test",
         r"\text{R–CHO} + 2[\text{Ag(NH}_3)_2]^+ + 3\,\text{OH}^- \xrightarrow{\Delta} \text{RCOO}^- + 2\,\text{Ag}\!\downarrow\;\text{(Mirror)} + 4\,\text{NH}_3 + 2\,\text{H}_2\text{O}",
         "Given by ALL aldehydes (aliphatic & aromatic), Formic acid (HCOOH), α-hydroxy ketones & terminal alkynes (white ppt).",
         reagent="Ammoniacal AgNO₃", cond="Warm water bath", key=True),
    _rxn("rxn65_fehling", "organic_chem", "Aldehydes, Ketones & Acids", "Fehling's Solution Test",
         r"\text{R–CHO} + 2\,\text{Cu}^{2+} + 5\,\text{OH}^- \xrightarrow{\Delta} \text{RCOO}^- + \text{Cu}_2\text{O}\!\downarrow\;\text{(Brick-red ppt)} + 3\,\text{H}_2\text{O}",
         "Positive for ALIPHATIC aldehydes & Formic acid; AROMATIC aldehydes (Benzaldehyde) do NOT give Fehling's test!",
         reagent="CuSO₄ + Rochelle salt + NaOH", cond="Heat", key=True,
         trap="Benzaldehyde gives POSITIVE Tollens' test but NEGATIVE Fehling's test!"),
    _rxn("rxn65_victor_meyer", "organic_chem", "Alcohols, Phenols & Ethers", "Victor Meyer Test (1°, 2°, 3° Alcohols)",
         r"1^\circ \xrightarrow{\text{P/I}_2 \to \text{AgNO}_2 \to \text{HNO}_2 \to \text{NaOH}} \text{Blood Red} \;\;|\;\; 2^\circ \to \text{Blue} \;\;|\;\; 3^\circ \to \text{Colourless}",
         "Classic RBW (Red–Blue–White/Colourless) distinction test for primary, secondary & tertiary alcohols!",
         reagent="P+I₂ → AgNO₂ → HNO₂ → NaOH", cond="Mnemonic: RBW (1°-2°-3°)", key=True),
    _rxn("rxn65_etard", "organic_chem", "Aldehydes, Ketones & Acids", "Etard Reaction (Toluene → Benzaldehyde)",
         r"\text{Ph–CH}_3 \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) CrO}_2\text{Cl}_2 / \text{CS}_2} \text{Ph–CHO}\;\text{(Benzaldehyde)}",
         "Chromyl chloride oxidises methyl group on benzene via a brown chromium complex cleanly to benzaldehyde.",
         reagent="CrO₂Cl₂ / CS₂ then H₃O⁺", cond="Brown complex intermediate", key=True),
    _rxn("rxn65_gattermann_koch", "organic_chem", "Aldehydes, Ketones & Acids", "Gattermann–Koch Reaction",
         r"\text{C}_6\text{H}_6 + \text{CO} + \text{HCl} \xrightarrow{\text{anh. AlCl}_3 / \text{CuCl}} \text{C}_6\text{H}_5\text{CHO}",
         "Direct formylation of benzene to benzaldehyde using CO + HCl generating formyl cation (HCO⁺) in situ.",
         reagent="CO + HCl / AlCl₃ + CuCl", cond="High pressure", key=True),
    _rxn("rxn65_rosenmund", "organic_chem", "Aldehydes, Ketones & Acids", "Rosenmund Reduction",
         r"\text{R–COCl} + \text{H}_2 \xrightarrow{\text{Pd / BaSO}_4\;\text{(poisoned with S/Quinoline)}} \text{R–CHO} + \text{HCl}",
         "BaSO₄ + sulphur/quinoline poisons Pd catalyst so reduction stops at aldehyde without forming alcohol!",
         reagent="H₂ / Pd–BaSO₄", cond="Boiling xylene", trap="HCHO (Formaldehyde) CANNOT be prepared by Rosenmund because HCOCl is unstable!"),
    _rxn("rxn65_hvz", "organic_chem", "Aldehydes, Ketones & Acids", "Hell–Volhard–Zelinsky (HVZ) Reaction",
         r"\text{R–CH}_2\text{–COOH} \xrightarrow[\text{(ii) H}_2\text{O}]{\text{(i) X}_2 / \text{Red P}} \text{R–CH(X)–COOH}\;\text{(}\alpha\text{-Haloacid)}",
         "Selective α-halogenation (Cl₂ or Br₂) of carboxylic acids possessing an α-hydrogen.",
         reagent="Red P + Cl₂/Br₂ then H₂O", cond="Requires α-H", trap="HCOOH and PhCOOH do NOT give HVZ reaction!"),
    _rxn("rxn65_hall_heroult", "inorganic_chem", "d-Block & Metallurgy", "Hall–Heroult Process (Aluminium Extraction)",
         r"2\,\text{Al}_2\text{O}_3 + 3\,\text{C} \xrightarrow{\text{Na}_3\text{AlF}_6 + \text{CaF}_2,\;1173\text{ K}} 4\,\text{Al} + 3\,\text{CO}_2",
         "Cryolite (Na₃AlF₆) & Fluorspar (CaF₂) lower melting point of alumina and increase electrical conductivity!",
         reagent="Electrolysis (Graphite anode)", cond="1173 K", key=True),
    _rxn("rxn65_mond", "inorganic_chem", "d-Block & Metallurgy", "Mond's Process (Nickel Refining)",
         r"\text{Ni (impure)} + 4\,\text{CO} \xrightarrow{330\text{–}350\text{ K}} [\text{Ni(CO)}_4]\;\text{(Volatile)} \xrightarrow{450\text{–}470\text{ K}} \text{Ni (pure)} + 4\,\text{CO}",
         "Vapour-phase refining of Nickel via volatile tetrahedral nickel tetracarbonyl [Ni(CO)₄]!",
         reagent="CO gas", cond="Vapour-phase refining", key=True),
    _rxn("rxn65_van_arkel", "inorganic_chem", "d-Block & Metallurgy", "van Arkel Method (Zr & Ti Refining)",
         r"\text{Zr (impure)} + 2\,\text{I}_2 \xrightarrow{870\text{ K}} \text{ZrI}_4\;\text{(Volatile)} \xrightarrow{2075\text{ K (W filament)}} \text{Zr (ultra-pure)} + 2\,\text{I}_2",
         "Removes oxygen and nitrogen impurities from Zirconium (Zr) and Titanium (Ti) via volatile tetraiodides!",
         reagent="I₂ vapour + Tungsten filament", cond="Vapour-phase refining", key=True),
    _rxn("rxn65_solvay", "inorganic_chem", "s-Block Elements", "Solvay Ammonia–Soda Process (Na₂CO₃)",
         r"\text{NaCl} + \text{NH}_3 + \text{CO}_2 + \text{H}_2\text{O} \to \text{NaHCO}_3\!\downarrow \xrightarrow{\Delta} \text{Na}_2\text{CO}_3 + \text{H}_2\text{O} + \text{CO}_2",
         "Manufactures washing soda; NH₃ is recovered using Ca(OH)₂ leaving CaCl₂ as the ONLY byproduct!",
         reagent="Brine + NH₃ + CO₂", cond="Cannot make K₂CO₃", key=True),
    _rxn("rxn65_deacon", "inorganic_chem", "The p-Block Elements", "Deacon's Process (Chlorine Manufacture)",
         r"4\,\text{HCl} + \text{O}_2 \xrightarrow[\text{723 K}]{\text{CuCl}_2\;\text{catalyst}} 2\,\text{Cl}_2 + 2\,\text{H}_2\text{O}",
         "Catalytic air oxidation of hydrogen chloride gas using cupric chloride.",
         reagent="O₂ / CuCl₂", cond="723 K"),
    _rxn("rxn65_bosch", "inorganic_chem", "Hydrogen", "Bosch & Water-Gas Shift Process (H₂)",
         r"\text{CO} + \text{H}_2\text{O(g)} \xrightarrow[\text{FeCrO}_4]{\text{673 K}} \text{CO}_2 + \text{H}_2",
         "Increases H₂ yield from syngas (CO + H₂); CO₂ is scrubbed using sodium arsenite solution.",
         reagent="Steam + FeCrO₄ catalyst", cond="673 K"),
    _rxn("rxn65_contact", "inorganic_chem", "The p-Block Elements", "Contact Process (H₂SO₄ Manufacture)",
         r"2\,\text{SO}_2 + \text{O}_2 \xrightleftharpoons[\text{720 K, 2 bar}]{\text{V}_2\text{O}_5} 2\,\text{SO}_3 \xrightarrow{\text{H}_2\text{SO}_4} \text{H}_2\text{S}_2\text{O}_7\;\text{(Oleum)}",
         "SO₃ is absorbed in conc. H₂SO₄ (NOT directly in water, which creates dense acid mist!) to form Oleum.",
         reagent="V₂O₅ catalyst", cond="720 K, 2 bar", key=True),
    _rxn("rxn65_ostwald", "inorganic_chem", "The p-Block Elements", "Ostwald's Process (HNO₃ Manufacture)",
         r"4\,\text{NH}_3 + 5\,\text{O}_2 \xrightarrow[\text{500 K, 9 bar}]{\text{Pt / Rh gauge}} 4\,\text{NO} + 6\,\text{H}_2\text{O} \to \text{NO}_2 \xrightarrow{\text{H}_2\text{O}} \text{HNO}_3",
         "Catalytic oxidation of ammonia over Platinum–Rhodium gauze catalyst.",
         reagent="Pt/Rh catalyst", cond="500 K, 9 bar", key=True),
    _rxn("rxn65_haber", "inorganic_chem", "The p-Block Elements", "Haber–Bosch Process (NH₃ Manufacture)",
         r"\text{N}_2 + 3\,\text{H}_2 \xrightleftharpoons[\text{700 K, 200 atm}]{\text{FeO + K}_2\text{O + Al}_2\text{O}_3} 2\,\text{NH}_3 \quad (\Delta H = -46.1\,\text{kJ/mol})",
         "Exothermic with Δn_g = −2 → favoured by HIGH pressure (~200 atm) and optimal temperature (~700 K) with Fe catalyst + Mo/K₂O/Al₂O₃ promoter!",
         reagent="Fe catalyst + K₂O/Al₂O₃", cond="700 K, 200 atm", key=True),
    _rxn("rxn65_serpeck", "inorganic_chem", "d-Block & Metallurgy", "Serpeck's & Hoope's Electrolytic Refining (Al)",
         r"\text{Al}_2\text{O}_3 + 3\,\text{C} + \text{N}_2 \xrightarrow{2073\text{ K}} 2\,\text{AlN} + 3\,\text{CO}; \quad \text{AlN} + 3\,\text{H}_2\text{O} \to \text{Al(OH)}_3 + \text{NH}_3",
         "Serpeck's purifies white bauxite (SiO₂ impurity); Hoope's 3-layer cell refines Al to 99.98% purity!",
         reagent="C + N₂ (Serpeck) / 3-layer cell (Hoope)", cond="Metallurgy"),
]

V65_EXTRA_CONSTANTS: list[dict[str, Any]] = [
    {"id": "c65_blood_ph", "cat": "Biology & NEET Benchmarks", "name": "Human Blood & Urine pH", "latex": r"\text{Blood pH} = 7.4\;(7.35\text{–}7.45), \qquad \text{Urine pH} \approx 6.0, \qquad \text{Saliva pH} = 6.8", "copy": "7.4", "tip": "Gastric HCl pH = 1.8 (activates Pepsinogen → Pepsin); Pancreatic juice pH ≈ 7.8."},
    {"id": "c65_bp", "cat": "Biology & NEET Benchmarks", "name": "Normal Blood Pressure & Hypertension", "latex": r"\text{Normal BP} = \frac{120}{80}\,\text{mmHg}, \qquad \text{Hypertension} \ge \frac{140}{90}\,\text{mmHg}", "copy": "120/80", "tip": "120 = Systolic (pumping) pressure; 80 = Diastolic (resting) pressure."},
    {"id": "c65_hb_rbc", "cat": "Biology & NEET Benchmarks", "name": "RBC Count, Haemoglobin & Lifespan", "latex": r"\text{RBC} = 5\text{–}5.5\times 10^6\,\text{mm}^{-3}, \quad \text{Hb} = 12\text{–}16\,\text{g/100 mL}, \quad \text{Lifespan} = 120\,\text{days}", "copy": "12-16 g/dL", "tip": "Graveyard of RBCs = Spleen; 1 Hb binds max 4 O₂ molecules (1.34 mL O₂ per g Hb)."},
    {"id": "c65_wbc_plt", "cat": "Biology & NEET Benchmarks", "name": "WBC & Platelet Counts (Human Blood)", "latex": r"\text{WBC} = 6000\text{–}8000\,\text{mm}^{-3}, \qquad \text{Platelets} = 1.5\text{–}3.5\times 10^5\,\text{mm}^{-3}", "copy": "6000-8000", "tip": "Plasma = 55% of blood (90–92% water, 6–8% proteins: Fibrinogen, Globulins, Albumins)."},
    {"id": "c65_gfr", "cat": "Biology & NEET Benchmarks", "name": "Glomerular Filtration Rate & Urine Output", "latex": r"\text{GFR} = 125\,\text{mL/min} = 180\,\text{L/day}, \qquad \text{Urine} \approx 1.5\,\text{L/day}\;(99\%\text{ reabsorbed})", "copy": "125 mL/min", "tip": "Renal blood flow = 1100–1200 mL/min (~1/5th of cardiac output!)."},
    {"id": "c65_co", "cat": "Biology & NEET Benchmarks", "name": "Stroke Volume, Heart Rate & Cardiac Output", "latex": r"\text{CO} = 70\,\text{mL} \times 72\,\text{min}^{-1} \approx 5040\,\text{mL/min}\;(\approx 5\,\text{L/min})", "copy": "5040 mL/min", "tip": "Athletes have much higher stroke volume & cardiac output."},
    {"id": "c65_po2", "cat": "Biology & NEET Benchmarks", "name": "Partial Pressures of O₂ & CO₂ (NCERT Table)", "latex": r"p\text{O}_2: \text{Atm }159 \to \text{Alv }104 \to \text{Oxy }95 \to \text{Tiss }40\,\text{mmHg}", "copy": "104/40", "tip": "pCO₂: Atm 0.3 → Alv 40 → Oxy 40 → Deoxy/Tissues 45 mmHg."},
    {"id": "c65_dna", "cat": "Biology & NEET Benchmarks", "name": "B-DNA Dimensions & Human Genome Size", "latex": r"\text{Pitch} = 3.4\,\text{nm}\;(10\,\text{bp}), \quad \text{Rise} = 0.34\,\text{nm}, \quad \text{Human }n = 3.3\times 10^9\,\text{bp}\;(\approx 2.2\,\text{m diploid!})", "copy": "3.4 nm", "tip": "E. coli DNA = 4.6×10⁶ bp (~1.36 mm); Φ×174 = 5386 nt; λ phage = 48,502 bp."},
    {"id": "c65_atp", "cat": "Biology & NEET Benchmarks", "name": "Respiration & Photosynthesis Energy Benchmarks", "latex": r"\text{Aerobic: }38\,\text{ATP}, \quad \text{Fermentation: }2\,\text{ATP}, \quad \text{C}_3: 18\,\text{ATP}, \quad \text{C}_4: 30\,\text{ATP}", "copy": "38 ATP", "tip": "1 FADH₂ = 2 ATP, 1 NADH = 3 ATP (NCERT Class 11 Respiration)."},
    {"id": "c65_rmp", "cat": "Biology & NEET Benchmarks", "name": "Neuron Resting & Action Potential", "latex": r"V_{\text{rest}} = -70\,\text{mV}, \quad V_{\text{peak}} \approx +30\text{ to }+45\,\text{mV}, \quad \text{Pump: }3\,\text{Na}^+\text{ out} : 2\,\text{K}^+\text{ in}", "copy": "-70 mV", "tip": "Inside axoplasm is rich in K⁺ & negatively charged proteins; outside is rich in Na⁺."},
    {"id": "c65_sperm", "cat": "Biology & NEET Benchmarks", "name": "Human Ejaculate Sperm Count & Fertility Criteria", "latex": r"200\text{–}300\times 10^6\text{ sperms/ejaculate} \;\;(\ge 60\%\text{ normal shape},\;\ge 40\%\text{ vigorous motility})", "copy": "200-300M", "tip": "Testis temperature is 2–2.5°C LOWER than internal body temp (37°C)."},
    {"id": "c65_cal", "cat": "Biology & NEET Benchmarks", "name": "Calorific Values of Food (Gross vs Physiological)", "latex": r"\text{Carb: }4.1/4.0 \mid \text{Protein: }5.65/4.0 \mid \text{Fat: }9.45/9.0\,\text{kcal/g}", "copy": "4 / 4 / 9", "tip": "Gross (bomb calorimeter) / Physiological (actual body yield)."},
    {"id": "c65_faraday_mol", "cat": "Thermodynamics & chem", "name": "1 Faraday Exact & Avogadro–Boltzmann", "latex": r"1\,\text{F} = N_A e = 96487 \approx 96500\,\text{C mol}^{-1}, \qquad R = N_A k_B", "copy": "96487", "tip": "1 Faraday deposits exactly 1 gram-equivalent of any substance at an electrode!"},
    {"id": "c65_h2o_prop", "cat": "Thermodynamics & chem", "name": "Water Density Max & Surface Tension", "latex": r"\rho_{\max}(\text{H}_2\text{O at }4^\circ\text{C}) = 1000\,\text{kg m}^{-3}, \qquad T_{\text{surf}}(20^\circ\text{C}) = 0.0728\,\text{N m}^{-1}", "copy": "1000", "tip": "Anomalous expansion between 0°C and 4°C lets aquatic life survive under frozen lakes!"},
    {"id": "c65_atm_std", "cat": "Conversions", "name": "Standard Atmospheric Pressure & Bar", "latex": r"1\,\text{atm} = 1.01325 \times 10^5\,\text{Pa} = 1.01325\,\text{bar} = 76\,\text{cm Hg}", "copy": "101325", "tip": "1 bar = 10⁵ Pa exactly; 10.33 m water column = 1 atm."},
    {"id": "c65_ev_kj", "cat": "Conversions", "name": "Electron-Volt per Atom to kJ/mol", "latex": r"1\,\text{eV/atom} = 96.485\,\text{kJ mol}^{-1} = 23.06\,\text{kcal mol}^{-1}", "copy": "96.485", "tip": "Super-fast Chem conversion: H ionisation 13.6 eV × 96.485 = 1312 kJ/mol!"},
    {"id": "c65_amu_mev", "cat": "Atomic and nuclear", "name": "1 Atomic Mass Unit Energy Equivalent", "latex": r"1\,\text{u} = 1.6605\times 10^{-27}\,\text{kg} \equiv 931.5\,\text{MeV}/c^2", "copy": "931.5", "tip": "Electron rest energy m_e c² = 0.511 MeV; Proton rest energy = 938.3 MeV."},
    {"id": "c65_ryd_ev", "cat": "Atomic and nuclear", "name": "Rydberg Constant (Wave Number & Energy)", "latex": r"R_\infty = 1.097\times 10^7\,\text{m}^{-1}, \qquad \frac{1}{R_\infty} = 911.6\,\text{\AA}\;(\text{Lyman limit!})", "copy": "1.097e7", "tip": "1/R ≈ 912 Å makes computing ANY H-spectrum wavelength 5× faster!"},
    {"id": "c65_b_earth", "cat": "Electromagnetism & optics", "name": "Earth's Surface Magnetic Field", "latex": r"B_{\text{Earth}} \approx 3\text{–}5 \times 10^{-5}\,\text{T} \approx 0.3\text{–}0.5\,\text{Gauss}", "copy": "3.5e-5", "tip": "Horizontal component at equator ≈ 0.35 G."},
    {"id": "c65_d_vis", "cat": "Electromagnetism & optics", "name": "Human Eye Near Point & Persistence", "latex": r"D_{\text{near}} = 25\,\text{cm}, \quad \text{Far point} = \infty, \quad \text{Persistence of vision} = \frac{1}{16}\,\text{s}", "copy": "25 cm", "tip": "Persistence of hearing = 1/10 s → minimum echo distance = 17.2 m!"},
    {"id": "c65_visc_air", "cat": "Derived units and dimensions", "name": "Dimensions of Planck h, Angular Momentum & Impulse", "latex": r"[h] = [L] = [\text{ML}^2\text{T}^{-1}], \qquad [\text{Impulse}] = [\text{Momentum}] = [\text{MLT}^{-1}]", "copy": "ML2T-1", "tip": "Frequently paired in NEET Dimension Match-the-Following!"},
    {"id": "c65_d_pot", "cat": "Derived units and dimensions", "name": "Dimensions of Electric Potential V & Field E", "latex": r"[V] = [\text{ML}^2\text{T}^{-3}\text{A}^{-1}], \qquad [E] = [\text{MLT}^{-3}\text{A}^{-1}]", "copy": "ML2T-3A-1", "tip": "Since E = V/d, simply divide [V] by [L]!"},
    {"id": "c65_g_surf", "cat": "Earth and Solar system", "name": "Earth Escape & Orbital Speeds", "latex": r"v_e = 11.2\,\text{km/s}, \qquad v_o = 7.92\,\text{km/s}, \qquad v_e = \sqrt{2}\,v_o", "copy": "11.2", "tip": "Increase orbital speed by 41.4% (√2 − 1) to escape Earth's gravity completely!"},
    {"id": "c65_wien_b", "cat": "Fundamental constants", "name": "Wien's Displacement Constant b", "latex": r"b = 2.898 \times 10^{-3}\,\text{m}\cdot\text{K}", "copy": "2.898e-3", "tip": "Sun surface T ≈ 5800 K ⇒ λ_max ≈ 500 nm (green-yellow visible peak!)."},
    {"id": "c65_stefan_c", "cat": "Fundamental constants", "name": "Stefan–Boltzmann Constant σ", "latex": r"\sigma = 5.67 \times 10^{-8}\,\text{W m}^{-2}\text{K}^{-4}", "copy": "5.67e-8", "tip": "Easy memory trick: consecutive digits 5-6-7-8 → 5.67 × 10⁻⁸!"},
]

V65_EXTRA_NOTES: list[dict[str, Any]] = [
    {
        "id": "note65_bot_bioclass", "subject_id": "botany", "num": 2, "name": "Biological Classification: Monera, Protista, Fungi & Viruses", "high_yield": True, "source": "NCERT",
        "summary": "Whittaker 5-Kingdom table, Archaebacteria, Fungi 4 classes & Viroids/Prions/Lichens.",
        "sections": [
            {
                "title": "Fungi Four Classes Master Table (NCERT)", "high_yield": True,
                "table": {
                    "headers": ["Class", "Mycelium", "Asexual Spores", "Sexual Spores", "NCERT Examples"],
                    "rows": [
                        ["Phycomycetes", "Aseptate, Coenocytic", "Zoospores / Aplanospores (Endo)", "Zygospore", "Mucor, Rhizopus, Albugo"],
                        ["Ascomycetes", "Branched, Septate", "Conidia (Exogenous)", "Ascospores (Endogenous)", "Yeast, Penicillium, Neurospora, Claviceps"],
                        ["Basidiomycetes", "Branched, Septate", "Absent (Fragmentation)", "Basidiospores (Exogenous)", "Agaricus, Ustilago (smut), Puccinia (rust)"],
                        ["Deuteromycetes", "Branched, Septate", "Conidia", "Absent (Imperfecti ★)", "Alternaria, Colletotrichum, Trichoderma"],
                    ],
                },
                "ncert": "Mycoplasma are the SMALLEST living cells, completely LACK a cell wall, and can survive without oxygen!",
            },
        ],
        "qa": [
            {"id": "qa65_bc1", "q": "Why are Archaebacteria able to survive extreme habitats (hot springs, salty marshes, gut of ruminants)?", "a": "Because they have a DIFFERENT cell wall structure (pseudomurein, no peptidoglycan) and branched-chain membrane lipids!"},
            {"id": "qa65_bc2", "q": "Which organism is called the 'Drosophila of the Plant Kingdom'?", "a": "Neurospora (Ascomycetes) — extensively used in biochemical and genetic work."},
        ],
    },
    {
        "id": "note65_bot_plantk", "subject_id": "botany", "num": 3, "name": "Plant Kingdom: Algae, Bryophytes, Pteridophytes & Gymnosperms", "high_yield": True, "source": "NCERT",
        "summary": "Algae pigment/food table, Amphibians of Plant Kingdom, Heterospory & Naked Seeds.",
        "sections": [
            {
                "title": "Algae Three Classes Comparison (NCERT Table 3.1)", "high_yield": True,
                "table": {
                    "headers": ["Class", "Major Pigments", "Stored Food", "Cell Wall", "Flagella"],
                    "rows": [
                        ["Chlorophyceae (Green)", "Chl a, b", "Starch", "Cellulose", "2–8, Equal, Apical"],
                        ["Phaeophyceae (Brown)", "Chl a, c, Fucoxanthin", "Mannitol, Laminarin", "Cellulose + Algin", "2, Unequal, Lateral"],
                        ["Rhodophyceae (Red)", "Chl a, d, Phycoerythrin", "Floridean starch", "Cellulose + Pectin + Polysulphate", "ABSENT ★"],
                    ],
                },
                "trap": "Red algae (Rhodophyceae) NEVER have flagellated/motile stages — neither gametes nor spores!",
            },
        ],
        "qa": [
            {"id": "qa65_pk1", "q": "Name the two heterosporous pteridophytes highlighted in NCERT as precursors to seed habit.", "a": "Selaginella and Salvinia (produce both microspores and megaspores)."},
            {"id": "qa65_pk2", "q": "How do Cycas and Pinus differ in stem branching, roots and monoecy/dioecy?", "a": "Cycas: unbranched stem, coralloid roots (N₂-fixing cyanobacteria), dioecious. Pinus: branched stem, mycorrhizal roots, monoecious."},
        ],
    },
    {
        "id": "note65_bot_morph", "subject_id": "botany", "num": 4, "name": "Morphology of Flowering Plants & Floral Families", "high_yield": True, "source": "NCERT",
        "summary": "Aestivation, placentation, ovary positions, stamen cohesion & NCERT family examples.",
        "sections": [
            {
                "title": "Placentation & Aestivation Direct MCQ Match", "high_yield": True,
                "bullets": [
                    "Placentation: Marginal (Pea), Axile (China rose, Tomato, Lemon), Parietal (Mustard, Argemone — false septum replum!), Free central (Dianthus, Primrose), Basal (Sunflower, Marigold).",
                    "Aestivation: Valvate (Calotropis), Twisted (China rose, Lady's finger, Cotton), Imbricate (Cassia, Gulmohur), Vexillary/Papilionaceous (Pea, Bean).",
                    "Stamen bundles: Monoadelphous (China rose), Diadelphous (Pea), Polyadelphous (Citrus); unequal filament lengths in Salvia & Mustard.",
                    "Drupe fruit (Mango & Coconut): develops from monocarpellary superior ovary, 1-seeded; mesocarp fleshy in Mango, fibrous in Coconut!",
                ],
                "ncert": "Endosperm is ABSENT in mature non-albuminous seeds (Pea, Bean, Gram, Orchid), PRESENT in Castor & Monocots (Maize, Wheat, Coconut)!",
            },
        ],
        "qa": [
            {"id": "qa65_mo1", "q": "In which family is the ovary obliquely placed with swollen placenta and persistent calyx?", "a": "Solanaceae (Potato, Tomato, Brinjal, Chilli, Ashwagandha, Petunia, Tobacco)."},
        ],
    },
    {
        "id": "note65_bot_anat", "subject_id": "botany", "num": 5, "name": "Anatomy of Flowering Plants: Tissues, Roots, Stems & Leaves", "high_yield": True, "source": "NCERT",
        "summary": "Simple/complex tissues, vascular bundle types & Dicot vs Monocot organ anatomy.",
        "sections": [
            {
                "title": "Dicot vs Monocot Organ Comparison (NCERT)", "high_yield": True,
                "table": {
                    "headers": ["Feature", "Dicot Stem", "Monocot Stem", "Dicot Leaf (Dorsiventral)", "Monocot Leaf (Isobilateral)"],
                    "rows": [
                        ["Vascular Bundles", "Ring, Conjoint, Open", "Scattered, Closed ★", "Reticulate venation", "Parallel (similar size)"],
                        ["Hypodermis", "Collenchymatous", "Sclerenchymatous", "—", "Bulliform cells (upper)"],
                        ["Stomata", "—", "—", "More on lower (abaxial)", "Equal on both surfaces"],
                        ["Mesophyll", "—", "—", "Palisade + Spongy", "Undifferentiated ★"],
                    ],
                },
                "trap": "Gymnosperms LACK vessels in xylem and companion cells in phloem (they have albuminous cells & sieve cells instead)!",
            },
        ],
        "qa": [
            {"id": "qa65_an1", "q": "Which dead mechanical tissue provides hardness to fruit walls of nuts and pulp of guava/pear/sapota?", "a": "Sclereids (stone cells — a type of Sclerenchyma with highly thickened lignified walls)."},
        ],
    },
    {
        "id": "note65_bot_cell", "subject_id": "botany", "num": 6, "name": "Cell: The Unit of Life — Organelles & Fluid Mosaic Model", "high_yield": True, "source": "NCERT",
        "summary": "Prokaryotic vs Eukaryotic cells, Endomembrane system, Mitochondria, Plastids & Nucleus.",
        "sections": [
            {
                "title": "Key Organelle Functions & NCERT Facts", "high_yield": True,
                "bullets": [
                    "Fluid Mosaic Model (Singer & Nicolson, 1972): quasi-fluid lipid bilayer allows lateral movement of proteins; human RBC membrane = 52% protein + 40% lipid!",
                    "RER = protein synthesis & secretion; SER = lipid & steroid hormone synthesis.",
                    "Golgi Apparatus (Camillo Golgi, 1898): packaging + principal site of formation of GLYCOPROTEINS and GLYCOLIPIDS!",
                    "Lysosomes: hydrolytic enzymes active at ACIDIC pH (~5); Vacuole membrane = Tonoplast (active transport AGAINST concentration gradient!).",
                    "Mitochondria & Chloroplasts are semi-autonomous (double membrane, circular dsDNA, 70S ribosomes, divide by fission).",
                ],
                "ncert": "Mesosomes in prokaryotes are infoldings of plasma membrane aiding cell wall formation, DNA replication, respiration & secretion!",
            },
        ],
        "qa": [
            {"id": "qa65_cl1", "q": "Name the three types of Leucoplasts and the nutrients they store.", "a": "Amyloplasts (carbohydrates/starch — potato), Elaioplasts (oils & fats), Aleuroplasts (proteins)."},
        ],
    },
    {
        "id": "note65_bot_div", "subject_id": "botany", "num": 7, "name": "Cell Cycle & Cell Division: Mitosis vs Meiosis I & II", "high_yield": True, "source": "NCERT",
        "summary": "Interphase (G1/S/G2/G0), Prophase-I 5 substages & exact DNA/chromosome tracking.",
        "sections": [
            {
                "title": "Prophase-I Five Substages (Direct NEET Order)", "high_yield": True,
                "table": {
                    "headers": ["Substage", "Key Cytological Event", "High-Yield Keyword"],
                    "rows": [
                        ["1. Leptotene", "Chromosomes compact & become visible", "Compaction"],
                        ["2. Zygotene", "Homologous chromosomes pair (Synapsis)", "Synaptonemal complex · Bivalent/Tetrad"],
                        ["3. Pachytene", "Crossing over between NON-sister chromatids", "Recombination nodules · Recombinase ★"],
                        ["4. Diplotene", "Synaptonemal complex dissolves; X-shaped points visible", "Chiasmata (arrested in vertebrate oocytes)"],
                        ["5. Diakinesis", "Terminalisation of chiasmata; nuclear envelope breaks", "Transition to Metaphase I"],
                    ],
                },
                "trap": "In G₀ (Quiescent stage, e.g. heart cells), cells are METABOLICALLY ACTIVE — they simply do NOT proliferate unless called upon!",
            },
        ],
        "qa": [
            {"id": "qa65_dv1", "q": "What happens during Interkinesis between Meiosis I and Meiosis II?", "a": "It is a short resting stage with NO DNA replication! Followed immediately by Prophase II."},
        ],
    },
    {
        "id": "note65_bot_resp", "subject_id": "botany", "num": 9, "name": "Respiration in Plants: Glycolysis, Krebs Cycle & ETS", "high_yield": True, "source": "NCERT",
        "summary": "EMP pathway, Fermentation, Link reaction, TCA cycle enzymes, ETS complexes & RQ.",
        "sections": [
            {
                "title": "Locations & Key Enzymes of Cellular Respiration", "high_yield": True,
                "bullets": [
                    "Glycolysis (EMP pathway — Cytoplasm): 1 Glucose → 2 Pyruvate + 2 Net ATP + 2 NADH (uses 2 ATP at steps 1 & 3, produces 4 ATP!).",
                    "Alcoholic fermentation (Yeast): Pyruvate → Ethanol + CO₂ (yeasts poison themselves to death at ~13% alcohol!).",
                    "Link Reaction (Mitochondrial matrix): Pyruvate + CoA + NAD⁺ → Acetyl CoA + CO₂ + NADH (Pyruvate dehydrogenase, Mg²⁺).",
                    "Krebs / TCA Cycle (Matrix): 1 Acetyl CoA → 3 NADH + 1 FADH₂ + 1 GTP + 2 CO₂; Succinate dehydrogenase (Complex II) is the ONLY Krebs enzyme embedded in the inner membrane!",
                    "Respiration is an AMPHIBOLIC pathway (both catabolic & anabolic — intermediates withdraw to synthesise fats & amino acids).",
                ],
                "ncert": "Number of substrate-level phosphorylation ATPs per glucose in aerobic respiration = 4 net (2 in Glycolysis + 2 GTP in Krebs)!",
            },
        ],
        "qa": [
            {"id": "qa65_rs1", "q": "Which step in Krebs cycle produces GTP (ATP) via substrate-level phosphorylation?", "a": "Conversion of Succinyl-CoA to Succinic acid!"},
        ],
    },
    {
        "id": "note65_bot_pgr", "subject_id": "botany", "num": 10, "name": "Plant Growth & Development: All 5 PGRs Master Chart", "high_yield": True, "source": "NCERT",
        "summary": "Auxins, Gibberellins, Cytokinins, Ethylene & Abscisic Acid (ABA) + Plasticity.",
        "sections": [
            {
                "title": "Five Plant Growth Regulators Comparison (NCERT)", "high_yield": True,
                "table": {
                    "headers": ["PGR", "Chemical Nature", "Key Agricultural / Physiological Uses"],
                    "rows": [
                        ["Auxins (IAA, IBA, NAA, 2,4-D)", "Indole compound", "Rooting in stem cuttings, flowering in pineapple, parthenocarpy in tomatoes, apical dominance, dicot weedicide (2,4-D)"],
                        ["Gibberellins (GA₃)", "Terpene", "Increases grape stalk & sugarcane stem length (+20 tonnes/acre), bolting in beet/cabbage, speeds malting in brewing"],
                        ["Cytokinins (Zeatin, Kinetin)", "Adenine derivative", "Overcomes apical dominance, delays leaf senescence (Richmond-Lang), promotes chloroplast & adventitious shoot growth"],
                        ["Ethylene (Ethephon)", "Gaseous", "Fruit ripening (respiratory climactic), breaks seed/bud dormancy, accelerates abscission, female flowers in cucumber ★"],
                        ["Abscisic Acid (ABA)", "Carotenoid deriv.", "Stress hormone: closes stomata under drought, induces seed dormancy, strictly antagonistic to GAs"],
                    ],
                },
                "ncert": "Heterophylly (Plasticity): Environmental in Buttercup (Ranunculus — aquatic vs terrestrial); Developmental in Cotton, Coriander & Larkspur!",
            },
        ],
        "qa": [
            {"id": "qa65_pg1", "q": "Which PGR is sprayed on juvenile conifers to hasten maturity and induce early seed production?", "a": "Gibberellic acid (GA)!"},
        ],
    },
    {
        "id": "note65_bot_sexrep", "subject_id": "botany", "num": 11, "name": "Sexual Reproduction in Flowering Plants", "high_yield": True, "source": "NCERT",
        "summary": "Anther wall layers, Embryo sac, Pollination mechanisms, Double fertilisation & Apomixis.",
        "sections": [
            {
                "title": "Anther, Ovule & Seed Key Facts (NCERT)", "high_yield": True,
                "bullets": [
                    "Anther 4 wall layers: Epidermis, Endothecium, Middle layers (protection & dehiscence) + Tapetum (innermost, multi-nucleate, nourishes pollen).",
                    "Pollen viability: Rice & Wheat = ~30 minutes; Rosaceae, Leguminosae, Solanaceae = months; Liquid N₂ (−196°C) stores pollen for years.",
                    "Embryo sac: 1 Egg + 2 Synergids (micropylar) + 3 Antipodals (chalazal) + 1 Central cell (2 polar nuclei) = 7 cells, 8 nuclei!",
                    "Cleistogamous flowers (Viola, Oxalis, Commelina): NEVER open → guaranteed autogamy & assured seed-set even without pollinators!",
                    "Apomixis (Asteraceae, Grasses): seed formation WITHOUT fertilisation (preserves hybrid vigour!); Polyembryony in Citrus & Mango (nucellar cells).",
                ],
                "trap": "Apple, Strawberry & Cashew are FALSE FRUITS (Thalamus contributes to fruit); Banana is a natural PARTHENOCARPIC (seedless) fruit!",
            },
        ],
        "qa": [
            {"id": "qa65_sr1", "q": "If a diploid female plant (2n) is crossed with a tetraploid male plant (4n), what is the ploidy of the endosperm?", "a": "4n! Female polar nuclei = n + n = 2n; Male gamete = 2n; PEN = 2n + 2n = 4n!"},
        ],
    },
    {
        "id": "note65_bot_eco", "subject_id": "botany", "num": 16, "name": "Ecology Master: Populations, Ecosystem & Biodiversity", "high_yield": True, "source": "NCERT",
        "summary": "Growth equations, Interactions, Productivity/Pyramids, Species-Area Z & Conservation.",
        "sections": [
            {
                "title": "High-Frequency Ecology NCERT Numbers & Examples", "high_yield": True,
                "bullets": [
                    "Mutualism: Fig–Wasp, Ophrys orchid–Colpa bee (sexual deceit!), Lichens, Mycorrhiza; Commensalism: Orchid on Mango, Barnacles on Whale, Cattle egret & Cattle, Clownfish & Sea anemone.",
                    "Robert May's global species estimate ≈ 7 million (>70% animals; Insects = >70% of all animals = 7 out of every 10 animals!).",
                    "Amazon rainforest ('Lungs of the Planet') alone produces ~20% of Earth's O₂ and harbours >40,000 plants & 1,25,000 invertebrates.",
                    "Alien species invasions: Nile Perch in Lake Victoria (wiped out >200 cichlid fish), Water Hyacinth (Terror of Bengal), Clarias gariepinus (threat to Indian catfishes).",
                    "Earth Summit (Rio de Janeiro, 1992); World Summit on Sustainable Development (Johannesburg, 2002).",
                ],
                "ncert": "3 Biodiversity Hotspots covering India: Western Ghats & Sri Lanka, Indo-Burma, and Himalaya (out of 34 globally)!",
            },
        ],
        "qa": [
            {"id": "qa65_ec1", "q": "Why does an inverted pyramid of biomass occur in an aquatic/sea ecosystem?", "a": "Because phytoplankton have a very short life span and high reproductive turnover, so their standing crop biomass at any instant is smaller than zooplankton!"},
        ],
    },
    {
        "id": "note65_zoo_ak", "subject_id": "zoology", "num": 1, "name": "Animal Kingdom: All Non-Chordate Phyla & Chordata Classes", "high_yield": True, "source": "NCERT",
        "summary": "Complete NCERT phylum comparison table (Symmetry, Coelom, Special Feature & Examples).",
        "sections": [
            {
                "title": "Non-Chordate Phyla Master Table (NCERT Table 4.2)", "high_yield": True,
                "table": {
                    "headers": ["Phylum", "Coelom / Symmetry", "Hallmark Feature", "NCERT Examples"],
                    "rows": [
                        ["Porifera", "Cellular · Asymmetrical", "Water canal system · Choanocytes", "Sycon, Spongilla (freshwater), Euspongia"],
                        ["Cnidaria", "Tissue · Radial · Diplo", "Cnidoblasts · Metagenesis (Obelia)", "Physalia, Adamsia, Aurelia, Pennatula"],
                        ["Ctenophora", "Tissue · Radial · Diplo", "8 Comb plates · Bioluminescence ★", "Pleurobrachia, Ctenoplana"],
                        ["Platyhelminthes", "Acoelomate · Bilateral", "Flame cells (excretion) · Flat body", "Taenia, Fasciola, Planaria (high regen)"],
                        ["Aschelminthes", "Pseudocoelomate ★", "Muscular pharynx · Dioecious", "Ascaris, Wuchereria, Ancylostoma"],
                        ["Annelida", "Coelomate · Metameric", "Nephridia · Closed circulation", "Nereis (parapodia), Pheretima, Hirudinaria"],
                        ["Arthropoda", "Coelomate (Largest!)", "Jointed appendages · Chitin · Malpighian", "Apis, Bombyx, Limulus (living fossil), Locusta"],
                        ["Mollusca", "Coelomate (2nd Largest)", "Mantle · Radula (rasping organ)", "Pila, Pinctada, Sepia, Octopus, Dentalium"],
                        ["Echinodermata", "Coelomate · Adult Radial", "Water vascular system ★ · Spiny skin", "Asterias, Echinus, Antedon, Cucumaria"],
                        ["Hemichordata", "Coelomate · Bilateral", "Proboscis gland · Stomochord (NOT notochord!)", "Balanoglossus, Saccoglossus"],
                    ],
                },
                "trap": "ALL mammals are viviparous EXCEPT Platypus (Ornithorhynchus — oviparous)! Crocodile is the ONLY reptile with a 4-chambered heart!",
            },
        ],
        "qa": [
            {"id": "qa65_ak1", "q": "Name the three Chordate diagnostic features present at least in embryonic stage.", "a": "1. Dorsal hollow nerve cord, 2. Notochord, 3. Paired pharyngeal gill slits (+ post-anal tail & ventral heart)."},
        ],
    },
    {
        "id": "note65_zoo_struct", "subject_id": "zoology", "num": 2, "name": "Structural Organisation in Animals: Tissues & Frog Anatomy", "high_yield": True, "source": "NCERT",
        "summary": "Epithelial, Connective, Muscular & Neural tissues + Complete Frog (Rana tigrina) NCERT notes.",
        "sections": [
            {
                "title": "Connective Tissues & Frog High-Yield Summary", "high_yield": True,
                "bullets": [
                    "Loose CT: Areolar (beneath skin — fibroblasts, macrophages, mast cells) & Adipose (fat storage).",
                    "Dense Regular CT: Tendons (Muscle to Bone) & Ligaments (Bone to Bone); Dense Irregular CT: Skin.",
                    "Specialised CT: Cartilage (Chondrocytes in lacunae, pliable), Bone (Osteocytes, Ca salts + collagen), Blood (NO fibres!).",
                    "Frog (Rana tigrina): Poikilotherm, undergoes aestivation (summer sleep) & hibernation (winter sleep); skin is moist & scaleless (cutaneous respiration in water & hibernation!).",
                    "Male frog has vocal sacs + copulatory (nuptial) pad on FIRST digit of forelimbs; Cloaca receives faecal matter, urine & gametes!",
                ],
                "ncert": "In all connective tissues EXCEPT BLOOD, the cells secrete structural protein fibres called collagen or elastin!",
            },
        ],
        "qa": [
            {"id": "qa65_st1", "q": "What is Bidder's canal in a male frog and where is it located?", "a": "Bidder's canal lies inside the kidney of a male frog; it receives 10–12 vasa efferentia from the testes and opens into the urinogenital duct."},
        ],
    },
    {
        "id": "note65_zoo_loco", "subject_id": "zoology", "num": 6, "name": "Locomotion & Movement: Sliding Filament & 206 Bones", "high_yield": True, "source": "NCERT",
        "summary": "Red vs White muscle fibres, Sarcomere structure, Axial/Appendicular skeleton & Joints.",
        "sections": [
            {
                "title": "Red (Aerobic) vs White (Anaerobic) Muscle Fibres", "high_yield": True,
                "table": {
                    "headers": ["Property", "Red Muscle Fibres", "White Muscle Fibres"],
                    "rows": [
                        ["Myoglobin content", "HIGH (reddish appearance)", "LOW (pale/whitish)"],
                        ["Mitochondria", "PLENTY (aerobic ATP)", "FEW (anaerobic glycolysis)"],
                        ["Sarcoplasmic Reticulum", "Low", "HIGH ★"],
                    ],
                },
                "ncert": "Glenoid cavity (scapula) articulates with Humerus head (shoulder); Acetabulum (coxal bone) articulates with Femur head (hip)!",
            },
        ],
        "qa": [
            {"id": "qa65_lc1", "q": "Which single U-shaped bone lies at the base of the buccal cavity and is included in the skull?", "a": "Hyoid bone (does not articulate directly with any other bone)."},
        ],
    },
    {
        "id": "note65_zoo_neural", "subject_id": "zoology", "num": 7, "name": "Neural Control & Coordination: Impulse, Synapse & Brain", "high_yield": True, "source": "NCERT",
        "summary": "Neuron types, Resting/Action potential, Synaptic transmission & Brain regions.",
        "sections": [
            {
                "title": "Neuron Polarity & Brain Regions (NCERT)", "high_yield": True,
                "bullets": [
                    "Multipolar (1 axon, ≥2 dendrites): Cerebral cortex; Bipolar (1 axon, 1 dendrite): Retina of eye; Unipolar (1 axon only): Embryonic stage!",
                    "Myelin sheath is formed by Schwann cells in PNS (and Oligodendrocytes in CNS); unmyelinated fibres STILL have Schwann cells (just no myelin sheath!).",
                    "Thalamus = major coordinating centre for sensory & motor signalling; Hypothalamus = body temp, urge for eating/drinking, neurosecretory hormones.",
                    "Midbrain dorsal portion has 4 round swellings called Corpora quadrigemina; Cerebral aqueduct passes through midbrain.",
                    "Cranial meninges (outside → inside): Dura mater → Arachnoid → Pia mater (in contact with brain tissue).",
                ],
                "trap": "Unmyelinated nerve fibres in autonomous & somatic neural systems ARE enclosed by Schwann cells — they simply lack a myelin sheath!",
            },
        ],
        "qa": [
            {"id": "qa65_nr1", "q": "What causes rapid depolarisation of the axonal membrane when a threshold stimulus arrives?", "a": "Rapid INFLUX of Na⁺ ions through voltage-gated Na⁺ channels, reversing polarity from −70 mV to +30 mV."},
        ],
    },
    {
        "id": "note65_zoo_endo", "subject_id": "zoology", "num": 8, "name": "Chemical Coordination: All Endocrine Glands & Disorders", "high_yield": True, "source": "NCERT",
        "summary": "Hypothalamus, Pituitary, Thyroid, Parathyroid, Adrenal, Pancreas & GI Hormones.",
        "sections": [
            {
                "title": "Endocrine Glands & Classic NCERT Disorders", "high_yield": True,
                "table": {
                    "headers": ["Gland / Hormone", "Key Function", "Disorder (Excess / Deficiency)"],
                    "rows": [
                        ["Pituitary GH", "Body growth", "Gigantism (child) / Acromegaly (adult) · Pituitary Dwarfism"],
                        ["Posterior Pituitary ADH", "Water reabsorption (DCT/CD)", "Deficiency → Diabetes Insipidus (dilute urine, NO glucose!)"],
                        ["Thyroid (T₃, T₄)", "BMR, RBC formation, CNS dev", "Hyper: Exophthalmic Goitre (Graves') · Hypo: Cretinism / Simple Goitre"],
                        ["Adrenal Cortex (Cortisol/Aldo)", "Stress, anti-inflammatory, Na⁺", "Underproduction → Addison's disease (weakness, fatigue)"],
                        ["Pancreas (β-Insulin / α-Glucagon)", "Blood glucose homeostasis", "Deficiency → Diabetes Mellitus (glycosuria + ketone bodies)"],
                    ],
                },
                "ncert": "GI Tract Hormones: Gastrin (stimulates HCl/pepsinogen), Secretin (water & HCO₃⁻ from exocrine pancreas), CCK (pancreatic enzymes & bile from gall bladder), GIP (inhibits gastric secretion)!",
            },
        ],
        "qa": [
            {"id": "qa65_en1", "q": "Which hormone is secreted by Juxtaglomerular (JG) cells of the kidney to stimulate RBC production?", "a": "Erythropoietin (stimulates erythropoiesis in red bone marrow)."},
        ],
    },
    {
        "id": "note65_zoo_rep", "subject_id": "zoology", "num": 9, "name": "Human Reproduction & Reproductive Health Master", "high_yield": True, "source": "NCERT",
        "summary": "Male/Female tracts, Gametogenesis, Menstrual cycle, Implantation, Parturition & ART.",
        "sections": [
            {
                "title": "Gametogenesis, Fertilisation & ART Highlights", "high_yield": True,
                "bullets": [
                    "Male accessory glands: Paired Seminal vesicles, single Prostate, paired Bulbourethral (Cowper's — lubricates penis); Seminal plasma is rich in FRUCTOSE, Calcium & enzymes.",
                    "Acrosome of sperm is filled with enzymes (hyaluronidase) that dissolve zona pellucida; cortical reaction blocks polyspermy.",
                    "Fertilisation occurs at AMPULLARY region of Fallopian tube; Blastocyst (Trophoblast + Inner cell mass) implants in endometrium (~Day 7).",
                    "Mammary duct order: Alveoli → Mammary tubules → Mammary duct → Mammary ampulla → Lactiferous duct!",
                    "Lactational amenorrhea is effective up to a maximum of 6 months post-parturition only during intense breastfeeding.",
                ],
                "ncert": "Secondary oocyte completes Meiosis II ONLY after entry of sperm into its cytoplasm, producing ootid + 2nd polar body!",
            },
        ],
        "qa": [
            {"id": "qa65_rp1", "q": "Which layer of the blastocyst attaches to the endometrium and which gives rise to the embryo?", "a": "Outer Trophoblast attaches to the endometrium; Inner Cell Mass differentiates into the embryo (contains stem cells)."},
        ],
    },
    {
        "id": "note65_zoo_biotech", "subject_id": "zoology", "num": 12, "name": "Biotechnology Principles & Applications Complete NCERT", "high_yield": True, "source": "NCERT",
        "summary": "Restriction enzymes, pBR322, PCR, Bioreactors, Bt Cotton, RNAi, Insulin & Gene Therapy.",
        "sections": [
            {
                "title": "Core Recombinant DNA Tools (NCERT)", "high_yield": True,
                "bullets": [
                    "First restriction endonuclease discovered: Hind II (cuts specific 6 bp sequence); EcoRI cuts 5'-G↓AATTC-3' producing sticky ends.",
                    "DNA isolation enzymes: Lysozyme (bacteria), Cellulase (plant cells), Chitinase (fungi), RNase & Protease (remove RNA/proteins).",
                    "Competent host methods: Chilled Ca²⁺ + Heat shock (42°C) for bacteria; Micro-injection (animal cells); Biolistics/Gene gun with Gold/Tungsten (plant cells); Disarmed Ti plasmid of Agrobacterium (dicots) & Retroviruses (animals).",
                    "Stirred-tank bioreactor (curved base for better mixing, sparger for O₂ bubbles) handles 100–1000 L cultures; Downstream processing = Separation + Purification.",
                    "Molecular early diagnosis: PCR (very low pathogen conc.), ELISA (antigen–antibody interaction), Autoradiography (radioactive probe fails to hybridise mutated gene!).",
                ],
                "ncert": "Biopiracy example: In 1997 an American company patented Basmati rice (India has 27 documented Basmati varieties out of ~200,000 rice varieties)!",
            },
        ],
        "qa": [
            {"id": "qa65_bt1", "q": "Why doesn't the Bt toxin kill Bacillus thuringiensis itself?", "a": "Because inside the bacterium, Bt toxin exists as an INACTIVE crystalline protoxin; it only becomes active in the alkaline pH of an insect's gut!"},
        ],
    },
    {
        "id": "note65_zoo_evo", "subject_id": "zoology", "num": 14, "name": "Evolution: Origin of Life, Natural Selection & Human Evolution", "high_yield": True, "source": "NCERT",
        "summary": "Miller-Urey, Homologous/Analogous, Industrial Melanism, Hardy-Weinberg & Hominid Fossils.",
        "sections": [
            {
                "title": "3 Types of Natural Selection & Key NCERT Timelines", "high_yield": True,
                "bullets": [
                    "Stabilising selection: more individuals acquire MEAN character value (peak gets higher & narrower).",
                    "Directional selection: peak shifts in ONE direction (e.g. Industrial melanism — dark Biston betularia moths after 1920!).",
                    "Disruptive selection: TWO peaks form at both peripheral ends of the distribution.",
                    "Hugo de Vries (Evening Primrose): Evolution via large, single-step random mutations called SALTATION (vs Darwin's small directional variations).",
                    "Geological landmarks: Big Bang ~20 bya; Earth ~4.5 bya; First life ~4 bya; First cellular life ~2 bya; Dinosaurs extinct ~65 mya; Dryopithecus/Ramapithecus ~15 mya!",
                ],
                "ncert": "Placental Wolf & Tasmanian Wolf (Marsupial) show CONVERGENT evolution across two independent adaptive radiations!",
            },
        ],
        "qa": [
            {"id": "qa65_ev1", "q": "Which early hominid had a brain capacity of 1400 cc, used hides to protect their body and buried their dead?", "a": "Neanderthal man (lived in Near East & Central Asia between 1,00,000 – 40,000 years back)."},
        ],
    },
    {
        "id": "note65_phy_kin_grav", "subject_id": "physics", "num": 3, "name": "Kinematics, Projectiles & Gravitation Master Sheet", "high_yield": True, "source": "NCERT",
        "summary": "Graph slopes/areas, complementary range angles, Kepler's 3 laws & satellite energies.",
        "sections": [
            {
                "title": "High-Yield Projectile & Satellite Comparisons", "high_yield": True,
                "bullets": [
                    "Complementary angles θ and (90° − θ) give the EXACT SAME horizontal range R; H₁/H₂ = tan²θ; T₁/T₂ = tanθ; R = 4√(H₁H₂)!",
                    "At the highest point of a projectile: velocity = u cosθ (minimum, NOT zero!), acceleration = g downward (angle between v and a = 90°).",
                    "Kepler's 2nd Law (equal areas in equal times, dA/dt = L/2m = const) is a direct consequence of conservation of ANGULAR MOMENTUM!",
                    "Satellite energy ratios: K : U : E = +1 : −2 : −1; dropping a satellite to a LOWER orbit INCREASES its orbital speed & KE while decreasing total energy E!",
                ],
                "trap": "At the top of a projectile, kinetic energy is K₀ cos²θ (NOT zero unless thrown vertically at 90°)!",
            },
        ],
        "qa": [
            {"id": "qa65_kg1", "q": "If Earth shrinks to half its radius with mass unchanged, what happens to g and escape velocity?", "a": "g = GM/R² becomes 4× (39.2 m/s²), and escape velocity v_e = √(2GM/R) becomes √2× (~15.8 km/s)!"},
        ],
    },
    {
        "id": "note65_phy_fluids_heat", "subject_id": "physics", "num": 9, "name": "Fluids, Surface Tension, Heat Transfer & Thermodynamics", "high_yield": True, "source": "NCERT",
        "summary": "Bernoulli, Capillarity, Terminal velocity, Calorimetry & PV work curves.",
        "sections": [
            {
                "title": "Critical Fluids & Thermo NCERT Facts", "high_yield": True,
                "bullets": [
                    "Terminal velocity v_t ∝ r²: if 8 identical raindrops merge into 1 big drop (R = 2r), terminal velocity becomes 4×!",
                    "Capillary tube of insufficient length h' < h: water NEVER overflows — the meniscus simply flattens (radius of curvature R increases so h'R' = hR)!",
                    "Adiabatic curve is ALWAYS steeper than Isothermal curve by factor γ: (dP/dV)_adia = γ (dP/dV)_iso!",
                    "For same expansion V₁ → V₂: Work done order is Isobaric > Isothermal > Adiabatic; for same COMPRESSION V₁ → V₂, work magnitude order REVERSES (Adiabatic > Isothermal > Isobaric)!",
                ],
                "ncert": "Angle of contact is ACUTE (<90°) for water-glass (wets, rises in capillary) and OBTUSE (>90°) for mercury-glass (does not wet, depresses in capillary)!",
            },
        ],
        "qa": [
            {"id": "qa65_fh1", "q": "What happens to the surface tension of water when detergent is added or temperature is raised?", "a": "BOTH detergent (surfactant) and rising temperature DECREASE surface tension (drops to zero at critical temperature!)."},
        ],
    },
    {
        "id": "note65_phy_waves_shm", "subject_id": "physics", "num": 13, "name": "Oscillations (SHM), Standing Waves & Organ Pipes", "high_yield": True, "source": "NCERT",
        "summary": "SHM phase/energy shortcuts, Open vs Closed pipes, Beats & Doppler traps.",
        "sections": [
            {
                "title": "SHM & Acoustics Quick Rules (NCERT)", "high_yield": True,
                "bullets": [
                    "In SHM of frequency f: Kinetic Energy and Potential Energy oscillate at frequency 2f (TWICE the displacement frequency!), while Total Energy stays constant!",
                    "Closed organ pipe (1 end closed): ONLY ODD harmonics (1 : 3 : 5), fundamental f₁ = v / 4L; Open pipe: ALL harmonics (1 : 2 : 3), fundamental f₁ = v / 2L (2× higher!).",
                    "Waxing (loading) a tuning fork DECREASES its frequency; filing (thinning) a tuning fork INCREASES its frequency!",
                    "Speed of sound in gas v = √(γRT/M): INDEPENDENT of pressure at constant temperature; increases in humid air (water vapour M=18 < dry air M≈29)!",
                ],
                "trap": "At x = A/√2, Kinetic Energy equals Potential Energy (KE = PE = ½ E_total); at x = A/2, PE = 25% & KE = 75%!",
            },
        ],
        "qa": [
            {"id": "qa65_ws1", "q": "What is the time taken by an SHM particle to go from mean position (x=0) to x = A/2?", "a": "T / 12 (since sin(ωt) = 1/2 ⇒ ωt = π/6 ⇒ t = T/12), while going from A/2 to A takes T / 6 (twice as long!)."},
        ],
    },
    {
        "id": "note65_pc_mole_atom", "subject_id": "physical_chem", "num": 2, "name": "Mole Concept, Atomic Structure & Quantum Numbers Master", "high_yield": True, "source": "NCERT",
        "summary": "Stoichiometry traps, Quantum number rules, Nodes, Photoelectric & Bohr shortcuts.",
        "sections": [
            {
                "title": "Quantum Numbers & Electronic Configuration Exceptions", "high_yield": True,
                "bullets": [
                    "Molarity (M) & Normality (N) DEPEND on temperature (volume changes); Molality (m), Mole fraction (χ) & % w/w are TEMPERATURE-INDEPENDENT ★!",
                    "Allowed quantum numbers: n ≥ 1; l = 0 to (n−1); m_l = −l to +l; m_s = ±1/2. (e.g. 2d and 3f orbitals CANNOT exist!).",
                    "3d-series exceptions: Cr (Z=24) = [Ar] 3d⁵ 4s¹ and Cu (Z=29) = [Ar] 3d¹⁰ 4s¹ (extra stability of half/fully-filled symmetrical subshells + exchange energy!).",
                    "Heisenberg Uncertainty Principle: Δx · Δp ≥ h / 4π — rules out existence of fixed Bohr circular orbits & proves electrons cannot reside inside the nucleus!",
                ],
                "ncert": "Isoelectronic species have identical electron count; Isotones have identical neutron count (A − Z); Isodiaphers have identical (N − Z)!",
            },
        ],
        "qa": [
            {"id": "qa65_ma1", "q": "Why does 4s orbital fill before 3d, yet electrons are removed from 4s BEFORE 3d during ionisation?", "a": "Filling follows (n+l) rule (4s=4 < 3d=5); once occupied, 3d pulls closer to the nucleus leaving 4s as the outermost (highest-n) shell, so 4s ionises first!"},
        ],
    },
]
