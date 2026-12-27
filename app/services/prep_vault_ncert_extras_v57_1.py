# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v57.1 — Full Class 11 & 12 NCERT Chapter Completion Pack.

Guarantees every single one of the 87 Class 11 & 12 NCERT chapters across all 6 subjects
has >= 4 rich, KaTeX-formatted cards (with variables, TRAPs, and TRICKs), plus curated
High-Yield Notes across all 6 subjects and 12 additional classic Named Reactions.
"""
from __future__ import annotations
from typing import Any


def _f(fid: str, title: str, latex: str, sec: str, exp: str, vars_t: str = "", *, key: bool = False, trap: str = "", trick: str = "") -> dict[str, Any]:
    return {
        "id": fid, "title": title, "latex": latex, "section": sec,
        "explanation": exp, "vars": vars_t, "key": key, "trap": trap, "trick": trick,
    }


def _rxn(rid: str, sid: str, ch: str, name: str, latex: str, mech: str, trap: str = "", trick: str = "") -> dict[str, Any]:
    return {"id": rid, "subject_id": sid, "chapter": ch, "name": name, "latex": latex, "mechanism": mech, "trap": trap, "trick": trick}


# Extra KaTeX formula/concept cards keyed by chapter ID
EXTRA_FORMULA_ITEMS: dict[str, list[dict[str, Any]]] = {
    # ═══════════════════ PHYSICS COMPLETION (ALL 28 CH -> 4-6 CARDS EACH) ═══════════════════
    "phy_08": [
        _f("f_p08_4", "Thermal Stress in Clamped Rod", r"\sigma_{\text{th}} = Y\alpha\Delta T, \qquad F = Y A \alpha \Delta T", "Thermal Stress",
           "Independent of rod length L; force depends only on cross-section A, Y, α and ΔT.", "ΔT = temperature change", key=True),
        _f("f_p08_5", "Poisson's Ratio & Moduli Relations", r"\sigma = -\frac{\Delta r / r}{\Delta L / L}, \qquad \frac{9}{Y} = \frac{1}{B} + \frac{3}{\eta}", "Elastic Moduli",
           "Theoretical range −1 ≤ σ ≤ 0.5; practical metals have 0.2 ≤ σ ≤ 0.4; incompressible body has σ = 0.5.", ""),
    ],
    "phy_09": [
        _f("f_p09_4", "Hydrostatic Pressure & Pascal's Law", r"P = P_0 + \rho g h, \qquad \frac{F_1}{A_1} = \frac{F_2}{A_2}", "Fluid Statics",
           "Buoyant force F_B = V_sub ρ_fluid g; apparent weight = W(1 − ρ_fluid/ρ_body).", "Hydraulic lift multiplies force by A₂/A₁", key=True),
        _f("f_p09_5", "Reynolds Number & Surface Energy", r"R_e = \frac{\rho v D}{\eta}, \qquad W = T \cdot \Delta A", "Surface Tension",
           "Laminar flow R_e < 1000, turbulent R_e > 2000; splitting 1 drop of radius R into n droplets absorbs W = 4πR²T(n^(1/3) − 1).",
           trick="Coalescing n drops RELEASES heat energy ΔE = 4πR²T(n^(1/3) − 1)!"),
    ],
    "phy_11": [
        _f("f_p11_4", "Polytropic Process Molar Heat Capacity", r"PV^x = \text{const} \implies C = C_v + \frac{R}{1 - x}", "Processes",
           "Unified shortcut for ANY polytropic process: put x=0 (isobaric → C_p), x=1 (isothermal → ∞), x=γ (adiabatic → 0).", "", key=True),
        _f("f_p11_5", "Adiabatic Bulk Modulus & Slope Ratio", r"B_{\text{iso}} = P, \qquad B_{\text{adia}} = \gamma P, \qquad \frac{\text{Slope}_{\text{adia}}}{\text{Slope}_{\text{iso}}} = \gamma", "Processes",
           "On a P–V diagram, adiabatic curves are always steeper than isothermal curves by factor γ.", ""),
    ],
    "phy_12": [
        _f("f_p12_3", "Pressure & Kinetic Energy of Ideal Gas", r"P = \frac{1}{3}\rho v_{\text{rms}}^2 = \frac{2}{3}\left(\frac{E_{\text{trans}}}{V}\right), \qquad K_{\text{avg}} = \frac{3}{2} k_B T", "KTG",
           "Average translational KE per molecule depends ONLY on absolute temperature T — identical for H₂ and O₂ at the same T!", "", key=True),
        _f("f_p12_4", "Mixture of Non-Reacting Ideal Gases", r"C_{v,\text{mix}} = \frac{n_1 C_{v1} + n_2 C_{v2}}{n_1 + n_2}, \qquad \gamma_{\text{mix}} = \frac{n_1 C_{p1} + n_2 C_{p2}}{n_1 C_{v1} + n_2 C_{v2}}", "Gas Mixtures",
           "Used directly in NEET problems mixing monoatomic (He) and diatomic (O₂) gases.", ""),
    ],
    "phy_13": [
        _f("f_p13_4", "Physical & Torsional Pendulum", r"T_{\text{phys}} = 2\pi\sqrt{\frac{I}{mgd}}, \qquad T_{\text{torsion}} = 2\pi\sqrt{\frac{I}{C}}", "Pendulums",
           "For a uniform rod of length L pivoted at one end: I = ML²/3, d = L/2 ⇒ T = 2π√(2L/3g).", ""),
        _f("f_p13_5", "Damped SHM Amplitude & Energy Decay", r"A(t) = A_0 e^{-bt/(2m)}, \qquad E(t) = E_0 e^{-bt/m}", "Damped SHM",
           "Energy decays TWICE as fast as amplitude (exponent is −bt/m vs −bt/2m).", "b = damping constant"),
    ],
    "phy_14": [
        _f("f_p14_4", "Progressive Wave & Particle Velocity", r"y(x,t) = A\sin(\omega t - kx), \qquad v_p = -v_{\text{wave}}\,\frac{\partial y}{\partial x}, \qquad k = \frac{2\pi}{\lambda}", "Travelling Waves",
           "Max particle velocity v_max = ωA; max particle acceleration a_max = ω²A; wave speed v = ω/k = fλ.", "", key=True),
        _f("f_p14_5", "Sound Intensity Level (Decibel Scale)", r"\beta = 10\log_{10}\!\left(\frac{I}{I_0}\right)\,\text{dB}, \qquad I_0 = 10^{-12}\,\text{W/m}^2", "Sound Intensity",
           "Every 10× increase in intensity adds +10 dB; doubling intensity adds +3 dB.", ""),
    ],
    "phy_15": [
        _f("f_p15_4", "Field of Uniformly Charged Ring & Sphere", r"E_{\text{ring}} = \frac{kQx}{(R^2 + x^2)^{3/2}}, \qquad E_{\text{solid,in}} = \frac{kQr}{R^3} = \frac{\rho r}{3\varepsilon_0}", "Continuous Charge",
           "Ring electric field is maximum at x = ±R/√2; inside a uniformly charged non-conducting sphere E ∝ r.", "", key=True),
        _f("f_p15_5", "Electric Flux Through Cube Faces", r"\Phi_{\text{total}} = \frac{q}{\varepsilon_0}, \quad \Phi_{\text{face (center)}} = \frac{q}{6\varepsilon_0}, \quad \Phi_{\text{corner}} = \frac{q}{8\varepsilon_0}", "Gauss's Law",
           "Charge at a cube corner is shared by 8 cubes (flux = q/8ε₀ total, distributed over 3 opposite faces ⇒ q/24ε₀ each!).",
           trick="Cube corner charge → flux through each adjacent face is ZERO, each of 3 opposite faces is q/(24ε₀)!"),
    ],
    "phy_16": [
        _f("f_p16_4", "Potential of Charged Conducting & Solid Sphere", r"V_{\text{shell,in}} = \frac{kQ}{R}, \qquad V_{\text{solid,in}} = \frac{kQ}{2R^3}(3R^2 - r^2), \qquad V_{\text{center}} = \frac{3}{2}V_{\text{surface}}", "Potential",
           "Potential at the center of a uniformly charged non-conducting sphere is 1.5 times its surface potential!", "", key=True),
        _f("f_p16_5", "Series & Parallel Capacitors + Spherical", r"\frac{1}{C_s} = \sum \frac{1}{C_i}, \qquad C_p = \sum C_i, \qquad C_{\text{sphere}} = 4\pi\varepsilon_0 R", "Capacitors",
           "Capacitance of Earth (R = 6400 km) is only ~711 μF! Cylindrical: C = 2πε₀L / ln(b/a).", ""),
    ],
    "phy_17": [
        _f("f_p17_4", "Electric Power & Bulb Brightness", r"P = VI = I^2 R = \frac{V^2}{R}, \qquad R_{\text{rated}} = \frac{V_{\text{rated}}^2}{P_{\text{rated}}}", "Power & Heating",
           "In SERIES (same I), lower-wattage bulb has higher R and glows BRIGHTER; in PARALLEL (same V), higher-wattage bulb glows brighter!", "", key=True,
           trap="Series bulbs: P_eq = (P₁P₂)/(P₁+P₂); Parallel bulbs: P_eq = P₁ + P₂!"),
        _f("f_p17_5", "Meter Bridge & Potentiometer", r"R = S\left(\frac{l}{100 - l}\right), \qquad \frac{E_1}{E_2} = \frac{l_1}{l_2}, \qquad r = R\left(\frac{l_1 - l_2}{l_2}\right)", "Instruments",
           "Potentiometer is an ideal voltmeter because it draws ZERO current from the cell at null deflection.", ""),
    ],
    "phy_18": [
        _f("f_p18_4", "Ampere's Circuital Law & Toroid", r"\oint \vec{B}\cdot d\vec{l} = \mu_0 I_{\text{enc}}, \qquad B_{\text{toroid}} = \frac{\mu_0 N I}{2\pi r}", "Ampere's Law",
           "Inside a solid wire of radius R carrying uniform current I: B_in = μ₀Ir/(2πR²) ∝ r; outside B ∝ 1/r.", ""),
        _f("f_p18_5", "Torque on Current Loop & Moving Coil Galvanometer", r"\vec{\tau} = N I (\vec{A} \times \vec{B}), \qquad I = \left(\frac{C}{NAB}\right)\theta", "Torque & MCG",
           "Current sensitivity S_I = NAB/C; Voltage sensitivity S_V = NAB/(CR). Radial magnetic field keeps sinθ = 1 always.", ""),
    ],
    "phy_19": [
        _f("f_p19_3", "Axial & Equatorial Field of Bar Magnet", r"B_{\text{axial}} = \frac{\mu_0}{4\pi}\frac{2M}{r^3}, \qquad B_{\text{eq}} = \frac{\mu_0}{4\pi}\frac{M}{r^3}", "Bar Magnet",
           "Exact magnetic analogue of electric dipole; cutting bar magnet longitudinally halves M, transversely halves M too!", "", key=True),
        _f("f_p19_4", "Magnetic Flux Density, H & Magnetisation I", r"\vec{B} = \mu_0(\vec{H} + \vec{I}) = \mu_0(1 + \chi)\vec{H}, \qquad \oint \vec{B}\cdot d\vec{A} = 0", "Gauss Law in Magnetism",
           "Isolated magnetic monopoles do not exist ⇒ net magnetic flux through ANY closed surface is strictly ZERO!", ""),
    ],
    "phy_20": [
        _f("f_p20_4", "AC Generator Peak EMF & RL Growth", r"\varepsilon = NBA\omega\sin(\omega t), \qquad I(t) = I_0(1 - e^{-t/\tau}), \qquad \tau = \frac{L}{R}", "Generator & RL",
           "Time constant τ = L/R; inductor behaves as OPEN circuit at t = 0 and SHORT circuit at t = ∞ (steady DC).", "", key=True),
        _f("f_p20_5", "Inductors in Series & Parallel", r"L_s = L_1 + L_2 \pm 2M, \qquad \frac{1}{L_p} = \frac{1}{L_1} + \frac{1}{L_2}\;\;(\text{zero coupling})", "Inductance",
           "Eddy currents cause heating in bulk conductors — minimized by using laminated soft-iron cores.", ""),
    ],
    "phy_21": [
        _f("f_p21_4", "Mean (Average) Value of Half-Cycle AC & Bandwidth", r"I_{\text{avg,half}} = \frac{2I_0}{\pi} \approx 0.637\,I_0, \qquad \Delta\omega = \frac{R}{L}, \qquad Q = \frac{\omega_0}{\Delta\omega}", "AC Parameters",
           "Full-cycle average of sinusoidal AC is ZERO; form factor = I_rms / I_avg = 1.11.", ""),
        _f("f_p21_5", "LC Oscillations Frequency & Energy Conservation", r"\omega = \frac{1}{\sqrt{LC}}, \qquad \frac{q^2}{2C} + \frac{1}{2}LI^2 = \frac{q_0^2}{2C} = \frac{1}{2}LI_0^2", "LC Circuit",
           "Maximum current I₀ = q₀ ω = q₀ / √(LC); electrical energy in C oscillates cleanly into magnetic energy in L.", ""),
    ],
    "phy_22": [
        _f("f_p22_3", "Poynting Vector & RMS Intensity", r"I = \frac{1}{2}\varepsilon_0 c E_0^2 = \varepsilon_0 c E_{\text{rms}}^2 = \frac{E_{\text{rms}} B_{\text{rms}}}{\mu_0}", "Energy Flux",
           "Direction of EM wave propagation is ALWAYS along E × B.", "", key=True),
        _f("f_p22_4", "EM Wave Speed in Dielectric Medium", r"v = \frac{1}{\sqrt{\mu\varepsilon}} = \frac{c}{\sqrt{\mu_r \varepsilon_r}}, \qquad n = \sqrt{\mu_r \varepsilon_r}", "Medium Propagation",
           "Frequency f remains invariant across media; wavelength λ' = λ / n.", ""),
    ],
    "phy_23": [
        _f("f_p23_4", "Refraction at Spherical Surface & Silvered Lens", r"\frac{\mu_2}{v} - \frac{\mu_1}{u} = \frac{\mu_2 - \mu_1}{R}, \qquad \frac{1}{F_{\text{eq}}} = \frac{1}{f_m} - \frac{2}{f_l}", "Spherical Refraction",
           "Silvered lens acts as a mirror with equivalent power P_eq = 2P_lens + P_mirror.", "", key=True),
        _f("f_p23_5", "Lenses Separated by Distance d & Displacement Method", r"\frac{1}{F} = \frac{1}{f_1} + \frac{1}{f_2} - \frac{d}{f_1 f_2}, \qquad f = \frac{D^2 - x^2}{4D}", "Lens Combinations",
           "In Newton's / Displacement method, object height h = √(h₁ h₂); minimum screen distance D_min = 4f.", ""),
    ],
    "phy_24": [
        _f("f_p24_4", "Thin Slab Shift in YDSE", r"\Delta x = (\mu - 1)t, \qquad \text{Fringe Shift } \Delta y = \frac{D}{d}(\mu - 1)t = \frac{\beta}{\lambda}(\mu - 1)t", "Interference",
           "Central fringe shifts TOWARDS the slit covered by the thin transparent slab of thickness t.", "", key=True),
        _f("f_p24_5", "Fresnel Distance & Limit of Resolution", r"z_F = \frac{a^2}{\lambda}, \qquad \text{RP}_{\text{micro}} = \frac{2\mu\sin\theta}{\lambda}, \qquad \text{RP}_{\text{tele}} = \frac{D}{1.22\lambda}", "Diffraction",
           "Ray optics is valid up to Fresnel distance z_F; beyond z_F diffraction dominates.", ""),
    ],
    "phy_25": [
        _f("f_p25_3", "Photon Momentum, Flux & Radiation Force", r"p = \frac{h}{\lambda} = \frac{E}{c}, \qquad N_{\text{photons/s}} = \frac{P\lambda}{hc}", "Photons",
           "Photon rest mass is ZERO; force on perfectly absorbing surface = P/c, perfectly reflecting = 2P/c.", "", key=True),
        _f("f_p25_4", "de Broglie Ratios for p, d, α Particles", r"\lambda = \frac{h}{\sqrt{2mqV}} \implies \lambda_p : \lambda_d : \lambda_\alpha = 1 : \frac{1}{\sqrt{2}} : \frac{1}{2\sqrt{2}}", "Matter Waves",
           "For same accelerating potential V, α-particle (m=4m_p, q=2e) has λ_α = λ_p / (2√2) ≈ 0.354 λ_p!",
           trick="Same KE → λ ∝ 1/√m; Same accelerating voltage V → λ ∝ 1/√(mq)!"),
    ],
    "phy_26": [
        _f("f_p26_3", "Distance of Closest Approach (Rutherford)", r"r_0 = \frac{1}{4\pi\varepsilon_0}\frac{(Ze)(2e)}{K_\alpha}", "Scattering",
           "Impact parameter b = (Ze² cot(θ/2)) / (4πε₀ K); head-on collision has b = 0 and θ = 180°.", "", key=True),
        _f("f_p26_4", "Bohr Orbital Current & Magnetic Moment", r"I = \frac{ev}{2\pi r} \propto \frac{Z^2}{n^3}, \qquad M = I\pi r^2 = \frac{nh e}{4\pi m} = n\mu_B", "Bohr Model",
           "Magnetic field at center of H-nucleus due to orbiting electron scales as Z³/n⁵!", ""),
    ],
    "phy_27": [
        _f("f_p27_3", "Q-Value of Nuclear Reactions", r"Q = (\Delta m)c^2 = (m_{\text{reactants}} - m_{\text{products}})c^2 = \text{BE}_{\text{products}} - \text{BE}_{\text{reactants}}", "Nuclear Energy",
           "Exothermic when Q > 0 (total BE of products > reactants; mass decreases).", "", key=True),
        _f("f_p27_4", "Alpha, Beta & Gamma Decay Shifts", r"\alpha:\;(Z-2, A-4), \qquad \beta^-:\;(Z+1, A), \qquad \beta^+:\;(Z-1, A), \qquad \gamma:\;(Z, A)", "Radioactivity",
           "β⁻ emits antineutrino (ν̄); β⁺ emits neutrino (ν); continuous β-spectrum proved existence of neutrino!", ""),
    ],
    "phy_28": [
        _f("f_p28_3", "LED, Photodiode & Solar Cell Biases", r"\text{LED: Forward Bias} \;\;|\;\; \text{Photodiode: Reverse Bias} \;\;|\;\; \text{Solar Cell: Zero External Bias}", "Optoelectronic Diodes",
           "Zener diode is heavily doped to have a sharp breakdown voltage in reverse bias.", "", key=True),
        _f("f_p28_4", "Depletion Width & Barrier Potential", r"V_b(\text{Si}) \approx 0.7\,\text{V}, \qquad V_b(\text{Ge}) \approx 0.3\,\text{V}, \qquad W_{\text{dep}} \propto \frac{1}{\sqrt{\text{Doping}}}", "p-n Junction",
           "Forward bias narrows depletion region; reverse bias widens depletion region and increases barrier height.", ""),
    ],

    # ═══════════════════ PHYSICAL CHEMISTRY COMPLETION (ALL 10 CH -> 4-5 CARDS) ═══════════════════
    "pc_01": [
        _f("f_pc01_3", "Limiting Reagent & Percentage Yield", r"\%\text{Yield} = \frac{\text{Actual Yield}}{\text{Theoretical Yield}} \times 100, \qquad \%\text{Purity} = \frac{\text{Pure Mass}}{\text{Sample Mass}} \times 100", "Stoichiometry",
           "Divide given moles by stoichiometric coefficient — the smallest quotient identifies the Limiting Reagent!", "", key=True),
        _f("f_pc01_4", "Parts Per Million (ppm) & Mole Fraction", r"\text{ppm} = \frac{w_{\text{solute}}}{w_{\text{solution}}} \times 10^6, \qquad \chi_A + \chi_B = 1", "Concentration",
           "Molality m = (1000 χ_solute) / (χ_solvent · M_solvent).", ""),
    ],
    "pc_02": [
        _f("f_pc02_3", "Orbital Angular Momentum & Spin Magnetic Moment", r"L = \sqrt{l(l+1)}\,\frac{h}{2\pi}, \qquad \mu_s = \sqrt{n(n+2)}\,\text{BM}", "Quantum Numbers",
           "For s-orbital (l=0), orbital angular momentum L = 0; p (l=1) → √2 ħ; d (l=2) → √6 ħ.", "", key=True),
        _f("f_pc02_4", "Photoelectric & de Broglie Summary", r"h\nu = h\nu_0 + \frac{1}{2}mv^2, \qquad \lambda = \frac{h}{mv} = \frac{h}{\sqrt{2mK}}", "Dual Nature",
           "Number of Bohr waves in n-th orbit = 2πr_n / λ = n (exact integer).", ""),
    ],
    "pc_03": [
        _f("f_pc03_3", "Critical Constants (van der Waals)", r"V_c = 3b, \qquad P_c = \frac{a}{27b^2}, \qquad T_c = \frac{8a}{27Rb}, \qquad Z_c = \frac{3}{8} = 0.375", "Liquefaction",
           "Boyle temperature T_B = a/(Rb); Inversion temperature T_i = 2a/(Rb) = 2 T_B.", "", key=True),
        _f("f_pc03_4", "Molecular Speeds & Maxwell Distribution", r"v_{\text{rms}} = \sqrt{\frac{3RT}{M}}, \qquad v_{\text{avg}} = \sqrt{\frac{8RT}{\pi M}}, \qquad v_{\text{mp}} = \sqrt{\frac{2RT}{M}}", "Kinetic Theory",
           "Raising temperature flattens the Maxwell curve and shifts the peak to higher speeds.", ""),
    ],
    "pc_04": [
        _f("f_pc04_3", "Hess's Law & Bond Enthalpy Formula", r"\Delta H_{\text{rxn}}^\circ = \sum \Delta_f H^\circ_{\text{products}} - \sum \Delta_f H^\circ_{\text{reactants}} = \sum \text{BE}_{\text{reactants}} - \sum \text{BE}_{\text{products}}", "Thermochemistry",
           "Notice the opposite order: Formation enthalpies are (Products − Reactants), Bond energies are (Reactants − Products)!", "", key=True,
           trap="Standard enthalpy of formation Δ_f H° of elements in reference state (O₂, Graphite, S₈ rhombic) is ZERO!"),
        _f("f_pc04_4", "Entropy Changes (Phase & Ideal Gas)", r"\Delta S_{\text{phase}} = \frac{\Delta H_{\text{phase}}}{T}, \qquad \Delta S_{\text{gas}} = n C_v \ln\frac{T_2}{T_1} + nR\ln\frac{V_2}{V_1}", "Entropy",
           "Trouton's rule: ΔS_vap ≈ 88 J/(mol·K) for non-associated liquids; ΔS_universe > 0 for every spontaneous process.", ""),
    ],
    "pc_05": [
        _f("f_pc05_3", "Manipulating Equilibrium Constant K", r"K_{\text{rev}} = \frac{1}{K}, \qquad K_{n\times} = K^n, \qquad K_{\text{net}} = K_1 \times K_2", "K Properties",
           "Adding two reactions MULTIPLIES their K values; multiplying a reaction by n RAISES K to the power n!", "", key=True),
        _f("f_pc05_4", "van't Hoff Temperature Equation & Le Chatelier", r"\log\frac{K_2}{K_1} = \frac{\Delta H^\circ}{2.303\,R}\left(\frac{1}{T_1} - \frac{1}{T_2}\right)", "Temperature Effect",
           "Endothermic (ΔH > 0) → K increases with T; Exothermic (ΔH < 0) → K decreases with T. Inert gas at constant V has ZERO effect!", ""),
    ],
    "pc_06": [
        _f("f_pc06_4", "Salt Hydrolysis pH Formulas (25°C)", r"\text{WA+SB: }\text{pH}=7+\frac{1}{2}(\text{p}K_a+\log C) \;\;|\;\; \text{SA+WB: }\text{pH}=7-\frac{1}{2}(\text{p}K_b+\log C)", "Hydrolysis",
           "For WA + WB salt (e.g. CH₃COONH₄): pH = 7 + ½(pK_a − pK_b) — INDEPENDENT of concentration C!", "", key=True),
        _f("f_pc06_5", "Common Ion Effect on Solubility", r"s' = \frac{K_{sp}}{[\text{Common Ion}]^y}", "Solubility",
           "Adding a strong electrolyte with a common ion drastically suppresses solubility of a sparingly soluble salt while K_sp stays constant.", ""),
    ],
    "pc_07": [
        _f("f_pc07_2", "Oxidation Number Special Cases (NCERT)", r"\text{CrO}_5:\,+6\;(\text{2 peroxo}), \quad \text{H}_2\text{SO}_5:\,+6, \quad \text{S}_4\text{O}_6^{2-}:\,0,+5\;(\text{avg }2.5), \quad \text{C}_3\text{O}_2:\,0,+2", "Oxidation State",
           "Whenever calculated oxidation state exceeds group number, peroxide (–O–O–, O = −1) linkages are present!", "", key=True),
        _f("f_pc07_3", "Redox Titration & Law of Equivalence", r"N_1 V_1 = N_2 V_2 \implies n_1 M_1 V_1 = n_2 M_2 V_2", "Volumetric Analysis",
           "1 mol KMnO₄ (n=5) oxidises 5 mol Fe²⁺ (n=1), 2.5 mol C₂O₄²⁻ (n=2), or 2.5 mol H₂O₂ (n=2) in acidic medium.", ""),
        _f("f_pc07_4", "Disproportionation & Comproportionation", r"\text{Cl}_2 + 2\,\text{OH}^- \longrightarrow \text{Cl}^- + \text{ClO}^- + \text{H}_2\text{O}", "Types of Redox",
           "Fluorine NEVER shows disproportionation because it cannot exhibit any positive oxidation state!", "", trap="F₂ only takes 0 and −1 oxidation states!"),
    ],
    "pc_08": [
        _f("f_pc08_3", "Ebullioscopic & Cryoscopic Constants", r"K_b = \frac{R M_1 T_b^2}{1000\,\Delta_{\text{vap}}H}, \qquad K_f = \frac{R M_1 T_f^2}{1000\,\Delta_{\text{fus}}H}", "Colligative",
           "K_b and K_f depend ONLY on the SOLVENT, never on the solute! For water: K_b = 0.52, K_f = 1.86 K·kg/mol.", "", key=True),
        _f("f_pc08_4", "Abnormal Molar Mass & van't Hoff Factor", r"i = \frac{\text{Normal Molar Mass}}{\text{Observed (Abnormal) Molar Mass}} = \frac{\text{Obs. Colligative}}{\text{Calc. Colligative}}", "Abnormal Mass",
           "Dissociation (NaCl) → i > 1 (M_obs < M_normal); Association (Benzoic acid in benzene dimer) → i < 1 (M_obs > M_normal).", ""),
    ],
    "pc_09": [
        _f("f_pc09_3", "Faraday's First & Second Laws of Electrolysis", r"w = Z I t = \frac{M \cdot I \cdot t}{n \cdot 96500}, \qquad \frac{w_1}{w_2} = \frac{E_1}{E_2}", "Electrolysis",
           "1 Faraday (96500 C) deposits exactly 1 gram-equivalent of ANY substance at an electrode.", "", key=True),
        _f("f_pc09_4", "Concentration Cell & Lead Storage Battery", r"E_{\text{conc}} = \frac{0.0591}{n}\log\frac{C_2}{C_1}\;\;(E^\circ = 0), \qquad \text{Pb} + \text{PbO}_2 + 2\text{H}_2\text{SO}_4 \rightleftharpoons 2\text{PbSO}_4 + 2\text{H}_2\text{O}", "Cells & Batteries",
           "In H₂–O₂ fuel cell (Apollo spacecraft), efficiency ≈ 70% vs ~40% for thermal plants.", ""),
    ],
    "pc_10": [
        _f("f_pc10_3", "Units of Rate Constant k (n-th Order)", r"\text{Units of } k = (\text{mol L}^{-1})^{1-n}\,\text{s}^{-1}", "Order of Reaction",
           "0th order: mol L⁻¹ s⁻¹; 1st order: s⁻¹; 2nd order: L mol⁻¹ s⁻¹. Order can be zero/fractional; Molecularity is strictly positive integer (1, 2, 3).", "", key=True),
        _f("f_pc10_4", "Collision Theory & Temperature Coefficient", r"k = P Z_{AB}\,e^{-E_a/RT}, \qquad \mu = \frac{k_{T+10}}{k_T} \approx 2\text{ to }3", "Collision Theory",
           "Every 10°C rise in temperature roughly doubles or triples the reaction rate because the fraction of molecules with E ≥ E_a doubles!", ""),
    ],

    # ═══════════════════ INORGANIC CHEMISTRY COMPLETION (ALL 8 CH -> 4-5 CARDS) ═══════════════════
    "ic_01": [
        _f("f_ic01_3", "Electronegativity Scales (Pauling & Mulliken)", r"\chi_{\text{Pauling}} = \frac{\chi_{\text{Mulliken}}}{2.8} = \frac{\text{IE} + \text{EA}}{5.6}\;\;(\text{in eV})", "Electronegativity",
           "Order: F (4.0) > O (3.5) > N ≈ Cl (3.0) > Br (2.8) > C ≈ I ≈ S (2.5) > H (2.1).", "", key=True),
        _f("f_ic01_4", "Diagonal Relationship & IUPAC Z > 100 Naming", r"\text{Li}\leftrightarrow\text{Mg}, \quad \text{Be}\leftrightarrow\text{Al}, \quad \text{B}\leftrightarrow\text{Si}", "Periodicity",
           "Diagonal pairs share nearly identical ionic potential (charge/radius ratio). Z=101: Unnilunium (Unu), Z=118: Ununoctium (Uuo).", ""),
    ],
    "ic_02": [
        _f("f_ic02_4", "Dipole Moment & VSEPR Key Geometries", r"\mu = q \times d\;\;(1\,\text{D} = 3.335\times 10^{-30}\,\text{C}\cdot\text{m}), \qquad \mu(\text{NH}_3) > \mu(\text{NF}_3)", "Molecular Shape",
           "Zero dipole symmetric shapes: CO₂, BF₃, CH₄, PCl₅, SF₆, XeF₂, XeF₄; T-shaped: ClF₃ (sp³d, 2 LP); See-saw: SF₄ (sp³d, 1 LP).", "", key=True,
           trap="NH₃ has higher dipole moment than NF₃ because lone-pair & N–H bond dipoles reinforce in NH₃ but oppose in NF₃!"),
    ],
    "ic_03": [
        _f("f_ic03_2", "Isotopes of Hydrogen & Ortho/Para H₂", r"^1\text{H (Protium)} \mid {}^2\text{H (Deuterium)} \mid {}^3\text{H (Tritium, }\beta^-\text{ emitter, }T_{1/2}=12.33\,\text{y)}", "Isotopes",
           "At room temp, H₂ is 75% Ortho (parallel nuclear spins) + 25% Para (antiparallel spins); at 0 K it is 100% Para.", "", key=True),
        _f("f_ic03_3", "Temporary vs Permanent Hardness of Water", r"\text{Temp: Ca/Mg(HCO}_3)_2 \;\;|\;\; \text{Perm: Ca/MgCl}_2,\;\text{SO}_4", "Water Hardness",
           "Temporary removed by Boiling or Clark's method (Ca(OH)₂); Permanent removed by Washing soda, Calgon (Na₆P₆O₁₈), or Ion-exchange resins.", ""),
        _f("f_ic03_4", "Types of Hydrides", r"\text{Ionic (s-block)} \mid \text{Covalent (p-block: e}^-\text{-def / precise / rich)} \mid \text{Metallic (d/f-block)}", "Hydrides",
           "Groups 7, 8, 9 do NOT form hydrides — known as the HYDRIDE GAP (except Cr in Group 6 forms CrH)!", ""),
    ],
    "ic_04": [
        _f("f_ic04_2", "Alkali Metals in Liquid Ammonia", r"\text{M} + (x+y)\text{NH}_3 \longrightarrow [\text{M(NH}_3)_x]^+ + [e(\text{NH}_3)_y]^-", "s-Block",
           "Dilute solution is deep BLUE, paramagnetic & conducting due to ammoniated electrons; concentrated (>3 M) turns BRONZE & diamagnetic!", "", key=True),
        _f("f_ic04_3", "Solubility & Basicity Trends in Group 2", r"\text{OH}^-\text{ Sol: }\text{Be}<\text{Mg}<\text{Ca}<\text{Sr}<\text{Ba} \;\;|\;\; \text{SO}_4^{2-}\text{ Sol: }\text{Be}>\text{Mg}>\text{Ca}>\text{Sr}>\text{Ba}", "Group 2",
           "Small anion (OH⁻, F⁻): lattice energy drops faster → solubility INCREASES down group. Large anion (SO₄²⁻, CO₃²⁻): hydration drops faster → DECREASES!", "", key=True),
        _f("f_ic04_4", "Important Commercial s-Block Compounds", r"\text{Plaster of Paris: }\text{CaSO}_4\cdot\tfrac{1}{2}\text{H}_2\text{O} \;\;|\;\; \text{Gypsum: }\text{CaSO}_4\cdot 2\text{H}_2\text{O} \;\;|\;\; \text{Bleaching: }\text{Ca(OCl)}_2", "Compounds",
           "Portland cement essential oxides: CaO (50–60%), SiO₂ (20–25%), Al₂O₃ (5–10%); Gypsum slows setting time of cement.", ""),
    ],
    "ic_05": [
        _f("f_ic05_4", "Oxoacids of Phosphorus & Sulphur (Basicity)", r"\text{H}_3\text{PO}_2\;(\text{1, monobasic}), \quad \text{H}_3\text{PO}_3\;(\text{2, dibasic}), \quad \text{H}_3\text{PO}_4\;(\text{3, tribasic})", "Oxoacids",
           "Only H atoms bonded to O (–OH) are ionisable! P–H bonds give strong reducing character (H₃PO₂ has two P–H bonds!).", "", key=True,
           trap="Marshall's acid (H₂S₂O₈) & Caro's acid (H₂SO₅) contain –O–O– peroxo bonds; Oleum (H₂S₂O₇) has an S–O–S bond!"),
    ],
    "ic_06": [
        _f("f_ic06_3", "KMnO₄ & K₂Cr₂O₇ Oxidising Reactions (NCERT)", r"\text{Cr}_2\text{O}_7^{2-}\text{ (Orange)} \xrightleftharpoons[\text{H}^+]{\text{OH}^-} 2\,\text{CrO}_4^{2-}\text{ (Yellow)}", "d-Block Oxo-Anions",
           "KMnO₄ (purple, Mn +7, d⁰) gets colour from Ligand-to-Metal Charge Transfer (LMCT), NOT d–d transition!", "", key=True),
        _f("f_ic06_4", "Actinoids vs Lanthanoids", r"\text{Ln: mostly }+3\text{ (Pm radioactive)} \;\;|\;\; \text{An: }+3\text{ to }+7\text{ (ALL radioactive, wider contraction)}", "f-Block",
           "5f orbitals are more extended and less shielded than 4f orbitals → greater actinoid contraction and higher tendency for complex formation.", ""),
    ],
    "ic_07": [
        _f("f_ic07_3", "Isomerism in Coordination Compounds", r"\text{[Ma}_4\text{b}_2\text{]: 2 GI (cis/trans)} \;\;|\;\; \text{[Ma}_3\text{b}_3\text{]: fac / mer} \;\;|\;\; \text{[M(AA)}_3\text{]: Optical (d/l)}", "Isomerism",
           "Square planar [Mabcd] gives 3 geometrical isomers; [M(en)₂Cl₂]⁺ shows BOTH geometrical and optical (cis is optically active, trans is inactive)!", "", key=True),
        _f("f_ic07_4", "Metal Carbonyls & Synergic Bonding", r"\text{M} \xleftarrow{\sigma} \text{CO} \quad + \quad \text{M} \xrightarrow{\pi^*} \text{CO}\;\;(\text{Back Bonding})", "Organometallics",
           "π back-bonding strengthens the M–C bond and weakens/lengthens the C–O bond; Fe(CO)₅ (trigonal bipyramidal), Cr(CO)₆ (octahedral).", ""),
    ],
    "ic_08": [
        _f("f_ic08_2", "Anion Confirmatory Tests (NCERT Practical)", r"\text{Dil. H}_2\text{SO}_4:\;\text{CO}_3^{2-},\text{S}^{2-},\text{SO}_3^{2-},\text{NO}_2^- \;\;|\;\; \text{Conc. H}_2\text{SO}_4:\;\text{Cl}^-,\text{Br}^-,\text{I}^-,\text{NO}_3^-,\text{C}_2\text{O}_4^{2-}", "Anions",
           "AgNO₃ test: AgCl (white, soluble in NH₄OH), AgBr (pale yellow, sparingly soluble), AgI (yellow, insoluble in NH₄OH).", "", key=True),
        _f("f_ic08_3", "Cation Colours & Flame Tests", r"\text{Cu}^{2+}\text{ (Blue)}, \quad \text{Fe}^{2+}\text{ (Green)}, \quad \text{Fe}^{3+}\text{ (Yellow/Brown)}, \quad \text{Ni}^{2+}\text{ (Apple Green)}", "Cations",
           "Nessler's reagent (K₂[HgI₄] + KOH) gives brown precipitate with NH₄⁺; Prussian blue Fe₄[Fe(CN)₆]₃ confirms Fe³⁺ / Lassaigne Nitrogen!", ""),
        _f("f_ic08_4", "Solubility Product Principle in Group Precipitation", r"Q_{ip} > K_{sp} \implies \text{Precipitation}", "Theory",
           "Group II uses HCl + H₂S (common H⁺ ion suppresses S²⁻ so only low-K_sp sulphides like CuS, PbS precipitate); Group IV uses NH₄OH + H₂S (high S²⁻ precipitates ZnS, NiS, CoS, MnS).", ""),
    ],

    # ═══════════════════ ORGANIC CHEMISTRY COMPLETION (ALL 9 CH -> 4 CARDS) ═══════════════════
    "oc_01": [
        _f("f_oc01_4", "Electronic Effects Priority & Directive Influence", r"\text{Resonance (M)} > \text{Hyperconjugation (H)} > \text{Inductive (I)}", "Electronic Effects",
           "Halogens (–F, –Cl, –Br, –I) are the ONLY exception: DEACTIVATING (−I > +M) yet ORTHO/PARA directing!", "", key=True,
           trap="Halogens deactivate the benzene ring towards EAS yet still direct incoming electrophiles to ortho/para!"),
    ],
    "oc_02": [
        _f("f_oc02_2", "Conformational Stability of Ethane & Butane", r"\text{Butane: Anti} > \text{Gauche} > \text{Eclipsed} > \text{Fully Eclipsed}", "Conformers",
           "Ethylene glycol (HO–CH₂–CH₂–OH) is an NCERT exception: GAUCHE is MORE stable than Anti due to intramolecular H-bonding!", "", key=True),
        _f("f_oc02_3", "Tautomerism (Keto–Enol) Rules", r"\text{Requires }\alpha\text{-H on }sp^3\text{ carbon adjacent to C=O}", "Structural",
           "Acetylacetone (~76% enol) and Phenol (~100% enol) have ultra-high enol content due to conjugation + intramolecular H-bond / aromaticity.", ""),
        _f("f_oc02_4", "Optical Activity & Enantiomer vs Diastereomer", r"\text{Enantiomers: Non-superimposable mirror images} \;\;|\;\; \text{Diastereomers: Non-mirror stereoisomers}", "Stereochemistry",
           "Enantiomers have identical MP/BP/solubility; Diastereomers have DIFFERENT physical properties and can be separated by fractional distillation.", ""),
    ],
    "oc_03": [
        _f("f_oc03_3", "Acidic Hydrogen of Terminal Alkynes", r"\text{HC}\equiv\text{CH} > \text{R–C}\equiv\text{CH} > \text{NH}_3 > \text{H}_2\text{C}=\text{CH}_2 > \text{CH}_4", "Alkynes",
           "sp-hybridised carbon (50% s-character) makes terminal alkynes acidic — react with Na, Ammoniacal AgNO₃ (white ppt) and Cu₂Cl₂ (red ppt)!", "", key=True),
        _f("f_oc03_4", "Baeyer's Reagent & Hydration of Alkynes", r"\text{Alkene} \xrightarrow{\text{cold dil. KMnO}_4} \text{syn-Diol (pink decolourises)} \;\;|\;\; \text{HC}\equiv\text{CH} \xrightarrow[\text{H}_2\text{SO}_4]{\text{HgSO}_4} \text{CH}_3\text{CHO}", "Tests & Hydration",
           "ONLY Ethyne gives an aldehyde (Acetaldehyde) on Hg²⁺/H⁺ hydration; all higher alkynes give KETONES!", ""),
    ],
    "oc_04": [
        _f("f_oc04_3", "Nucleophilic Aromatic Substitution (SNAr) & Dow's", r"\text{Ar–Cl} \xrightarrow[\text{623 K, 300 atm}]{\text{NaOH}} \text{Ar–OH}\;\;(\text{EWG at }o/p\text{ speeds up drastically!})", "Haloarenes",
           "Aryl halides resist normal SN1/SN2 due to partial C–X double bond character (resonance); 2,4,6-trinitrochlorobenzene hydrolyses in warm water!", "", key=True),
        _f("f_oc04_4", "Ambident Nucleophiles (KCN vs AgCN, KNO₂ vs AgNO₂)", r"\text{R–X} + \text{KCN} \to \text{R–CN (Cyanide)} \;\;|\;\; \text{R–X} + \text{AgCN} \to \text{R–NC (Isocyanide)}", "Ambident Attack",
           "Ionic KCN/KNO₂ attacks via C/O (R–CN / R–ONO); covalent AgCN/AgNO₂ attacks via lone pair on N (R–NC / R–NO₂)!", "", key=True),
    ],
    "oc_05": [
        _f("f_oc05_3", "Selective Oxidising Agents for Alcohols", r"1^\circ\text{ RCH}_2\text{OH} \xrightarrow{\text{PCC / Cu, 573 K}} \text{RCHO} \;\;|\;\; \xrightarrow{\text{KMnO}_4 / \text{Jones}} \text{RCOOH}", "Oxidation",
           "3° alcohols resist mild oxidation and undergo DEHYDRATION to alkenes with hot Cu at 573 K!", "", key=True),
        _f("f_oc05_4", "Phenol Electrophilic Substitution (Br₂ / HNO₃)", r"\text{Phenol} + \text{Br}_2/\text{H}_2\text{O} \to \text{2,4,6-Tribromophenol (white ppt)} \;\;|\;\; \text{Br}_2/\text{CS}_2 \to p\text{-Bromophenol}", "Phenol",
           "Steam distillation separates o-nitrophenol (intramolecular H-bond, volatile) from p-nitrophenol (intermolecular H-bond, higher BP)!", ""),
    ],
    "oc_06": [
        _f("f_oc06_3", "Distinguishing Aldehydes & Ketones", r"\text{Tollens': All RCHO + PhCHO} \;\;|\;\; \text{Fehling's: Aliphatic RCHO ONLY} \;\;|\;\; \text{Iodoform: CH}_3\text{CO–}", "Tests",
           "2,4-DNP (Brady's reagent) gives yellow/orange/red precipitate with ALL aldehydes and ketones.", "", key=True),
        _f("f_oc06_4", "Decarboxylation & Kolbe's Step-Down", r"\text{R–COONa} + \text{NaOH} \xrightarrow{\text{CaO, }\Delta} \text{R–H} + \text{Na}_2\text{CO}_3", "Carboxylic Acids",
           "Soda-lime (NaOH + CaO) removes CO₂ (−1 C); β-keto acids decarboxylate easily just on mild warming!", ""),
    ],
    "oc_07": [
        _f("f_oc07_2", "Hinsberg Test (1°, 2°, 3° Amines)", r"\text{PhSO}_2\text{Cl}: \quad 1^\circ\text{ (soluble in KOH)}, \quad 2^\circ\text{ (insoluble ppt)}, \quad 3^\circ\text{ (no reaction)}", "Distinguishing Amines",
           "1° amine forms N-alkylbenzenesulphonamide with an acidic N–H proton, making it soluble in alkali.", "", key=True),
        _f("f_oc07_3", "Diazotisation & Azo-Dye Coupling", r"\text{Ph–NH}_2 \xrightarrow[0\text{–}5^\circ\text{C}]{\text{NaNO}_2 + \text{HCl}} \text{Ph–N}_2^+\text{Cl}^- \xrightarrow{\text{Phenol (pH 9–10)}} \text{Orange Dye}", "Diazonium Salts",
           "Coupling with Phenol (weakly basic) → Orange dye; with Aniline (weakly acidic) → Yellow dye!", "", key=True),
        _f("f_oc07_4", "Aniline Nitration & Bromination Control", r"\text{Aniline} + \text{HNO}_3/\text{H}_2\text{SO}_4 \to p\;(51\%) + m\;(47\%) + o\;(2\%)", "Aniline",
           "Strongly acidic medium protonates –NH₂ to meta-directing –NH₃⁺ giving 47% meta-nitroaniline! Protect via acetylation (Ac₂O) first to get pure para!", ""),
    ],
    "oc_08": [
        _f("f_oc08_2", "Glucose Reactions (Structure Proof in NCERT)", r"\text{Glucose} \xrightarrow{\text{HI, }\Delta} n\text{-Hexane} \;\;|\;\; \xrightarrow{\text{Br}_2/\text{H}_2\text{O}} \text{Gluconic acid} \;\;|\;\; \xrightarrow{\text{HNO}_3} \text{Saccharic acid}", "Carbohydrates",
           "Glucose does NOT give Schiff's test or NaHSO₃ adduct despite having –CHO because it exists as cyclic hemiacetal (α/β-pyranose anomers)!", "", key=True),
        _f("f_oc08_3", "Vitamins (Water vs Fat Soluble & Deficiencies)", r"\text{Fat-Soluble: A, D, E, K (stored in liver)} \;\;|\;\; \text{Water-Soluble: B-complex, C (excreted daily)}", "Vitamins",
           "Vitamin B₁₂ (Cyanocobalamin) is the ONLY water-soluble vitamin stored in the liver (contains Cobalt)!", ""),
        _f("f_oc08_4", "Nucleic Acids & Protein Denaturation", r"\text{DNA: A, G, C, T (Deoxyribose)} \;\;|\;\; \text{RNA: A, G, C, U (Ribose)}", "Biomolecules",
           "Denaturation (heat/pH) destroys 2° and 3° protein structures while leaving 1° peptide sequence completely intact!", ""),
    ],
    "oc_09": [
        _f("f_oc09_2", "Lassaigne's Sodium Fusion Extract Tests", r"\text{N: Prussian Blue } \text{Fe}_4[\text{Fe(CN)}_6]_3 \;\;|\;\; \text{S: Violet } [\text{Fe(CN)}_5\text{NOS}]^{4-} \;\;|\;\; \text{N+S: Blood Red } [\text{Fe(SCN)}]^{2+}", "Qualitative Analysis",
           "Before testing halogens with AgNO₃, boil extract with conc. HNO₃ to expel NaCN & Na₂S (otherwise AgCN/Ag₂S interfere!).", "", key=True),
        _f("f_oc09_3", "Carius Method (Halogens, Sulphur & Phosphorus)", r"\%\text{Cl} = \frac{35.5}{143.5}\frac{w_{\text{AgCl}}}{w}\times 100, \qquad \%\text{S} = \frac{32}{233}\frac{w_{\text{BaSO}_4}}{w}\times 100", "Quantitative",
           "Liebig's combustion estimates C (as CO₂ in KOH) and H (as H₂O in anh. CaCl₂).", ""),
        _f("f_oc09_4", "Purification Methods Selection", r"\text{Aniline/o-Nitrophenol: Steam Dist.} \;\;|\;\; \text{Glycerol: Reduced Pressure} \;\;|\;\; \text{Chloroform+Aniline: Simple Dist.}", "Purification",
           "Chromatography (Adsorption: Column/TLC; Partition: Paper) separates mixtures based on differential movement through stationary & mobile phases.", ""),
    ],

    # ═══════════════════ BOTANY COMPLETION (ALL 18 NCERT CH -> 4 CARDS EACH!) ═══════════════════
    "bot_01": [
        _f("f_b01_2", "Universal Rules of Binomial Nomenclature", r"\text{Genus (Capital)} + \text{specific epithet (small)} + \text{Author} \implies \textit{Mangifera indica}\;\text{Linn.}", "Nomenclature",
           "Biological names are Latin/Latinised, italicised in print or underlined separately when handwritten.", "ICBN (plants), ICZN (animals)", key=True),
        _f("f_b01_3", "Taxonomic Categories (Man, Housefly, Mango, Wheat)", r"\text{Wheat: Poaceae} \to \text{Poales} \to \text{Monocotyledonae} \;\;|\;\; \text{Mango: Anacardiaceae} \to \text{Sapindales}", "Hierarchy",
           "Order is an assemblage of families (Convolvulaceae + Solanaceae → Polymoniales; Felidae + Canidae → Carnivora).", ""),
        _f("f_b01_4", "Species Concept & Systematics", r"\text{Systematics} = \text{Taxonomy} + \text{Phylogeny (Evolutionary Relationships)}", "Systematics",
           "Ernst Mayr gave the currently accepted Biological Concept of Species ('Darwin of the 20th Century').", ""),
    ],
    "bot_02": [
        _f("f_b02_2", "Archaebacteria vs Eubacteria & Cyanobacteria", r"\text{Methanogens (gut of ruminants)} \mid \text{Halophiles (salty)} \mid \text{Thermoacidophiles (hot springs)}", "Monera",
           "Archaebacteria survive extreme habitats due to branched-chain ether lipids in cell wall; Nostoc & Anabaena fix N₂ in specialised HETEROCYSTS!", "", key=True),
        _f("f_b02_3", "Protista & Fungi 4 Classes (NCERT Key)", r"\text{Phyco (Aseptate)} \mid \text{Asco (Sac, 8 ascospores)} \mid \text{Basidio (Club, 4 exogenous)} \mid \text{Deutero (Imperfect)}", "Fungi",
           "Diatoms (Chrysophytes) are chief 'producers' in oceans (indestructible silica walls); Dinoflagellates (Gonyaulax) cause Red Tides.", ""),
        _f("f_b02_4", "Viruses, Viroids, Prions & Lichens", r"\text{Viroids: Free RNA, NO protein (PSTV)} \;\;|\;\; \text{Prions: Abnormally folded protein ONLY (BSE/CJD)}", "Acellular",
           "T.O. Diener discovered Viroids (1971); Lichens (Algae + Fungi) are excellent SO₂ pollution indicators (do not grow in polluted areas).", "", key=True),
    ],
    "bot_03": [
        _f("f_b03_2", "Bryophytes: Liverworts vs Mosses", r"\text{Marchantia (Gemma cups, dioecious)} \;\;|\;\; \text{Funaria/Sphagnum (Protonema + Leafy stage)}", "Bryophytes",
           "Sphagnum provides peat (fuel & trans-shipment packing material due to high water-holding capacity); water is mandatory for fertilisation.", "", key=True),
        _f("f_b03_3", "Pteridophytes & Heterospory (Seed Habit Precursor)", r"\text{Heterosporous NCERT Examples: } \textit{Selaginella}\text{ and }\textit{Salvinia}", "Pteridophytes",
           "Majority of pteridophytes are homosporous; Selaginella & Salvinia produce microspores + megaspores (evolutionary precursor to seed habit!).", "", key=True),
        _f("f_b03_4", "Gymnosperms: Cycas vs Pinus (NCERT Table)", r"\text{Cycas: Unbranched, Coralloid roots (N}_2\text{-fix), Dioecious} \;\;|\;\; \text{Pinus: Branched, Mycorrhiza, Monoecious}", "Gymnosperms",
           "Gymnosperm endosperm is HAPLOID (n, formed BEFORE fertilisation); Sequoia is one of the tallest tree species.", ""),
    ],
    "bot_04": [
        _f("f_b04_2", "Aestivation Types & NCERT Examples", r"\text{Valvate (Calotropis)} \mid \text{Twisted (China rose, Cotton)} \mid \text{Imbricate (Cassia, Gulmohur)} \mid \text{Vexillary (Pea, Bean)}", "Flower",
           "Vexillary (papilionaceous) corolla has 1 largest Standard + 2 Wings + 2 fused Keel petals.", "", key=True),
        _f("f_b04_3", "Placentation Types (Direct NEET Match)", r"\text{Marginal (Pea)} \mid \text{Axile (Tomato, Lemon)} \mid \text{Parietal (Mustard)} \mid \text{Free Central (Dianthus)} \mid \text{Basal (Sunflower)}", "Gynoecium",
           "Mustard & Argemone develop a false septum (replum) making the ovary two-chambered!", ""),
        _f("f_b04_4", "Ovary Position: Hypogynous, Perigynous, Epigynous", r"\text{Superior (Mustard, Brinjal)} \mid \text{Half-inferior (Plum, Rose, Peach)} \mid \text{Inferior (Guava, Cucumber, Ray florets)}", "Flower",
           "Androecium: Monoadelphous (China rose), Diadelphous (Pea), Polyadelphous (Citrus); Epipetalous (Brinjal), Epiphyllous (Lily).", ""),
    ],
    "bot_05": [
        _f("f_b05_2", "Simple & Complex Permanent Tissues", r"\text{Collenchyma: Living, pectin corners (dicot stem ONLY)} \;\;|\;\; \text{Sclerenchyma: Dead, lignified}", "Tissues",
           "Gymnosperms lack vessels in xylem and lack companion cells & sieve tubes (have albuminous cells & sieve cells instead)!", "", key=True),
        _f("f_b05_3", "Dicot vs Monocot Root & Leaf Anatomy", r"\text{Dicot Root: 2–4 xylem, small pith} \;\;|\;\; \text{Monocot Root: Polyarch (>6), large pith}", "Organs",
           "Casparian strips (suberin) are in Endodermis; Bulliform cells (adaxial epidermis of grasses) curl leaves during water stress.", ""),
        _f("f_b05_4", "Secondary Growth: Spring vs Autumn Wood & Heartwood", r"\text{Heartwood: Dead, tannins/resins, mechanical support} \;\;|\;\; \text{Sapwood: Peripheral, conducts water}", "Secondary Growth",
           "Periderm = Phellem (cork) + Phellogen (cork cambium) + Phelloderm (secondary cortex); Lenticels allow gaseous exchange.", ""),
    ],
    "bot_06": [
        _f("f_b06_2", "Fluid Mosaic Model & Cell Wall Composition", r"\text{RBC Membrane: } 52\%\text{ Protein} + 40\%\text{ Lipid} \quad (\text{Singer \& Nicolson, 1972})", "Membranes",
           "Algal cell wall = cellulose, galactans, mannans, CaCO₃; Plant cell wall = cellulose, hemicellulose, pectins; Middle lamella = Calcium pectate.", "", key=True),
        _f("f_b06_3", "Mitochondria & Plastids (Semi-Autonomous)", r"\text{Both have circular dsDNA + 70S ribosomes + divide by fission}", "Organelles",
           "Leucoplasts: Amyloplasts (starch — potato), Elaioplasts (oils/fats), Aleuroplasts (proteins); Tonoplast transports ions AGAINST gradient into vacuole.", ""),
        _f("f_b06_4", "Chromosome Types by Centromere Position", r"\text{Metacentric (V)} \mid \text{Sub-metacentric (L)} \mid \text{Acrocentric (J)} \mid \text{Telocentric (i)}", "Nucleus",
           "Secondary constriction gives non-staining SATELLITE; Kinetochore is the disc-shaped protein structure on centromere sides for spindle attachment.", ""),
    ],
    "bot_07": [
        _f("f_b07_2", "Prophase-I Five Substages (L-Z-P-D-D)", r"\text{Leptotene} \to \text{Zygotene (Synapsis)} \to \text{Pachytene (Crossing Over)} \to \text{Diplotene (Chiasmata)} \to \text{Diakinesis}", "Meiosis I",
           "Recombinase acts in Pachytene between NON-SISTER chromatids; Diplotene lasts months/years in oocytes of some vertebrates.", "", key=True),
        _f("f_b07_3", "Mitosis Key Milestones", r"\text{Metaphase: Best stage to study chromosome morphology} \;\;|\;\; \text{Anaphase: Centromere splits}", "Mitosis",
           "Quiescent stage (G₀): cells remain metabolically active but do not proliferate (e.g. heart cells); Liquid endosperm of coconut is a syncytium.", ""),
        _f("f_b07_4", "Anaphase-I vs Anaphase-II Difference", r"\text{Anaphase I: Homologous chromosomes separate (centromere intact)} \;\;|\;\; \text{Anaphase II: Sister chromatids separate}", "Meiosis",
           "Interkinesis between Meiosis I & II is short with ZERO DNA replication!", "", trap="DNA replicates ONLY ONCE during S-phase before Meiosis I — never before Meiosis II!"),
    ],
    "bot_08": [
        _f("f_b08_2", "Photosystems & Cyclic vs Non-Cyclic Photophosphorylation", r"\text{PS II (P680): Water splitting (Mn}^{2+},\text{Cl}^-\text{)} \;\;|\;\; \text{PS I (P700): Cyclic (ATP ONLY, stroma lamellae)}", "Light Reaction",
           "Stroma lamellae LACK PS II and NADP reductase → ONLY cyclic photophosphorylation occurs there!", "", key=True),
        _f("f_b08_3", "Chemiosmotic Hypothesis (Proton Gradient)", r"\text{High H}^+\text{ (low pH) in Thylakoid Lumen} \xrightarrow{\text{CF}_0\text{–CF}_1\text{ ATP Synthase}} \text{ATP in Stroma}", "ATP Synthesis",
           "Three sources build lumen H⁺: water splitting inside lumen, plastoquinone H⁺ pumping, and NADP⁺ reduction consuming stroma H⁺.", ""),
        _f("f_b08_4", "Photorespiration (C2 Cycle) & Blackman's Law", r"\text{Photorespiration Organelles: Chloroplast} \to \text{Peroxisome} \to \text{Mitochondria (NO ATP/NADPH)}", "Limiting Factors",
           "CO₂ is the major limiting factor; C3 saturates >450 μL/L while C4 saturates at ~360 μL/L!", ""),
    ],
    "bot_09": [
        _f("f_b09_2", "Glycolysis (EMP Pathway — Cytoplasm)", r"\text{1 Glucose (6C)} \xrightarrow{10\text{ steps}} 2\,\text{Pyruvate (3C)} + 2\,\text{ATP (net)} + 2\,\text{NADH}", "Glycolysis",
           "Universal pathway in ALL living organisms (aerobic & anaerobic); 2 ATP invested (Steps 1 & 3), 4 ATP generated (Steps 7 & 10).", "", key=True),
        _f("f_b09_3", "Link Reaction & Krebs Cycle (Mitochondrial Matrix)", r"\text{1 Pyruvate} \to \text{Link (1 NADH)} + \text{Krebs (3 NADH + 1 FADH}_2 + 1\,\text{GTP)}", "TCA Cycle",
           "Succinate dehydrogenase (Complex II) is the ONLY Krebs enzyme embedded in the inner mitochondrial membrane!", ""),
        _f("f_b09_4", "Mitochondrial ETS Complexes (I to V)", r"\text{I (NADH DH)} \mid \text{II (Succinate DH)} \mid \text{III (Cyt bc}_1\text{)} \mid \text{IV (Cyt c oxidase, 2 Cu)} \mid \text{V (ATP Synthase)}", "ETS",
           "Oxygen is the FINAL hydrogen/electron acceptor forming H₂O; Amphibolic pathway = both catabolic & anabolic.", ""),
    ],
    "bot_10": [
        _f("f_b10_2", "5 Plant Growth Regulators (Promoters vs Inhibitors)", r"\text{Promoters: Auxin, Gibberellin, Cytokinin} \;\;|\;\; \text{Inhibitor: ABA} \;\;|\;\; \text{Both: Ethylene}", "PGRs",
           "Auxin (IAA): apical dominance, 2,4-D dicot weedicide; GA₃: bolting in rosette plants, increases sugarcane yield by 20 tonnes/acre!", "", key=True),
        _f("f_b10_3", "Cytokinin, Ethylene & ABA Key NCERT Roles", r"\text{Cytokinin: Delays senescence (Richmond-Lang)} \mid \text{Ethylene: Ethephon (fruit ripening)} \mid \text{ABA: Antagonist to GA}", "PGRs",
           "Ethylene promotes female flowers in cucumbers and induces flowering/synchronises fruit-set in pineapples.", ""),
        _f("f_b10_4", "Plasticity & Vernalisation", r"\text{Developmental Heterophylly: Cotton, Coriander, Larkspur} \;\;|\;\; \text{Environmental: Buttercup}", "Development",
           "Photoperiodism site of perception is LEAVES (Florigen); Vernalisation = cold treatment to promote flowering.", ""),
    ],
    "bot_11": [
        _f("f_b11_2", "Microsporogenesis & Pollen Viability", r"\text{Tapetum: Nourishes pollen (multinucleate)} \;\;|\;\; \text{Exine: Sporopollenin (most resistant organic material)}", "Male Gametophyte",
           "60% angiosperms shed pollen at 2-celled stage (vegetative + generative); 40% at 3-celled stage. Rice/Wheat viability = 30 min; Rosaceae/Leguminosae/Solanaceae = months!", "", key=True),
        _f("f_b11_3", "Pollination Agents & Outbreeding Devices", r"\text{Vallisneria (water surface)} \mid \text{Zostera (submerged)} \mid \text{Water hyacinth \& Water lily (INSECTS/WIND!)}", "Pollination",
           "Cleistogamous flowers (Viola, Oxalis, Commelina) guarantee assured seed set even without pollinators.", "", trap="Water hyacinth and Water lily are aquatic plants yet pollinated by INSECTS or WIND, NOT water!"),
        _f("f_b11_4", "Apomixis, Polyembryony & True/False Fruits", r"\text{False Fruits: Apple, Strawberry, Cashew (Thalamus)} \;\;|\;\; \text{Polyembryony: Citrus, Mango}", "Seeds & Fruits",
           "Perisperm (persistent nucellus): Black pepper & Beet; Apomixis = asexual seed formation mimicking sexual reproduction (Asteraceae & grasses).", ""),
    ],
    "bot_12": [
        _f("f_b12_2", "Deviations From Mendelism (Direct Ratios)", r"\text{Incomplete Dom: } 1:2:1 \;\;|\;\; \text{Co-dominance: ABO (I}^A\text{I}^B\text{)} \;\;|\;\; \text{Pleiotropy: Phenylketonuria / Starch synthesis}", "Extensions",
           "ABO blood group shows Multiple Allelism (3 alleles → 6 genotypes, 4 phenotypes) + Dominance + Co-dominance.", "", key=True),
        _f("f_b12_3", "Sex Determination Systems (NCERT)", r"\text{XX–XY: Humans, Drosophila} \mid \text{XX–XO: Grasshopper} \mid \text{ZZ–ZW: Birds (Female heterogametic)} \mid \text{Haplodiploidy: Honeybee}", "Sex Determination",
           "In Honeybee: Drone (male, n=16) develops by parthenogenesis (has grandfather & grandsons, NO father or sons!).", ""),
        _f("f_b12_4", "Mendelian vs Chromosomal Disorders", r"\text{X-linked Rec: Haemophilia, Colour Blindness} \mid \text{Autosomal Rec: Sickle-cell, PKU, Thalassemia}", "Disorders",
           "Chromosomal: Down's (Trisomy 21), Klinefelter's (47, XXY — sterile male with gynaecomastia), Turner's (45, XO — sterile female).", "", key=True),
    ],
    "bot_13": [
        _f("f_b13_2", "DNA Replication Enzymes & Polarity", r"\text{DNA Polymerase ALWAYS polymerises } 5' \longrightarrow 3' \quad (\text{Leading = continuous, Lagging = Okazaki})", "Replication",
           "Meselson & Stahl (1958, ¹⁵N/¹⁴N in E. coli) & Taylor (Vicia faba) proved Semi-Conservative replication; Hershey-Chase (³²P DNA, ³⁵S protein) gave unequivocal proof DNA is genetic material.", "", key=True),
        _f("f_b13_3", "Transcription & Eukaryotic RNA Processing", r"\text{RNA Pol I (rRNA 28S, 18S, 5.8S)} \mid \text{RNA Pol II (hnRNA/mRNA)} \mid \text{RNA Pol III (tRNA, 5srRNA, snRNA)}", "Transcription",
           "Post-transcriptional processing in nucleus: 5' Capping (methyl guanosine triphosphate) + Splicing (introns out) + 3' Tailing (200–300 adenylate residues).", ""),
        _f("f_b13_4", "Lac Operon & Human Genome Project", r"\text{Lac Operon: } i\text{ (Repressor)} \mid z\text{ (}\beta\text{-gal)} \mid y\text{ (Permease)} \mid a\text{ (Transacetylase)}", "Regulation",
           "Lactose/Allolactose is the INDUCER; HGP: ~3164.7 million bp, ~30,000 genes, <2% codes for proteins, Dystrophin largest gene (2.4 Mb), Chr-1 most genes (2968), Chr-Y fewest (231).", "", key=True),
    ],
    "bot_14": [
        _f("f_b14_2", "Household & Industrial Microbes Table", r"\text{Citric Acid: }\textit{Aspergillus niger} \mid \text{Acetic: }\textit{Acetobacter} \mid \text{Butyric: }\textit{Clostridium} \mid \text{Lactic: }\textit{Lactobacillus}", "Industrial",
           "Swiss cheese large holes = Propionibacterium sharmanii (CO₂); Roquefort cheese = specific fungi; Lipases remove oily stains; Pectinases/Proteases clarify bottled fruit juices.", "", key=True),
        _f("f_b14_3", "Sewage Treatment (Primary vs Secondary)", r"\text{Primary: Physical (filtration + sedimentation)} \;\;|\;\; \text{Secondary: Biological (Aerobic Flocs} \to \text{Anaerobic Sludge Digester)}", "Sewage & Biogas",
           "Biogas (Gobar gas) produced by Methanobacterium: primarily CH₄ + CO₂ + H₂.", ""),
        _f("f_b14_4", "Biocontrol Agents & Biofertilisers", r"\text{Ladybird (Aphids)} \mid \text{Dragonflies (Mosquitoes)} \mid \text{Baculoviruses (NPV — species-specific IPM)}", "Biocontrol",
           "Biofertilisers: Rhizobium (symbiotic), Azospirillum & Azotobacter (free-living), Glomus (Mycorrhiza — absorbs Phosphorus!), Cyanobacteria in paddy fields.", ""),
    ],
    "bot_15": [
        _f("f_b15_2", "Age Pyramids & Population Attributes", r"\text{Expanding (Triangular)} \mid \text{Stable (Bell-shaped)} \mid \text{Declining (Urn-shaped)}", "Populations",
           "An individual has birth & death, while a POPULATION has birth rate, death rate, sex ratio, age distribution, and density.", ""),
        _f("f_b15_3", "Population Interactions Matrix (NCERT)", r"\text{Mutualism }(+,+) \mid \text{Competition }(-,-) \mid \text{Predation/Parasitism }(+,-) \mid \text{Commensalism }(+,0) \mid \text{Amensalism }(-,0)", "Interactions",
           "Gause's Competitive Exclusion Principle; MacArthur's 5 Warbler species showed Resource Partitioning; Orchid Ophrys shows sexual deceit with bee!", "", key=True),
        _f("f_b15_4", "Brood Parasitism & Commensalism Examples", r"\text{Cuckoo (Koel) in Crow nest} \;\;|\;\; \text{Orchid on Mango, Barnacles on Whale, Cattle Egret, Clownfish \& Sea Anemone}", "Interactions",
           "Fig & Wasp (tight 1-to-1 mutualism); Abingdon tortoise went extinct in Galapagos within a decade after goats were introduced.", ""),
    ],
    "bot_16": [
        _f("f_b16_2", "Decomposition: Five Sequential Steps", r"\text{Fragmentation} \to \text{Leaching} \to \text{Catabolism} \to \text{Humification} \to \text{Mineralisation}", "Decomposition",
           "Warm, moist, aerobic environment with N/sugar-rich detritus speeds up decomposition; lignin & chitin slow it down!", "", key=True),
        _f("f_b16_3", "Ecological Pyramids & Exceptions", r"\text{Energy: ALWAYS Upright} \;\;|\;\; \text{Biomass in Sea: INVERTED} \;\;|\;\; \text{Number on Single Tree: Inverted / Spindle}", "Pyramids",
           "Limitations of pyramids: do NOT account for same species at multiple trophic levels, ignore food webs, and give NO place to Saprophytes!", ""),
        _f("f_b16_4", "Global Productivity Split (NCERT Values)", r"\text{Total Biosphere NPP} = 170\text{ billion tons} \;\;(\text{Oceans } 70\%\text{ surface} \to \text{only } 55\text{ billion tons!})", "Productivity",
           "Detritus Food Chain (DFC) is the major conduit of energy flow in terrestrial ecosystems, while Grazing Food Chain (GFC) dominates aquatic ecosystems.", ""),
    ],
    "bot_17": [
        _f("f_b17_2", "Global Biodiversity Estimates & Latitudinal Gradient", r"\text{Robert May Estimate} \approx 7\text{ million} \;\;|\;\; >70\%\text{ Animals (70\% of animals are Insects!)}", "Patterns",
           "Fungi species outnumber combined total of fishes, amphibians, reptiles and mammals! Tropics have highest biodiversity (Amazon: 40,000 plants, 1,300 birds).", "", key=True),
        _f("f_b17_3", "The Evil Quartet (4 Causes of Extinction)", r"\text{1. Habitat loss \& fragmentation (Most important)} \mid \text{2. Over-exploitation} \mid \text{3. Alien species} \mid \text{4. Co-extinctions}", "Threats",
           "Alien invasions: Nile perch in Lake Victoria wiped out >200 cichlid fish; Lantana, Parthenium, Eichhornia, African catfish (Clarias gariepinus).", ""),
        _f("f_b17_4", "In-Situ vs Ex-Situ Conservation & Summits", r"\text{In-Situ: 34 Hotspots (3 in India), Biosphere Reserves, Sacred Groves} \;\;|\;\; \text{Ex-Situ: Cryopreservation (}-196^\circ\text{C)}", "Conservation",
           "India's 3 biodiversity hotspots: Western Ghats & Sri Lanka, Indo-Burma, Himalaya. Earth Summit = Rio de Janeiro (1992); World Summit = Johannesburg (2002).", "", key=True),
    ],
    "bot_18": [
        _f("f_b18_2", "Primary vs Secondary Metabolites (NCERT Table)", r"\text{Alkaloids (Morphine, Codeine)} \mid \text{Toxins (Abrin, Ricin)} \mid \text{Lectin (Concanavalin A)} \mid \text{Drugs (Vinblastin, Curcumin)}", "Metabolites",
           "Acid-soluble pool (MW 18–800 Da) = Micromolecules; Acid-insoluble pool = Macromolecules (Proteins, Nucleic acids, Polysaccharides) + Lipids (strictly MW < 800 Da, form vesicles!).", "", key=True),
        _f("f_b18_3", "Polysaccharides & Protein Structure Levels", r"\text{Inulin = Fructose polymer} \mid \text{Chitin = NAG (homopolymer)} \mid \text{Glycogen: Right end = Reducing, Left = Non-reducing}", "Polymers",
           "Tertiary (3D) structure is absolutely necessary for biological activity of enzymes; Haemoglobin has Quaternary structure (2α + 2β subunits).", ""),
        _f("f_b18_4", "Enzyme Cofactors & 6 Enzyme Classes", r"\text{Holoenzyme} = \text{Apoenzyme (Protein)} + \text{Cofactor (Prosthetic group / Coenzyme / Metal ion)}", "Enzymes",
           "Haem is prosthetic group in Peroxidase & Catalase; NAD/NADP contain Niacin; Zn²⁺ is cofactor for Carboxypeptidase & Carbonic Anhydrase!", "", key=True),
    ],

    # ═══════════════════ ZOOLOGY COMPLETION (ALL 14 NCERT CH -> 4 CARDS EACH!) ═══════════════════
    "zoo_01": [
        _f("f_z01_2", "Unique Phylum Hallmarks (1-Word NCERT Triggers)", r"\text{Porifera (Choanocytes)} \mid \text{Cnidaria (Cnidoblasts)} \mid \text{Ctenophora (Comb plates, Bioluminescence)} \mid \text{Platy (Flame cells)}", "Non-Chordates",
           "Annelida (Nephridia), Arthropoda (Malpighian tubules, largest phylum), Mollusca (Radula, 2nd largest), Echinodermata (Water vascular system), Hemichordata (Proboscis gland).", "", key=True),
        _f("f_z01_3", "Chordate 4 Fundamental Features & Cyclostomata", r"\text{Notochord} + \text{Dorsal Hollow Nerve Cord} + \text{Paired Pharyngeal Gill Slits} + \text{Post-Anal Tail}", "Chordates",
           "Cyclostomes (Petromyzon, Myxine): jawless, 6–15 pairs gill slits, circular sucking mouth, migrate to fresh water to spawn then die!", ""),
        _f("f_z01_4", "Chondrichthyes vs Osteichthyes & Warm-Blooded Classes", r"\text{Chondrichthyes: Placoid scales, NO air bladder, claspers} \;\;|\;\; \text{Osteichthyes: Cycloid/ctenoid, Air bladder, Operculum}", "Vertebrates",
           "Homeothermous (warm-blooded): ONLY Aves & Mammals; 4-chambered heart: Crocodiles, Aves, Mammals; Oviparous mammal = Ornithorhynchus (Platypus)!", "", key=True),
    ],
    "zoo_02": [
        _f("f_z02_2", "Epithelial Tissues & Cell Junctions (NCERT)", r"\text{Tight (Stop leakage)} \mid \text{Adhering (Cementing)} \mid \text{Gap (Rapid ion/small molecule transfer)}", "Tissues",
           "Squamous (alveoli, blood vessels), Cuboidal (PCT — microvilli), Columnar (stomach/intestine), Ciliated (bronchioles, fallopian tubes).", "", key=True),
        _f("f_z02_3", "Connective & Muscular Tissues", r"\text{Tendon: Muscle to Bone} \;\;|\;\; \text{Ligament: Bone to Bone} \;\;|\;\; \text{Cardiac: Branched, Striated, Intercalated discs}", "Tissues",
           "Blood is the ONLY fluid connective tissue whose cells do NOT secrete collagen/elastin fibres!", ""),
        _f("f_z02_4", "Frog Digestive, Excretory & Reproductive Facts", r"\text{Hepatic + Renal Portal Systems PRESENT} \;\;|\;\; \text{Ova laid at a time: 2500–3000 (External fertilisation)}", "Frog Anatomy",
           "Male frog distinguished by vocal sacs + copulatory pad on 1st digit of forelimbs; Cloaca is common chamber for alimentary, urinary & reproductive tracts.", ""),
    ],
    "zoo_03": [
        _f("f_z03_2", "Partial Pressures of O₂ & CO₂ (NCERT Table mmHg)", r"\text{Alveoli: } p\text{O}_2=104,\;p\text{CO}_2=40 \;\;|\;\; \text{Tissues: } p\text{O}_2=40,\;p\text{CO}_2=45", "Gas Exchange",
           "Solubility of CO₂ is 20–25 times higher than O₂; Diffusion membrane is <1 mm thick (3 layers: alveolar squamous, capillary endothelium, basement substance).", "", key=True),
        _f("f_z03_3", "Oxygen-Haemoglobin Dissociation Curve (Sigmoid)", r"\text{Right Shift (Dissociation): }\uparrow p\text{CO}_2,\;\uparrow \text{H}^+ (\downarrow\text{pH}),\;\uparrow T \;\;|\;\; \text{Left Shift (Association): Alveoli}", "Transport",
           "100 mL oxygenated blood delivers ~5 mL O₂ to tissues; 100 mL deoxygenated blood delivers ~4 mL CO₂ to alveoli.", "", key=True),
        _f("f_z03_4", "Neural Regulation & Respiratory Disorders", r"\text{Medulla: Respiratory Rhythm Centre} \;\;|\;\; \text{Pons: Pneumotaxic Centre (reduces inspiration duration)}", "Regulation",
           "Role of O₂ in regulating respiratory rhythm is quite INSIGNIFICANT (chemoreceptors primarily sense CO₂ & H⁺)! Emphysema = damaged alveolar walls (cigarette smoking).", ""),
    ],
    "zoo_04": [
        _f("f_z04_2", "Formed Elements & WBC Percentages (NCERT)", r"\text{Neutrophils }(60\text{–}65\%) > \text{Lymphocytes }(20\text{–}25\%) > \text{Monocytes }(6\text{–}8\%) > \text{Eosinophils }(2\text{–}3\%) > \text{Basophils }(0.5\text{–}1\%)", "Blood",
           "RBC count: 5–5.5 million/mm³ (120 days, graveyard = Spleen); Platelets: 1.5–3.5 lakh/mm³ (from Megakaryocytes); Serum = Plasma − Clotting factors!", "", key=True),
        _f("f_z04_3", "ABO Blood Grouping & Erythroblastosis Foetalis", r"\text{O = Universal Donor (no antigens)} \;\;|\;\; \text{AB = Universal Recipient (no antibodies)}", "Blood Groups",
           "Erythroblastosis foetalis occurs in 2nd Rh⁺ pregnancy of Rh⁻ mother — prevented by injecting anti-Rh antibodies right after 1st delivery.", ""),
        _f("f_z04_4", "Heart Conduction Pathway & Blood Clotting Cascade", r"\text{SA Node (Pacemaker, 70–75/min)} \to \text{AV Node} \to \text{Bundle of His} \to \text{Purkinje Fibres}", "Conduction",
           "Thrombokinase converts Prothrombin → Thrombin; Thrombin converts Fibrinogen → Fibrin mesh (Ca²⁺ essential!).", ""),
    ],
    "zoo_05": [
        _f("f_z05_2", "Ammonotelic, Ureotelic & Uricotelic Animals", r"\text{NH}_3\text{: Bony fishes, Aquatic amphibians} \mid \text{Urea: Mammals, Marine fishes} \mid \text{Uric Acid: Birds, Reptiles, Insects}", "Excretion Modes",
           "Toxicity order: Ammonia (most toxic, max water) > Urea > Uric Acid (least toxic, pellet/paste).", "", key=True),
        _f("f_z05_3", "Nephron Segment-Wise Functions (NCERT)", r"\text{PCT: 70–80\% electrolytes + 100\% glucose} \mid \text{Desc. Henle: H}_2\text{O only} \mid \text{Asc. Henle: Electrolytes only}", "Tubular Function",
           "DCT performs conditional reabsorption of Na⁺ & water under Aldosterone & ADH; Collecting duct concentrates urine and recycles small urea into medullary interstitium.", "", key=True),
        _f("f_z05_4", "RAAS vs ANF Regulation & Disorders", r"\downarrow\text{GFR} \to \text{JG Cells (Renin)} \to \text{Angiotensin II} \to \text{Aldosterone} \;\;(\text{Opposed by ANF from Atria!})", "Regulation",
           "Uremia (urea buildup → Haemodialysis); Renal calculi (insoluble oxalate stones); Glomerulonephritis (inflammation of glomeruli).", ""),
    ],
    "zoo_06": [
        _f("f_z06_2", "Contractile Proteins & Sliding Filament Theory", r"\text{Thin Filament: Actin + Tropomyosin + Troponin} \;\;|\;\; \text{Thick Filament: Meromyosin (ATPase head)}", "Muscle Contraction",
           "Sarcomere = distance between two successive Z-lines (functional unit of contraction); Red fibres = high myoglobin, many mitochondria (aerobic).", "", key=True),
        _f("f_z06_3", "Synovial Joints & NCERT Examples", r"\text{Ball \& Socket (Shoulder)} \mid \text{Hinge (Knee)} \mid \text{Pivot (Atlas–Axis)} \mid \text{Gliding (Carpals)} \mid \text{Saddle (Thumb)}", "Joints",
           "Fibrous joints (skull sutures — immovable); Cartilaginous joints (adjacent vertebrae — limited movement).", ""),
        _f("f_z06_4", "Muscular & Skeletal Disorders", r"\text{Myasthenia gravis (Autoimmune NMJ)} \mid \text{Muscular dystrophy (Genetic)} \mid \text{Tetany (Low Ca}^{2+}\text{)} \mid \text{Gout (Uric acid crystals)}", "Disorders",
           "Osteoporosis = age-related decreased bone mass commonly due to reduced Estrogen in post-menopausal women.", ""),
    ],
    "zoo_07": [
        _f("f_z07_2", "Chemical vs Electrical Synapses", r"\text{Electrical: Rare in humans, direct current flow (faster)} \;\;|\;\; \text{Chemical: Synaptic cleft + Neurotransmitters}", "Synapse",
           "At chemical synapse, arrival of action potential triggers Ca²⁺ entry → synaptic vesicles fuse and release neurotransmitters (e.g. Acetylcholine).", "", key=True),
        _f("f_z07_3", "Brain Regions & Key Functions (NCERT)", r"\text{Hypothalamus: Temp, Hunger, Thirst} \mid \text{Limbic System: Emotions, Motivation} \mid \text{Cerebellum: Balance} \mid \text{Medulla: Respiration, CV}", "CNS",
           "Corpus callosum connects left & right cerebral hemispheres; Brain stem = Midbrain + Pons + Medulla (excludes Cerebellum!).", "", key=True),
        _f("f_z07_4", "Neuron Types by Processes", r"\text{Multipolar (Cerebral cortex)} \mid \text{Bipolar (Retina of eye)} \mid \text{Unipolar (Embryonic stage)}", "Neurons",
           "Nissl's granules (RER clusters) are found in cell body & dendrites, ABSENT in axon! Schwann cells form myelin in PNS.", ""),
    ],
    "zoo_08": [
        _f("f_z08_2", "Pituitary Hormones (Anterior vs Posterior)", r"\text{Anterior: GH, PRL, TSH, ACTH, LH, FSH} \;\;|\;\; \text{Posterior (stored only): Oxytocin \& ADH (from Hypothalamus!)}", "Pituitary",
           "Pars intermedia secretes MSH; Excess GH in adults → Acromegaly (children → Gigantism); Deficiency → Pituitary dwarfism.", "", key=True),
        _f("f_z08_3", "Adrenal, Thyroid & Parathyroid Axis", r"\text{TCT (Thyroid): }\downarrow\text{Blood Ca}^{2+} \;\;|\;\; \text{PTH (Parathyroid): }\uparrow\text{Blood Ca}^{2+} \;\;(\text{Antagonistic pair!})", "Calcium & Stress",
           "Adrenal cortex layers (outer→inner): Glomerulosa (Aldosterone), Fasciculata (Cortisol), Reticularis (Androgens); Medulla = Adrenaline/Noradrenaline (3F).", ""),
        _f("f_z08_4", "Pancreas, GI & Non-Endocrine Tissue Hormones", r"\text{Insulin (}\beta\text{-cells): Hypoglycaemic} \;\;|\;\; \text{Glucagon (}\alpha\text{-cells): Hyperglycaemic}", "Metabolic",
           "Heart = ANF; Kidney JG cells = Erythropoietin (RBC formation); GI = Gastrin, Secretin (H₂O + HCO₃⁻), CCK (pancreatic enzymes & bile), GIP.", ""),
    ],
    "zoo_09": [
        _f("f_z09_2", "Male Reproductive Ducts & Accessory Glands", r"\text{Seminiferous Tubules} \to \text{Rete Testis} \to \text{Vasa Efferentia} \to \text{Epididymis} \to \text{Vas Deferens}", "Male System",
           "Leydig (interstitial) cells secrete Androgens (under LH); Sertoli cells nourish germ cells (under FSH); Seminal plasma is rich in Fructose, Ca²⁺ & enzymes.", "", key=True),
        _f("f_z09_3", "Menstrual Cycle Hormonal Phases (28 Days)", r"\text{Days 1–5 (Menstrual)} \to \text{6–13 (Follicular: FSH/Estrogen)} \to \text{Day 14 (LH Surge)} \to \text{15–28 (Luteal: Progesterone)}", "Menstrual Cycle",
           "Corpus luteum secretes large amounts of Progesterone essential for maintaining endometrium; degenerates into Corpus albicans if no fertilisation.", "", key=True),
        _f("f_z09_4", "Embryonic Development & Parturition", r"\text{Zygote} \to \text{Morula (8–16 cells)} \to \text{Blastocyst (Implantation)} \to \text{Gestation (9 months)}", "Embryology",
           "1st month: Heart formed; 2nd month: Limbs & digits; 3rd month (1st trimester): Major organ systems; 5th month: First movement & head hair; Parturition triggered by Foetal Ejection Reflex + Oxytocin!", ""),
    ],
    "zoo_10": [
        _f("f_z10_2", "Contraceptive Methods Classification", r"\text{Natural (Lactational amenorrhea } \le 6\text{m)} \mid \text{Barriers (Condoms — prevent STIs!)} \mid \text{IUDs} \mid \text{Pills} \mid \text{Surgical}", "Contraception",
           "Vasectomy (males) & Tubectomy (females) are highly effective terminal methods with very poor reversibility.", "", key=True),
        _f("f_z10_3", "MTP Act & Incurable STIs (NCERT)", r"\text{3 Completely Incurable STIs: Hepatitis-B, Genital Herpes, HIV/AIDS}", "MTP & STIs",
           "MTP is considered relatively safe during the 1st trimester (up to 12 weeks); Amniocentesis is banned for sex determination (detects chromosomal disorders).", ""),
        _f("f_z10_4", "Assisted Reproductive Technologies (ART)", r"\text{GIFT (Ovum into Fallopian)} \mid \text{ICSI (Sperm injected directly into ovum)} \mid \text{AI / IUI (Low sperm count)}", "ART",
           "ZIFT & IUT are IVF (In-Vitro Fertilisation) embryo transfers; GIFT is In-Vivo fertilisation for females who cannot produce ova.", ""),
    ],
    "zoo_11": [
        _f("f_z11_2", "Common Human Diseases & Pathogens (NCERT)", r"\text{Typhoid (Salmonella)} \mid \text{Pneumonia (Streptococcus, Haemophilus)} \mid \text{Amoebiasis (Entamoeba)} \mid \text{Filariasis (Wuchereria)}", "Infectious Diseases",
           "Plasmodium falciparum causes malignant (fatal) malaria; Dengue & Chikungunya vector = Aedes mosquito; Malaria vector = Female Anopheles.", "", key=True),
        _f("f_z11_3", "Active vs Passive Immunity & Lymphoid Organs", r"\text{Primary Lymphoid: Bone Marrow \& Thymus} \;\;|\;\; \text{Secondary: Spleen, Lymph Nodes, Peyer's Patches, MALT (50\%)}", "Immunity",
           "T-lymphocytes mediate Cell-Mediated Immunity (CMI — responsible for graft rejection!); B-lymphocytes mediate Humoral (antibody) immunity.", ""),
        _f("f_z11_4", "Cancer & Drug Abuse (Plant Sources)", r"\text{Opioids (Papaver somniferum)} \mid \text{Cannabinoids (Cannabis sativa)} \mid \text{Coca alkaloid / Cocaine (Erythroxylum coca)}", "Cancer & Drugs",
           "Normal cells show Contact Inhibition (lost in cancer); Metastasis is the most feared property of malignant tumours; α-interferon is a biological response modifier.", "", key=True),
    ],
    "zoo_12": [
        _f("f_z12_2", "Cloning Vector pBR322 & Selectable Markers", r"\text{pBR322 Markers: } amp^R\;(\text{PstI, PvuI}) \quad \& \quad tet^R\;(\text{BamHI, SalI}) \;\;|\;\; rop\text{ (PvuII)}", "Vectors",
           "Insertional inactivation of β-galactosidase (lacZ) gives WHITE recombinant colonies vs BLUE non-recombinant colonies on chromogenic substrate!", "", key=True),
        _f("f_z12_3", "Transformation Methods (Host Competent Cells)", r"\text{Bacteria: Ca}^{2+}\text{ + Heat Shock (42}^\circ\text{C)} \mid \text{Plants: Biolistics (Au/W) or Ti plasmid} \mid \text{Animals: Micro-injection / Retrovirus}", "Gene Transfer",
           "DNA isolation uses Lysozyme (bacteria), Cellulase (plants), Chitinase (fungi), and CHILLED ETHANOL to precipitate purified DNA!", ""),
        _f("f_z12_4", "Bioreactors & Downstream Processing", r"\text{Sparged vs Simple Stirred-Tank (100–1000 L): Curved base aids mixing + O}_2\text{ delivery}", "Bioprocess",
           "Downstream processing = Separation + Purification of the final product before clinical trials & marketing.", ""),
    ],
    "zoo_13": [
        _f("f_z13_2", "RNA Interference (RNAi) Against Meloidegyne incognitia", r"\text{dsRNA} \xrightarrow{\text{silences specific mRNA}} \text{Protects Tobacco Roots From Nematode}", "Agriculture",
           "Using Agrobacterium vectors, nematode-specific genes produce BOTH sense and anti-sense RNA → complementary dsRNA initiates RNAi!", "", key=True),
        _f("f_z13_3", "Molecular Diagnosis & Transgenic Animals", r"\text{Early Detection: PCR, ELISA (Antigen-Antibody), Autoradiography (Probe)}", "Diagnostics",
           "95% of all transgenic animals are MICE; Rosie (1997, first transgenic cow) produced human α-lactalbumin enriched milk (2.4 g/L); α-1-antitrypsin treats Emphysema.", ""),
        _f("f_z13_4", "GEAC, Biopiracy & Basmati Patent", r"\text{GEAC: Genetic Engineering Approval Committee (India)} \;\;|\;\; 27\text{ documented Basmati varieties}", "Bioethics",
           "Biopiracy = unauthorised use of bio-resources without compensatory payment to indigenous countries/people.", ""),
    ],
    "zoo_14": [
        _f("f_z14_2", "Miller's Experiment & Origin of Life", r"\text{CH}_4 + \text{NH}_3 + \text{H}_2 + \text{H}_2\text{O vapour} \xrightarrow{800^\circ\text{C, Electric Discharge}} \text{Amino Acids (1953)}", "Origin of Life",
           "Early Earth had a REDUCING atmosphere (no free O₂); Oparin & Haldane proposed chemical evolution; Louis Pasteur disproved spontaneous generation.", "", key=True),
        _f("f_z14_3", "Homologous vs Analogous Organs & Adaptive Radiation", r"\text{Homologous (Divergent): Whale/Bat/Human forelimbs, Bougainvillea thorn \& Cucurbita tendril} \;\;|\;\; \text{Analogous (Convergent): Sweet potato \& Potato}", "Evidences",
           "Darwin's Finches (Galapagos) & Australian Marsupials are classic examples of Adaptive Radiation; Industrial melanism = natural selection (Biston betularia).", "", key=True),
        _f("f_z14_4", "Human Evolution Brain Capacities (NCERT Exact)", r"\text{Homo habilis (650–800 cc)} \to \text{H. erectus (900 cc)} \to \text{Neanderthal (1400 cc)} \to \text{Homo sapiens}", "Human Evolution",
           "Dryopithecus (more ape-like) & Ramapithecus (more man-like) ~15 mya; Australopithecines (~2 mya, ate fruit, hunted with stone weapons); Neanderthals buried their dead!", ""),
    ],
}

# ==============================================================================
# 2. EXTRA CURATED HIGH-YIELD NOTES (ALL 6 SUBJECTS RICHLY POPULATED!)
# ==============================================================================
EXTRA_CURATED_NOTES: list[dict[str, Any]] = [
    {
        "id": "note_phy_optics", "subject_id": "physics", "num": 23, "name": "Ray & Wave Optics High-Yield Summary", "high_yield": True, "source": "NCERT",
        "summary": "Sign conventions, mirror/lens image table, YDSE shifts & polarisation shortcuts.",
        "sections": [
            {
                "title": "Mirror & Lens Image Formation Quick Reference", "high_yield": True,
                "table": {
                    "headers": ["Object Position", "Concave Mirror / Convex Lens Image", "Magnification"],
                    "rows": [
                        ["At ∞", "At F (Real, inverted)", "Point size (m ≪ 1)"],
                        ["Beyond 2F (C)", "Between F and 2F (Real, inverted)", "Diminished (|m| < 1)"],
                        ["At 2F (C)", "At 2F (Real, inverted)", "Same size (m = −1)"],
                        ["Between F and 2F", "Beyond 2F (Real, inverted)", "Magnified (|m| > 1)"],
                        ["Between F and Pole", "Behind / Same side (Virtual, erect)", "Magnified (m > +1)"],
                    ],
                },
                "trap": "Convex mirror and Concave lens ALWAYS produce a virtual, erect, diminished image for any real object!",
            },
        ],
        "qa": [
            {"id": "qa_po_1", "q": "What happens to YDSE fringe width when the whole apparatus is immersed in water (μ = 4/3)?", "a": "Fringe width decreases by factor μ: β' = β / μ = (3/4) β because wavelength in water shrinks to λ/μ."},
        ],
    },
    {
        "id": "note_phy_modern", "subject_id": "physics", "num": 25, "name": "Modern Physics & Nuclear Physics Traps", "high_yield": True, "source": "NCERT",
        "summary": "Photoelectric graphs, Bohr transitions & nuclear binding energy curve highlights.",
        "sections": [
            {
                "title": "Photoelectric Effect Graph Rules", "high_yield": True,
                "bullets": [
                    "Stopping potential V₀ vs Frequency ν is a straight line with slope = h/e (IDENTICAL for all metals!).",
                    "Intercept on frequency axis = Threshold frequency ν₀; y-intercept = −φ₀/e.",
                    "Saturation photocurrent is strictly proportional to intensity of incident light (number of photons/sec).",
                    "Binding Energy per nucleon peaks at ~8.75 MeV for Fe-56; nuclear force is short-range, charge-independent & saturating.",
                ],
                "trap": "Doubling intensity doubles saturation current ONLY — it NEVER changes stopping potential V₀ or K_max!",
            },
        ],
        "qa": [
            {"id": "qa_pm_1", "q": "Why do nuclei with A > 170 undergo fission while light nuclei (A < 10) undergo fusion?", "a": "Both processes move nucleons toward the higher BE/A plateau (~8.5 MeV), releasing net mass-defect energy."},
        ],
    },
    {
        "id": "note_pc_electro", "subject_id": "physical_chem", "num": 9, "name": "Electrochemistry & Conductance Rules", "high_yield": True, "source": "NCERT",
        "summary": "Electrolysis products, dilution effect on κ vs Λ_m, and battery chemistry.",
        "sections": [
            {
                "title": "Dilution Effect: Conductance vs Conductivity (NCERT Trap)", "high_yield": True,
                "table": {
                    "headers": ["Quantity", "On Dilution (Adding Water)", "Reason"],
                    "rows": [
                        ["Conductivity (κ)", "DECREASES ↓", "Fewer ions per unit volume (cm³)"],
                        ["Molar Conductivity (Λ_m)", "INCREASES ↑", "Total volume V rises more than κ drops (Λ_m = κV)"],
                        ["Strong Electrolyte Λ_m", "Linear rise vs √C (Debye-Hückel)", "Reduced inter-ionic attraction"],
                        ["Weak Electrolyte Λ_m", "Steep rise at low C (Ostwald)", "Degree of dissociation α rises sharply"],
                    ],
                },
                "trap": "Specific conductivity (κ) ALWAYS decreases on dilution for BOTH strong and weak electrolytes!",
            },
        ],
        "qa": [
            {"id": "qa_pe_1", "q": "What are the products of electrolysis of aqueous NaCl using inert Pt electrodes?", "a": "Cathode: H₂ gas (H₂O reduces over Na⁺); Anode: Cl₂ gas (due to overpotential of O₂); Solution becomes alkaline (NaOH)."},
        ],
    },
    {
        "id": "note_pc_kinetics", "subject_id": "physical_chem", "num": 10, "name": "Chemical Kinetics Graphs & Order Shortcuts", "high_yield": True, "source": "NCERT",
        "summary": "Zero vs First order linear plots, pseudo-first-order reactions & catalyst effect.",
        "sections": [
            {
                "title": "Zero Order vs First Order Comparison", "high_yield": True,
                "table": {
                    "headers": ["Feature", "Zero Order", "First Order"],
                    "rows": [
                        ["Linear Plot", "[A] vs t (slope = −k)", "log[A] vs t (slope = −k/2.303)"],
                        ["Half-life t½", "[A]₀ / (2k)  (∝ [A]₀)", "0.693 / k  (Independent of [A]₀ ★)"],
                        ["Completion Time", "Finite: t_100% = [A]₀ / k", "Never reaches 100% (asymptotic)"],
                        ["NCERT Example", "NH₃ decomposition on hot Pt", "All radioactive decays, H₂O₂ decomp."],
                    ],
                },
                "ncert": "Catalyst provides an alternate pathway with lower E_a; it NEVER changes ΔG, ΔH, or equilibrium constant K!",
            },
        ],
        "qa": [
            {"id": "qa_pk_1", "q": "Give two NCERT examples of Pseudo-First-Order reactions.", "a": "Acid hydrolysis of Ethyl acetate (excess H₂O) and inversion of Cane sugar (Sucrose + excess H₂O)."},
        ],
    },
    {
        "id": "note_ic_coord", "subject_id": "inorganic_chem", "num": 7, "name": "Coordination Compounds & CFT Mastery", "high_yield": True, "source": "NCERT",
        "summary": "Spectrochemical series, inner vs outer orbital complexes & colours.",
        "sections": [
            {
                "title": "Classic NCERT Complexes (Hybridisation & Magnetism)", "high_yield": True,
                "table": {
                    "headers": ["Complex", "Hybridisation", "Geometry", "Unpaired e⁻ (Magnetism)"],
                    "rows": [
                        ["[Ni(CN)₄]²⁻", "dsp²", "Square planar", "0 (Diamagnetic)"],
                        ["[NiCl₄]²⁻", "sp³", "Tetrahedral", "2 (Paramagnetic, 2.83 BM)"],
                        ["[Ni(CO)₄]", "sp³", "Tetrahedral", "0 (Diamagnetic, Ni⁰ = d¹⁰)"],
                        ["[Fe(CN)₆]⁴⁻", "d²sp³ (Inner)", "Octahedral", "0 (Diamagnetic)"],
                        ["[Fe(H₂O)₆]²⁺", "sp³d² (Outer)", "Octahedral", "4 (Paramagnetic, 4.90 BM)"],
                        ["[Co(NH₃)₆]³⁺", "d²sp³ (Inner)", "Octahedral", "0 (Diamagnetic)"],
                    ],
                },
                "trap": "[CoF₆]³⁻ is paramagnetic (sp³d², 4 unpaired e⁻) while [Co(NH₃)₆]³⁺ is diamagnetic (d²sp³, 0 unpaired e⁻)!",
            },
        ],
        "qa": [
            {"id": "qa_ico_1", "q": "Why is [Ti(H₂O)₆]³⁺ purple while [Sc(H₂O)₆]³⁺ is colourless?", "a": "Ti³⁺ has 3d¹ (undergoes t₂g → e_g d–d transition), whereas Sc³⁺ is 3d⁰ (no d-electrons for transition)."},
        ],
    },
    {
        "id": "note_ic_dblock", "subject_id": "inorganic_chem", "num": 6, "name": "d- & f-Block NCERT Exceptions", "high_yield": True, "source": "NCERT",
        "summary": "E° anomalies, melting point dip at Mn/Tc, and Lanthanoid contraction consequences.",
        "sections": [
            {
                "title": "Must-Remember d-Block Facts", "high_yield": True,
                "bullets": [
                    "Lowest enthalpy of atomisation in 3d series: Zinc (Zn — no unpaired d-electrons for metallic bonding).",
                    "Dip in melting point at Mn and Tc due to stable half-filled d⁵ core holding electrons tightly.",
                    "ONLY 3d metal with positive E°(M²⁺/M): Copper (+0.34 V) — cannot liberate H₂ from dilute acids!",
                    "Cr²⁺ (d⁴) is a strong REDUCING agent (becomes half-filled t₂g³ Cr³⁺), whereas Mn³⁺ (d⁴) is a strong OXIDISING agent (becomes half-filled d⁵ Mn²⁺)!",
                ],
                "trap": "Both Cr²⁺ and Mn³⁺ are d⁴ ions, yet Cr²⁺ is reducing while Mn³⁺ is strongly oxidising!",
            },
        ],
        "qa": [
            {"id": "qa_id_1", "q": "Why are Zirconium (Zr) and Hafnium (Hf) nearly identical in atomic radius and hard to separate?", "a": "Due to Lanthanoid Contraction — poor shielding by 14 inner 4f electrons pulls 5d valence shells inward."},
        ],
    },
    {
        "id": "note_oc_goc", "subject_id": "organic_chem", "num": 1, "name": "GOC Acid-Base & Stability Orders", "high_yield": True, "source": "NCERT",
        "summary": "All NCERT acidity, basicity, carbocation & alkene stability rules in one sheet.",
        "sections": [
            {
                "title": "Top Acidity & Basicity Comparisons", "high_yield": True,
                "bullets": [
                    "Acidity: RSO₃H > RCOOH > H₂CO₃ > Phenol > H₂O > ROH (Exception: CH₃OH > H₂O!) > HC≡CH > NH₃ > RH.",
                    "Nitrophenols acidity: p-Nitrophenol > o-Nitrophenol > m-Nitrophenol > Phenol (o-nitrophenol has intramolecular H-bond).",
                    "Halogenated acetic acids: CF₃COOH > CCl₃COOH > CHCl₂COOH > CH₂FCOOH > CH₂ClCOOH > HCOOH > CH₃COOH.",
                    "Aqueous amine basicity: Methyl (2° > 1° > 3° > NH₃); Ethyl (2° > 3° > 1° > NH₃); Aniline is weaker than NH₃ due to lone-pair resonance.",
                ],
                "trick": "Remember: NaHCO₃ effervescence (CO₂ gas) is given ONLY by acids stronger than H₂CO₃ (Carboxylic acids, Picric acid, Squaric acid — NOT plain Phenol!).",
            },
        ],
        "qa": [
            {"id": "qa_og_1", "q": "Why does Phenol NOT liberate CO₂ from NaHCO₃ whereas Picric acid does?", "a": "Phenol (pK_a ~10) is weaker than H₂CO₃ (pK_a ~6.4), while 3 strong –NO₂ groups make Picric acid (pK_a ~0.4) far stronger than H₂CO₃."},
        ],
    },
    {
        "id": "note_bot_photo", "subject_id": "botany", "num": 8, "name": "Photosynthesis C3 vs C4 High-Yield Table", "high_yield": True, "source": "NCERT",
        "summary": "Zero-error NCERT comparison of C3 and C4 pathways, Kranz anatomy & RuBisCO.",
        "sections": [
            {
                "title": "C3 vs C4 Plants Comparison (NCERT Exact)", "high_yield": True,
                "table": {
                    "headers": ["Feature", "C3 Plants (Wheat, Rice, Tomato)", "C4 Plants (Maize, Sugarcane, Sorghum)"],
                    "rows": [
                        ["Primary CO₂ Acceptor", "RuBP (5C) via RuBisCO", "PEP (3C) via PEPcase (Mesophyll)"],
                        ["First Stable Product", "3-PGA (3C)", "OAA (4C)"],
                        ["Kranz Anatomy", "Absent", "Present (Bundle sheath thick-walled, no grana)"],
                        ["Photorespiration", "High (wasteful)", "Negligible / Absent ★"],
                        ["Optimum Temp & ATP/Glu", "20–25°C · 18 ATP + 12 NADPH", "30–40°C · 30 ATP + 12 NADPH"],
                    ],
                },
                "ncert": "Bundle sheath cells of C4 plants are rich in RuBisCO but LACK PEPcase; Mesophyll cells have PEPcase but LACK RuBisCO!",
            },
        ],
        "qa": [
            {"id": "qa_bp_1", "q": "Why do C4 plants avoid photorespiration even at high temperature?", "a": "Malic acid decarboxylation pumps high CO₂ concentration directly around RuBisCO inside bundle sheath cells, suppressing its oxygenase activity."},
        ],
    },
    {
        "id": "note_zoo_imm", "subject_id": "zoology", "num": 11, "name": "Immunity, Antibodies & Human Diseases", "high_yield": True, "source": "NCERT",
        "summary": "Innate vs Acquired immunity, 4 barriers, Ig classes & NCERT disease vectors.",
        "sections": [
            {
                "title": "4 Barriers of Innate Immunity & Ig Functions", "high_yield": True,
                "table": {
                    "headers": ["Barrier / Ig", "NCERT Examples", "Key Role"],
                    "rows": [
                        ["Physical", "Skin, Mucus coating (respiratory/GI/urogenital)", "Blocks pathogen entry"],
                        ["Physiological", "Stomach HCl, Saliva, Tears", "Prevents microbial growth"],
                        ["Cellular", "PMNL (Neutrophils), Monocytes, NK cells, Macrophages", "Phagocytosis & lysis"],
                        ["Cytokine", "Interferons (from virus-infected cells)", "Protects non-infected cells from viruses ★"],
                        ["IgA / IgG / IgE", "Colostrum / Placenta / Mast cells", "Passive infant immunity & Allergy"],
                    ],
                },
                "trap": "Interferons are secreted by VIRUS-INFECTED cells to protect healthy neighbouring cells (NOT bacteria-infected cells)!",
            },
        ],
        "qa": [
            {"id": "qa_zi_1", "q": "Which cells act as the 'HIV factory' in an infected human body?", "a": "Macrophages continue producing virus particles and act as the HIV factory, while Helper T-lymphocytes (T_H) progressively decline."},
        ],
    },
]

# ==============================================================================
# 3. 12 EXTRA CLASSIC NAMED REACTIONS (Total 42 KaTeX Named Reactions!)
# ==============================================================================
EXTRA_NAMED_REACTIONS: list[dict[str, Any]] = [
    _rxn("rxn_claisen", "organic_chem", "Aldehydes, Ketones & Acids", "Claisen Condensation",
         r"2\,\text{RCH}_2\text{COOEt} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) EtONa / EtOH}} \text{RCH}_2\text{COCH(R)COOEt}\;(\beta\text{-keto ester})",
         "Ester with ≥2 α-hydrogens condenses in presence of strong alkoxide base to form β-keto ester.", ""),
    _rxn("rxn_haloform", "organic_chem", "Aldehydes, Ketones & Acids", "Haloform (Iodoform) Reaction",
         r"\text{R–CO–CH}_3 + 3\,\text{I}_2 + 4\,\text{NaOH} \longrightarrow \text{RCOONa} + \text{CHI}_3\!\downarrow\text{(Yellow)} + 3\,\text{NaI} + 3\,\text{H}_2\text{O}",
         "Given by methyl ketones (CH₃CO–), acetaldehyde, ethanol, and 2° methyl alcohols CH₃CH(OH)–.",
         trap="Esters (CH₃COOEt), amides, and acetic acid do NOT give positive iodoform test!"),
    _rxn("rxn_tishchenko", "organic_chem", "Aldehydes, Ketones & Acids", "Tishchenko Reaction",
         r"2\,\text{R–CHO} \xrightarrow{\text{Al(OEt)}_3} \text{R–COOCH}_2\text{R}\;\text{(Ester)}",
         "Modified Cannizzaro given by ALL aldehydes (with or without α-H) using aluminium alkoxide to yield esters.", ""),
    _rxn("rxn_cumene", "organic_chem", "Alcohols, Phenols & Ethers", "Cumene Process (Industrial Phenol)",
         r"\text{Ph–CH(CH}_3)_2 \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) O}_2} \text{Ph–OH (Phenol)} + \text{CH}_3\text{COCH}_3\;\text{(Acetone)}",
         "Most of the world's phenol & acetone are co-produced via cumene hydroperoxide rearrangement.", ""),
    _rxn("rxn_dow", "organic_chem", "Haloalkanes & Haloarenes", "Dow's Process (Chlorobenzene → Phenol)",
         r"\text{Ph–Cl} + \text{NaOH} \xrightarrow[\text{(ii) H}^+]{\text{623 K, 300 atm}} \text{Ph–OH} + \text{NaCl}",
         "High-temperature/pressure nucleophilic aromatic substitution proceeding via benzyne intermediate.", ""),
    _rxn("rxn_fittig", "organic_chem", "Haloalkanes & Haloarenes", "Fittig & Wurtz-Fittig Reactions",
         r"2\,\text{Ar–X} + 2\,\text{Na} \xrightarrow{\text{Dry Ether}} \text{Ar–Ar (Diphenyl)} \;\;|\;\; \text{Ar–X} + \text{R–X} + 2\,\text{Na} \to \text{Ar–R}",
         "Sodium-mediated coupling of aryl halides (Fittig) or aryl + alkyl halide (Wurtz-Fittig).", ""),
    _rxn("rxn_oxymerc", "organic_chem", "Alcohols, Phenols & Ethers", "Oxymercuration-Demercuration",
         r"\text{R–CH}=\text{CH}_2 \xrightarrow[\text{(ii) NaBH}_4 / \text{OH}^-]{\text{(i) Hg(OAc)}_2,\;\text{H}_2\text{O}} \text{R–CH(OH)–CH}_3\;\text{(Markovnikov)}",
         "Hydrates alkenes cleanly to Markovnikov alcohols with ZERO carbocation rearrangement!", ""),
    _rxn("rxn_birch_lindlar", "organic_chem", "Hydrocarbons", "Lindlar vs Birch Reduction of Alkynes",
         r"\text{R–C}\equiv\text{C–R'} \xrightarrow{\text{H}_2/\text{Pd–CaCO}_3\text{ (Lindlar)}} \textit{cis}\text{-Alkene} \;\;|\;\; \xrightarrow{\text{Na / liq. NH}_3\text{ (Birch)}} \textit{trans}\text{-Alkene}",
         "Stereoselective partial reduction: Lindlar gives syn (cis) addition; Birch gives anti (trans) addition!", ""),
    _rxn("rxn_gattermann", "organic_chem", "Amines", "Gattermann Reaction & Azo Coupling",
         r"\text{Ar–N}_2^+\text{Cl}^- \xrightarrow{\text{Cu / HCl}} \text{Ar–Cl} + \text{N}_2 \;\;|\;\; \text{Ar–N}_2^+ + \text{PhOH} \xrightarrow{\text{OH}^-} \text{Ar–N}=\text{N–C}_6\text{H}_4\text{OH}",
         "Gattermann uses Cu powder + HX; Azo coupling preserves N₂ to create bright coloured dyes!", ""),
    _rxn("rxn_grignard", "organic_chem", "Aldehydes, Ketones & Acids", "Grignard Addition to Carbonyls",
         r"\text{HCHO} \xrightarrow{\text{RMgX}} 1^\circ\text{ Alc} \;\;|\;\; \text{R'CHO} \to 2^\circ\text{ Alc} \;\;|\;\; \text{R'}_2\text{CO} \to 3^\circ\text{ Alc} \;\;|\;\; \text{CO}_2 \to \text{RCOOH}",
         "Dry ether is mandatory because RMgX reacts violently with any protic source (H₂O, ROH, NH₃) to give alkane R–H!", ""),
    _rxn("rxn_hall", "inorganic_chem", "d-Block & Metallurgy", "Hall-Héroult Process (Aluminium)",
         r"2\,\text{Al}_2\text{O}_3 + 3\,\text{C} \xrightarrow{\text{Na}_3\text{AlF}_6 / \text{CaF}_2,\;1173\text{ K}} 4\,\text{Al} + 3\,\text{CO}_2",
         "Cryolite (Na₃AlF₆) & Fluorspar (CaF₂) lower melting point of alumina and boost electrical conductivity.", ""),
    _rxn("rxn_thermite", "inorganic_chem", "d-Block & Metallurgy", "Goldschmidt Aluminothermic (Thermite)",
         r"\text{Fe}_2\text{O}_3 + 2\,\text{Al} \xrightarrow{\Delta} 2\,\text{Fe(l)} + \text{Al}_2\text{O}_3 \quad (\Delta H \ll 0)",
         "Highly exothermic reduction of Cr₂O₃, Mn₃O₄, or Fe₂O₃ using Al powder — used for welding railway tracks.", ""),
]
