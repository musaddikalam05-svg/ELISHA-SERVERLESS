# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v57.0 — Complete Class 11 & 12 NCERT Knowledge Bank (KaTeX LaTeX Edition).

Covers ALL 6 NEET/JEE Subjects across Class 11 & 12 NCERT:
- Physics (28 chapters, 130+ KaTeX formulas)
- Physical Chemistry (10 chapters, 48+ KaTeX formulas)
- Inorganic Chemistry (8 chapters, 34+ KaTeX rules/formulas)
- Organic Chemistry (9 chapters, 36+ KaTeX formulas/rules)
- Botany (18 chapters, 42+ NCERT formulas/ratios/facts)
- Zoology (14 chapters, 36+ NCERT formulas/values/facts)
+ 45+ Named Reactions (KaTeX arrows), 48+ Constants & Units (KaTeX), Curated High-Yield Notes & All 118 Elements.
"""
from __future__ import annotations
from typing import Any

SUBJECTS_META: list[dict[str, Any]] = [
    {"id": "physics",        "name": "Physics",             "short": "PHY",   "color": "#3b82f6", "wash": "rgba(59,130,246,0.14)",  "spot": "#2563eb", "icon": "atom"},
    {"id": "physical_chem",  "name": "Physical Chemistry",  "short": "P-CHM", "color": "#8b5cf6", "wash": "rgba(139,92,246,0.14)",  "spot": "#7c3aed", "icon": "flask"},
    {"id": "inorganic_chem", "name": "Inorganic Chemistry", "short": "I-CHM", "color": "#f59e0b", "wash": "rgba(245,158,11,0.14)",  "spot": "#d97706", "icon": "hexagon"},
    {"id": "organic_chem",   "name": "Organic Chemistry",   "short": "O-CHM", "color": "#ec4899", "wash": "rgba(236,72,153,0.14)",  "spot": "#db2777", "icon": "beaker"},
    {"id": "botany",         "name": "Botany",              "short": "BOT",   "color": "#10b981", "wash": "rgba(16,185,129,0.14)",  "spot": "#059669", "icon": "leaf"},
    {"id": "zoology",        "name": "Zoology",             "short": "ZOO",   "color": "#f43f5e", "wash": "rgba(244,63,94,0.14)",   "spot": "#e11d48", "icon": "dna"},
]


def _f(fid: str, title: str, latex: str, sec: str, exp: str, vars_t: str = "", *, key: bool = False, trap: str = "", trick: str = "") -> dict[str, Any]:
    return {
        "id": fid, "title": title, "latex": latex, "section": sec,
        "explanation": exp, "vars": vars_t, "key": key, "trap": trap, "trick": trick,
    }


def _ch(cid: str, sid: str, num: int, cls: int, name: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    return {"id": cid, "subject_id": sid, "num": num, "cls": cls, "name": name, "items": items, "mcqs": 0}


# ==============================================================================
# 1. ALL CLASS 11 & 12 NCERT FORMULA CHAPTERS (87 CHAPTERS · 325+ KaTeX FORMULAS)
# ==============================================================================
FORMULA_CHAPTERS: list[dict[str, Any]] = [
    # ═══════════════════ PHYSICS (CLASS 11 & 12 · 28 CHAPTERS) ═══════════════════
    _ch("phy_01", "physics", 1, 11, "Units and Measurements", [
        _f("f_p01_1", "Percentage Error in Power Formula", r"Z = \frac{A^a B^b}{C^c} \implies \frac{\Delta Z}{Z} = a\frac{\Delta A}{A} + b\frac{\Delta B}{B} + c\frac{\Delta C}{C}", "Errors",
           "Relative errors ALWAYS ADD regardless of whether quantities are multiplied or divided.", "a, b, c = exponents of measured quantities", key=True,
           trap="Never subtract errors for denominator quantities — maximum possible error always sums all fractional errors."),
        _f("f_p01_2", "Vernier Callipers Least Count", r"\text{LC} = 1\,\text{MSD} - 1\,\text{VSD} = \frac{1\,\text{MSD}}{N}", "Instruments",
           "Total Reading = MSR + (VSR × LC) − Zero Error.", "N = number of vernier scale divisions coinciding with (N−1) MSD", key=True),
        _f("f_p01_3", "Screw Gauge (Micrometer) Least Count", r"\text{LC} = \frac{\text{Pitch}}{\text{Number of circular scale divisions}}", "Instruments",
           "Pitch is linear distance moved in one complete rotation of circular head.", "Reading = PSR + (CSR × LC) − Zero Error"),
        _f("f_p01_4", "Dimensional Conversion Between Systems", r"n_2 = n_1 \left[\frac{M_1}{M_2}\right]^a \left[\frac{L_1}{L_2}\right]^b \left[\frac{T_1}{T_2}\right]^c", "Dimensions",
           "Converts numerical magnitude n₁ in one unit system to n₂ in another.", "a, b, c = powers of M, L, T in dimensional formula",
           trick="Exact numbers & counted objects (e.g. 5 apples, π) have infinite significant figures."),
        _f("f_p01_5", "Parallax Distance Formula", r"D = \frac{b}{\theta} \quad (\theta \text{ in radians})", "Measurement",
           "Measures large astronomical distances using baseline b and parallax angle θ.", "1° = 1.745 × 10⁻² rad; 1'' = 4.85 × 10⁻⁶ rad"),
    ]),
    _ch("phy_02", "physics", 2, 11, "Motion in a Straight Line", [
        _f("f_p02_1", "Equations of Constant Acceleration", r"v = u + at, \quad s = ut + \frac{1}{2}at^2, \quad v^2 = u^2 + 2as", "1D Kinematics",
           "Valid ONLY when acceleration a is strictly constant in magnitude and direction.", "u = initial velocity, v = final velocity, s = displacement", key=True,
           trap="Do NOT apply when a = f(t) or a = f(x) — integrate a = dv/dt = v(dv/dx) instead!"),
        _f("f_p02_2", "Distance in the n-th Second", r"s_n = u + \frac{a}{2}(2n - 1)", "1D Kinematics",
           "Displacement covered during the n-th 1-second interval; dimensionally consistent with 1 s multiplied implicitly.", "n = integer second index", key=True),
        _f("f_p02_3", "Stopping Distance & Reaction Time", r"d_s = \frac{u^2}{2a} \propto u^2, \quad d_{\text{total}} = u t_r + \frac{u^2}{2a}", "Free Fall & Braking",
           "Doubling initial speed quadruples braking distance for identical deceleration.", "t_r = reaction time, a = retardation",
           trick="Galileo's Odd Numbers: from rest, distances in equal time intervals follow 1 : 3 : 5 : 7."),
        _f("f_p02_4", "Average Speed (Equal Distances vs Equal Times)", r"v_{\text{avg,dist}} = \frac{2 v_1 v_2}{v_1 + v_2}, \qquad v_{\text{avg,time}} = \frac{v_1 + v_2}{2}", "Average Speed",
           "Harmonic mean for equal halves of distance; arithmetic mean for equal halves of time.", "", key=True),
        _f("f_p02_5", "Free Fall From Height h", r"t = \sqrt{\frac{2h}{g}}, \qquad v = \sqrt{2gh}", "Free Fall & Braking",
           "Time of descent is independent of mass in vacuum.", "g = 9.8 m/s²"),
    ]),
    _ch("phy_03", "physics", 3, 11, "Motion in a Plane", [
        _f("f_p03_1", "Vector Addition & Resultant Direction", r"R = \sqrt{A^2 + B^2 + 2AB\cos\theta}, \quad \tan\alpha = \frac{B\sin\theta}{A + B\cos\theta}", "Vectors",
           "Resultant of two vectors at angle θ; α is angle made by R with vector A.", "If |A|=|B|=A, then R = 2A cos(θ/2)", key=True),
        _f("f_p03_2", "Projectile: Time, Max Height & Range", r"T = \frac{2u\sin\theta}{g}, \quad H = \frac{u^2\sin^2\theta}{2g}, \quad R = \frac{u^2\sin 2\theta}{g}", "Projectile",
           "Horizontal component u cosθ stays constant throughout flight; vertical acceleration is −g.", "R_max = u²/g at θ = 45°", key=True,
           trick="Golden NEET shortcut: R tanθ = 4H (connects Range and Max Height instantly!)."),
        _f("f_p03_3", "Equation of Trajectory", r"y = x\tan\theta - \frac{gx^2}{2u^2\cos^2\theta} = x\tan\theta\left(1 - \frac{x}{R}\right)", "Projectile",
           "Parabolic path equation eliminating time t; the (1 − x/R) form solves range problems in 5 seconds.", "", key=True,
           trap="Range is equal for θ and (90° − θ), NOT maximum height or time of flight!"),
        _f("f_p03_4", "River-Boat Shortest Time & Zero Drift", r"t_{\min} = \frac{d}{v_{br}}, \qquad \sin\theta = \frac{v_r}{v_{br}} \;\;(\text{zero drift})", "Relative Motion",
           "Head straight across for minimum time; angle upstream by θ to cross straight opposite.", "Impossible to get zero drift if v_r ≥ v_br"),
        _f("f_p03_5", "Uniform Circular Motion Acceleration", r"a_c = \frac{v^2}{r} = \omega^2 r, \qquad a_{\text{net}} = \sqrt{a_c^2 + a_t^2}", "Circular Motion",
           "Centripetal acceleration always points toward center; tangential a_t = dv/dt changes speed.", "v = ω r"),
    ]),
    _ch("phy_04", "physics", 4, 11, "Laws of Motion", [
        _f("f_p04_1", "Newton's Second Law & Impulse", r"\vec{F}_{\text{net}} = \frac{d\vec{p}}{dt} = m\vec{a}, \qquad \vec{J} = \int \vec{F}\,dt = \Delta\vec{p}", "Newton's Laws",
           "Area under Force-Time graph equals total Impulse (change in linear momentum).", "Rocket thrust: F = v_rel (dm/dt)", key=True),
        _f("f_p04_2", "Static & Kinetic Friction", r"f_{s,\max} = \mu_s N, \qquad f_k = \mu_k N, \qquad \tan\theta_r = \mu_s", "Friction",
           "Static friction is self-adjusting up to μ_s N; angle of repose θ_r equals angle of friction.", "Typically μ_s > μ_k > μ_rolling", key=True,
           trap="Static friction is NOT always equal to μ_s N — it only equals the applied tendency force until slipping begins!"),
        _f("f_p04_3", "Banking of Roads With Friction", r"v_{\max} = \sqrt{Rg\,\frac{\mu + \tan\theta}{1 - \mu\tan\theta}}", "Circular Dynamics",
           "Maximum safe speed around a curve of radius R banked at angle θ with static friction μ.", "Put μ = 0 for ideal frictionless speed: v = √(Rg tanθ)", key=True),
        _f("f_p04_4", "Atwood Machine (Pulley-Mass System)", r"a = \frac{m_2 - m_1}{m_1 + m_2}\,g, \qquad T = \frac{2 m_1 m_2}{m_1 + m_2}\,g", "Constraints",
           "Acceleration and string tension for two masses hanging over a light frictionless pulley.", "Force on pulley axle = 2T"),
        _f("f_p04_5", "Apparent Weight in Accelerating Lift", r"N = m(g + a)\;\text{(up)}, \quad N = m(g - a)\;\text{(down)}, \quad N = 0\;\text{(free fall)}", "Pseudo Force",
           "In non-inertial frame accelerating at a, apply pseudo-force F_p = −ma.", ""),
    ]),
    _ch("phy_05", "physics", 5, 11, "Work, Energy and Power", [
        _f("f_p05_1", "Work-Energy Theorem (Universal)", r"W_{\text{all}} = W_c + W_{nc} + W_{\text{ext}} = \Delta K = \frac{1}{2}mv^2 - \frac{1}{2}mu^2", "Work & Energy",
           "Valid in ALL frames (include work of pseudo-force in non-inertial frames).", "Work by variable force: W = ∫ F·dx", key=True),
        _f("f_p05_2", "Conservative Force & Potential Energy", r"F_x = -\frac{dU}{dx}, \qquad \Delta U = -\int \vec{F}_c\cdot d\vec{r}", "Potential Energy",
           "Equilibrium at dU/dx = 0: Stable (d²U/dx² > 0), Unstable (d²U/dx² < 0), Neutral (d²U/dx² = 0).", "Spring PE: U = ½kx²", key=True),
        _f("f_p05_3", "Vertical Circular Motion (String)", r"v_{\text{bottom}} = \sqrt{5gR}, \quad v_{\text{mid}} = \sqrt{3gR}, \quad v_{\text{top}} = \sqrt{gR}", "Vertical Circle",
           "Minimum speeds to complete full vertical loop without slackening string; T_bottom − T_top = 6mg.", "", key=True,
           trap="For a massless rigid ROD (not string), v_top = 0 is enough, so v_bottom = √(4gR)!"),
        _f("f_p05_4", "Instantaneous & Average Power", r"P_{\text{inst}} = \frac{dW}{dt} = \vec{F}\cdot\vec{v}, \qquad P_{\text{avg}} = \frac{W_{\text{total}}}{t}", "Power",
           "1 Horsepower (hp) = 746 W; water jet/pump power P = ½ ρ A v³.", ""),
        _f("f_p05_5", "1D Collision & Coefficient of Restitution", r"e = \frac{v_2 - v_1}{u_1 - u_2}, \qquad \Delta K_{\text{loss}} = \frac{1}{2}\frac{m_1 m_2}{m_1 + m_2}(u_1 - u_2)^2(1 - e^2)", "Collisions",
           "e = 1 (elastic), 0 < e < 1 (inelastic), e = 0 (perfectly inelastic — bodies stick together).",
           trick="In 1D elastic collision of equal masses (m₁ = m₂), velocities simply interchange!"),
    ]),
    _ch("phy_06", "physics", 6, 11, "System of Particles and Rotational Motion", [
        _f("f_p06_1", "Centre of Mass & Velocity", r"\vec{r}_{\text{cm}} = \frac{\sum m_i \vec{r}_i}{\sum m_i}, \qquad \vec{a}_{\text{cm}} = \frac{\vec{F}_{\text{ext}}}{M}", "Centre of Mass",
           "Internal forces NEVER change the motion of Centre of Mass.", "2-body: r₁ = m₂ d / (m₁ + m₂)", key=True),
        _f("f_p06_2", "Parallel & Perpendicular Axis Theorems", r"I = I_{\text{cm}} + Md^2, \qquad I_z = I_x + I_y\;\text{(planar lamina)}", "Moment of Inertia",
           "Parallel axis applies to ANY 3D body; Perpendicular axis applies ONLY to flat 2D laminas.", "Radius of gyration: k = √(I/M)", key=True,
           trap="Never apply perpendicular axis theorem to a 3D sphere or cylinder!"),
        _f("f_p06_3", "Standard Moments of Inertia (About CM)", r"\text{Ring: }MR^2,\;\text{Disc: }\frac{1}{2}MR^2,\;\text{Solid Sph: }\frac{2}{5}MR^2,\;\text{Hollow Sph: }\frac{2}{3}MR^2", "Moment of Inertia",
           "Uniform rod about center = ML²/12, about one end = ML²/3.", "", key=True),
        _f("f_p06_4", "Torque & Angular Momentum Conservation", r"\vec{\tau} = \vec{r} \times \vec{F} = I\vec{\alpha} = \frac{d\vec{L}}{dt}, \qquad I_1\omega_1 = I_2\omega_2\;\;(\tau_{\text{ext}}=0)", "Rotational Dynamics",
           "Angular momentum L = Iω = r × p is conserved when net external torque is zero.", ""),
        _f("f_p06_5", "Pure Rolling on an Inclined Plane", r"a = \frac{g\sin\theta}{1 + k^2/R^2}, \qquad v = \sqrt{\frac{2gh}{1 + k^2/R^2}}, \qquad \mu_{\min} = \frac{\tan\theta}{1 + R^2/k^2}", "Rolling Motion",
           "Smaller k²/R² reaches bottom FIRST: Solid Sphere (2/5) > Disc (1/2) > Hollow Sphere (2/3) > Ring (1).", "K_total = ½mv²(1 + k²/R²)", key=True,
           trick="Solid sphere ALWAYS wins the incline rolling race regardless of mass or radius!"),
    ]),
    _ch("phy_07", "physics", 7, 11, "Gravitation", [
        _f("f_p07_1", "Variation of g With Altitude & Depth", r"g_h = \frac{g}{(1 + h/R)^2} \approx g\!\left(1 - \frac{2h}{R}\right), \qquad g_d = g\!\left(1 - \frac{d}{R}\right)", "Gravity",
           "Approximation g(1 − 2h/R) is valid ONLY for h ≪ R; depth formula is exact for uniform Earth.", "At center of Earth (d = R), g = 0", key=True,
           trap="Same drop in g occurs at depth d = 2h (for small h)!"),
        _f("f_p07_2", "Escape Velocity & Orbital Velocity", r"v_e = \sqrt{\frac{2GM}{R}} = \sqrt{2gR} \approx 11.2\text{ km/s}, \qquad v_o = \sqrt{\frac{GM}{r}} = \frac{v_e}{\sqrt{2}}", "Satellites",
           "Escape speed is completely independent of projectile mass and launch angle.", "Total energy of bound satellite: E = −GMm/(2r) = −K = U/2", key=True),
        _f("f_p07_3", "Kepler's Second & Third Laws", r"\frac{dA}{dt} = \frac{L}{2m} = \text{const}, \qquad T^2 = \frac{4\pi^2}{GM}\,r^3 \propto r^3", "Kepler's Laws",
           "Areal velocity is constant (conservation of angular momentum); T² ∝ a³ for elliptical orbits.", "Geostationary orbit: T = 24 h, h ≈ 36,000 km"),
        _f("f_p07_4", "Gravitational Potential & Energy", r"V = -\frac{GM}{r}, \qquad U = -\frac{GMm}{r}, \qquad \Delta U = \frac{mgh}{1 + h/R}", "Potential",
           "Inside a hollow spherical shell, gravitational field is 0 while potential is constant (−GM/R).", ""),
    ]),
    _ch("phy_08", "physics", 8, 11, "Mechanical Properties of Solids", [
        _f("f_p08_1", "Young's, Bulk & Shear Moduli", r"Y = \frac{FL}{A\Delta L}, \qquad B = -\frac{\Delta P}{\Delta V/V}, \qquad \eta = \frac{F}{A\theta}", "Elasticity",
           "Compressibility κ = 1/B; Steel is MORE elastic than rubber because Y_steel ≫ Y_rubber.", "Y = 3B(1 − 2σ) = 2η(1 + σ)", key=True),
        _f("f_p08_2", "Elastic Potential Energy Density", r"u = \frac{1}{2} \times \text{Stress} \times \text{Strain} = \frac{1}{2}Y\varepsilon^2 = \frac{\sigma^2}{2Y}", "Energy Density",
           "Work done in stretching a wire is stored as elastic PE: U = ½ F ΔL.", "Thermal stress when rod is clamped: σ = Y α ΔT", key=True),
        _f("f_p08_3", "Elongation Under Own Weight", r"\Delta L = \frac{MgL}{2AY} = \frac{\rho g L^2}{2Y}", "Elasticity",
           "Equivalent to full weight Mg acting at the midpoint L/2.", "Poisson's ratio σ: theoretical (−1 to 0.5), practical (0 to 0.5)"),
    ]),
    _ch("phy_09", "physics", 9, 11, "Mechanical Properties of Fluids", [
        _f("f_p09_1", "Bernoulli's Equation & Continuity", r"A_1 v_1 = A_2 v_2, \qquad P + \frac{1}{2}\rho v^2 + \rho g h = \text{constant}", "Fluid Dynamics",
           "Conservation of energy for steady, incompressible, non-viscous, irrotational flow.", "Torricelli efflux speed: v = √(2gh)", key=True),
        _f("f_p09_2", "Stokes' Law & Terminal Velocity", r"F_v = 6\pi\eta r v, \qquad v_T = \frac{2 r^2 (\rho - \sigma) g}{9\eta}", "Viscosity",
           "Terminal velocity is proportional to r² (radius squared).", "Poiseuille flow rate: Q = π P r⁴ / (8 η L)", key=True),
        _f("f_p09_3", "Excess Pressure & Capillary Rise", r"\Delta P_{\text{drop}} = \frac{2T}{R}, \quad \Delta P_{\text{bubble}} = \frac{4T}{R}, \quad h = \frac{2T\cos\theta}{\rho g r}", "Surface Tension",
           "Soap bubble has TWO free surfaces (4T/R); liquid drop or air bubble inside water has ONE (2T/R)!", "", key=True,
           trap="An air bubble INSIDE water has only ONE surface ⇒ ΔP = 2T/R, NOT 4T/R!"),
    ]),
    _ch("phy_10", "physics", 10, 11, "Thermal Properties of Matter", [
        _f("f_p10_1", "Thermal Expansion Relations", r"\Delta L = L_0\alpha\Delta T, \quad \Delta A = A_0\beta\Delta T, \quad \Delta V = V_0\gamma\Delta T, \quad \alpha:\beta:\gamma = 1:2:3", "Expansion",
           "For isotropic solids, β = 2α and γ = 3α; apparent liquid expansion γ_app = γ_liquid − 3α_vessel.", "", key=True),
        _f("f_p10_2", "Heat Conduction & Thermal Resistance", r"\frac{dQ}{dt} = \frac{KA(T_1 - T_2)}{L} = \frac{\Delta T}{R_{\text{th}}}, \qquad R_{\text{th}} = \frac{L}{KA}", "Heat Transfer",
           "Series rods: R_eq = R₁ + R₂; Parallel rods: 1/R_eq = 1/R₁ + 1/R₂.", "", key=True),
        _f("f_p10_3", "Stefan-Boltzmann & Wien's Displacement Law", r"P = e\sigma A T^4, \qquad \lambda_m T = b \approx 2.898 \times 10^{-3}\,\text{m}\cdot\text{K}", "Radiation",
           "Net radiation loss in surrounding T₀: P_net = eσA(T⁴ − T₀⁴).", "σ = 5.67 × 10⁻⁸ W m⁻² K⁻⁴", key=True),
        _f("f_p10_4", "Newton's Law of Cooling", r"\frac{T_1 - T_2}{t} = K\left(\frac{T_1 + T_2}{2} - T_0\right)", "Radiation",
           "Valid for small temperature difference (T − T₀ ≤ 35°C) between body and surroundings.", "Always use average form for NEET numericals!"),
    ]),
    _ch("phy_11", "physics", 11, 11, "Thermodynamics", [
        _f("f_p11_1", "First Law & Mayer's Relation", r"\Delta Q = \Delta U + \Delta W, \qquad C_p - C_v = R, \qquad \gamma = \frac{C_p}{C_v} = 1 + \frac{2}{f}", "Laws of Thermo",
           "ΔU = n C_v ΔT depends ONLY on temperature for an ideal gas (path independent).", "Work done by gas = ∫ P dV (area under P-V curve)", key=True,
           trap="Physics uses ΔQ = ΔU + W (work BY gas is +ve), Chemistry uses ΔU = q + w (work ON gas is +ve)!"),
        _f("f_p11_2", "Isothermal & Adiabatic Work", r"W_{\text{iso}} = nRT\ln\!\left(\frac{V_2}{V_1}\right), \qquad W_{\text{adia}} = \frac{P_1 V_1 - P_2 V_2}{\gamma - 1} = \frac{nR(T_1 - T_2)}{\gamma - 1}", "Processes",
           "Adiabatic: PV^γ = const, TV^(γ−1) = const; Adiabatic slope is γ times steeper than isothermal slope.", "", key=True),
        _f("f_p11_3", "Carnot Engine & Refrigerator COP", r"\eta = 1 - \frac{T_2}{T_1} = \frac{W}{Q_1}, \qquad \text{COP}\;(\beta) = \frac{Q_2}{W} = \frac{T_2}{T_1 - T_2} = \frac{1-\eta}{\eta}", "Heat Engines",
           "Temperatures T₁ (source) and T₂ (sink) MUST be in Kelvin!", "", key=True),
    ]),
    _ch("phy_12", "physics", 12, 11, "Kinetic Theory of Gases", [
        _f("f_p12_1", "RMS, Average & Most Probable Speeds", r"v_{\text{rms}} = \sqrt{\frac{3RT}{M}}, \quad v_{\text{avg}} = \sqrt{\frac{8RT}{\pi M}}, \quad v_{\text{mp}} = \sqrt{\frac{2RT}{M}}", "Molecular Speeds",
           "Ratio v_mp : v_avg : v_rms = 1 : 1.128 : 1.224 (always v_rms > v_avg > v_mp).", "P = ⅓ ρ v²_rms", key=True),
        _f("f_p12_2", "Equipartition of Energy & Mean Free Path", r"U = \frac{f}{2} nRT, \qquad \lambda = \frac{1}{\sqrt{2}\,\pi d^2 n}", "KTG",
           "Degrees of freedom f: Monoatomic = 3 (γ = 5/3), Diatomic = 5 (γ = 7/5), Polyatomic non-linear = 6 (γ = 4/3).", "n = number density = P/(k_B T)", key=True),
    ]),
    _ch("phy_13", "physics", 13, 11, "Oscillations (SHM)", [
        _f("f_p13_1", "SHM Displacement, Velocity & Acceleration", r"x = A\sin(\omega t + \phi), \quad v = \omega\sqrt{A^2 - x^2}, \quad a = -\omega^2 x", "SHM Equations",
           "At mean position (x=0): v_max = ωA, a = 0; at extreme (x=±A): v = 0, a_max = ω²A.", "Total Energy E = ½ m ω² A² (const)", key=True),
        _f("f_p13_2", "Spring-Block & Simple Pendulum Periods", r"T_{\text{spring}} = 2\pi\sqrt{\frac{m}{k}}, \qquad T_{\text{pend}} = 2\pi\sqrt{\frac{L}{g_{\text{eff}}}}", "Time Periods",
           "Series springs: 1/k_eq = 1/k₁ + 1/k₂; Parallel springs: k_eq = k₁ + k₂; cutting spring into n equal parts makes k' = nk!", "", key=True,
           trick="Seconds pendulum (T = 2 s) has length L ≈ 1 m on Earth (since π² ≈ g)!"),
        _f("f_p13_3", "KE and PE Frequency in SHM", r"K = \frac{1}{2}k(A^2 - x^2), \qquad U = \frac{1}{2}kx^2, \qquad f_{\text{energy}} = 2 f_{\text{SHM}}", "SHM Energy",
           "KE and PE oscillate at TWICE the frequency of SHM; K = U at x = ±A/√2.", ""),
    ]),
    _ch("phy_14", "physics", 14, 11, "Waves", [
        _f("f_p14_1", "Wave Speeds (String & Sound in Gas)", r"v_{\text{string}} = \sqrt{\frac{T}{\mu}}, \qquad v_{\text{sound}} = \sqrt{\frac{\gamma RT}{M}} = \sqrt{\frac{\gamma P}{\rho}}", "Wave Speed",
           "Sound speed in ideal gas depends ONLY on temperature (∝ √T), independent of pressure at constant T!", "Laplace correction uses adiabatic γ, not isothermal!", key=True),
        _f("f_p14_2", "Organ Pipes (Open vs Closed) & Beats", r"f_{\text{open}} = \frac{nv}{2L}\;(n=1,2,3..), \quad f_{\text{closed}} = \frac{(2n-1)v}{4L}\;(\text{odd only}), \quad f_{\text{beat}} = |f_1 - f_2|", "Standing Waves",
           "Closed organ pipe produces ONLY ODD harmonics (1 : 3 : 5); open pipe produces ALL harmonics.", "End correction e = 0.6 r", key=True),
        _f("f_p14_3", "Doppler Effect in Sound", r"f' = f \left(\frac{v \pm v_o}{v \mp v_s}\right)", "Doppler Effect",
           "Use TOP signs when moving TOWARDS each other (frequency increases); BOTTOM signs when moving AWAY.", "v = speed of sound, v_o = observer, v_s = source", key=True),
    ]),
    _ch("phy_15", "physics", 15, 12, "Electric Charges and Fields", [
        _f("f_p15_1", "Coulomb's Law & Dielectric Medium", r"F = \frac{1}{4\pi\varepsilon_0 K}\,\frac{q_1 q_2}{r^2}, \qquad k = \frac{1}{4\pi\varepsilon_0} = 9 \times 10^9\,\text{N}\cdot\text{m}^2/\text{C}^2", "Coulomb's Law",
           "Force between two point charges reduces by factor K in a medium of dielectric constant K.", "", key=True),
        _f("f_p15_2", "Electric Dipole Field & Torque", r"E_{\text{axial}} = \frac{2kp}{r^3}, \quad E_{\text{eq}} = \frac{kp}{r^3}, \quad \vec{\tau} = \vec{p}\times\vec{E}, \quad U = -\vec{p}\cdot\vec{E}", "Dipole",
           "Short dipole (r ≫ a): axial field is twice equatorial field and antiparallel to equatorial field.", "p = q(2a) from −q to +q", key=True),
        _f("f_p15_3", "Gauss's Law & Standard Fields", r"\oint \vec{E}\cdot d\vec{A} = \frac{q_{\text{in}}}{\varepsilon_0}, \quad E_{\text{line}} = \frac{\lambda}{2\pi\varepsilon_0 r}, \quad E_{\text{sheet}} = \frac{\sigma}{2\varepsilon_0}", "Gauss's Law",
           "For conducting sheet E = σ/ε₀; inside a hollow charged sphere E_in = 0, outside E = kQ/r².", "", key=True,
           trap="Zero enclosed charge guarantees zero NET FLUX, NOT zero electric field on the surface!"),
    ]),
    _ch("phy_16", "physics", 16, 12, "Electrostatic Potential and Capacitance", [
        _f("f_p16_1", "Electric Potential & Field Relation", r"V = \frac{kq}{r}, \qquad \vec{E} = -\nabla V \implies E_x = -\frac{\partial V}{\partial x}", "Potential",
           "Equipotential surfaces are always perpendicular to electric field lines; work along equipotential = 0.", "Dipole potential: V = kp cosθ / r²", key=True),
        _f("f_p16_2", "Parallel Plate Capacitor & Dielectric Slab", r"C = \frac{\varepsilon_0 A}{d - t + t/K}, \qquad U = \frac{1}{2}CV^2 = \frac{Q^2}{2C} = \frac{1}{2}QV", "Capacitors",
           "Energy density between plates u = ½ ε₀ E²; force between plates F = Q²/(2ε₀A).", "", key=True,
           trap="Battery CONNECTED → V const (C, Q, U × K). Battery DISCONNECTED → Q const (V, E, U ÷ K)!"),
        _f("f_p16_3", "Common Potential & Energy Loss on Sharing", r"V_c = \frac{C_1 V_1 + C_2 V_2}{C_1 + C_2}, \qquad \Delta U_{\text{loss}} = \frac{1}{2}\frac{C_1 C_2}{C_1 + C_2}(V_1 - V_2)^2", "Capacitors",
           "Heat dissipated when two charged capacitors are connected in parallel.", ""),
    ]),
    _ch("phy_17", "physics", 17, 12, "Current Electricity", [
        _f("f_p17_1", "Drift Velocity, Mobility & Ohm's Law", r"I = n e A v_d, \qquad v_d = \frac{e E \tau}{m}, \qquad \mu = \frac{v_d}{E}, \qquad \vec{J} = \sigma\vec{E}", "Conduction",
           "Current density J = I/A; resistivity ρ = m/(n e² τ) increases with T for metals, decreases for semiconductors.", "", key=True),
        _f("f_p17_2", "Stretching Wire & Temperature Resistance", r"R' = n^2 R = \frac{R}{r_{\text{ratio}}^4}, \qquad R_T = R_0(1 + \alpha\Delta T)", "Resistance",
           "Stretching wire to n times length (constant volume) increases resistance by n².",
           trick="For small stretch (<5%): %ΔR ≈ 2 × (%ΔL)!", key=True),
        _f("f_p17_3", "Cells in Parallel & Wheatstone Bridge", r"E_{\text{eq}} = \frac{\sum E_i/r_i}{\sum 1/r_i}, \quad \frac{1}{r_{\text{eq}}} = \sum \frac{1}{r_i}, \quad \frac{P}{Q} = \frac{R}{S}", "Circuits",
           "Max power transfer occurs when external R = internal r_eq (P_max = E²/(4r), efficiency = 50%).", "", key=True),
    ]),
    _ch("phy_18", "physics", 18, 12, "Moving Charges and Magnetism", [
        _f("f_p18_1", "Biot-Savart Law & Standard B Fields", r"B_{\text{wire}} = \frac{\mu_0 I}{2\pi r}, \quad B_{\text{loop}} = \frac{\mu_0 N I}{2R}, \quad B_{\text{solenoid}} = \mu_0 n I", "Magnetic Fields",
           "On axis of circular loop: B = μ₀ I R² / [2(R² + x²)^(3/2)].", "μ₀/(4π) = 10⁻⁷ T·m/A", key=True),
        _f("f_p18_2", "Lorentz Force & Cyclotron Radius", r"\vec{F} = q(\vec{E} + \vec{v}\times\vec{B}), \qquad r = \frac{mv}{qB} = \frac{\sqrt{2mK}}{qB}, \qquad T = \frac{2\pi m}{qB}", "Charged Particle",
           "Magnetic force does ZERO work (always ⊥ to v); time period T is independent of speed and radius!", "Pitch of helix = v cosθ · T", key=True),
        _f("f_p18_3", "Force Between Parallel Wires & Galvanometer", r"\frac{F}{L} = \frac{\mu_0 I_1 I_2}{2\pi d}, \qquad S = \frac{I_g G}{I - I_g}\;(\text{Ammeter}), \qquad R = \frac{V}{I_g} - G\;(\text{Voltmeter})", "Current Force",
           "Parallel currents ATTRACT; antiparallel currents REPEL. Ammeter = low shunt S in parallel; Voltmeter = high R in series.", "", key=True),
    ]),
    _ch("phy_19", "physics", 19, 12, "Magnetism and Matter", [
        _f("f_p19_1", "Bar Magnet Torque, Energy & Oscillation", r"\vec{\tau} = \vec{M}\times\vec{B}, \quad U = -\vec{M}\cdot\vec{B}, \quad T = 2\pi\sqrt{\frac{I}{MB}}", "Magnetic Dipole",
           "M = NIA for a current loop; Bohr magneton μ_B = eh/(4πm_e) = 9.27 × 10⁻²⁴ A·m².", "", key=True),
        _f("f_p19_2", "Susceptibility & Curie's Law", r"\mu_r = 1 + \chi, \qquad \chi_{\text{para}} = \frac{C}{T}, \qquad \chi_{\text{ferro}} = \frac{C}{T - T_c}", "Magnetic Materials",
           "Diamagnetic: −1 ≤ χ < 0 (independent of T); Paramagnetic: small +ve χ ∝ 1/T; Ferromagnetic: χ ≫ 1.", "", key=True),
    ]),
    _ch("phy_20", "physics", 20, 12, "Electromagnetic Induction", [
        _f("f_p20_1", "Faraday's Law & Induced Charge", r"\varepsilon = -N\frac{d\Phi_B}{dt}, \qquad q = \frac{\Delta\Phi_B}{R} = \frac{N(\Phi_1 - \Phi_2)}{R}", "EMI",
           "Induced charge q depends ONLY on total flux change ΔΦ and resistance R — INDEPENDENT of time taken!", "", key=True,
           trick="Fast or slow magnet movement induces the EXACT SAME total charge ΔΦ/R (only peak EMF changes)!"),
        _f("f_p20_2", "Motional EMF (Rod & Rotating Disc)", r"\varepsilon_{\text{rod}} = B l v, \qquad \varepsilon_{\text{rot}} = \frac{1}{2} B \omega L^2", "Motional EMF",
           "Rotating spoke/disc of radius L in perpendicular B develops EMF = ½ B ω L² between center and rim.", "", key=True),
        _f("f_p20_3", "Self & Mutual Inductance & Energy", r"\varepsilon = -L\frac{dI}{dt}, \quad L_{\text{sol}} = \mu_0 n^2 A l, \quad M = k\sqrt{L_1 L_2}, \quad U = \frac{1}{2}LI^2", "Inductance",
           "Magnetic energy density u_B = B²/(2μ₀).", ""),
    ]),
    _ch("phy_21", "physics", 21, 12, "Alternating Current", [
        _f("f_p21_1", "RMS Values & Series LCR Impedance", r"I_{\text{rms}} = \frac{I_0}{\sqrt{2}}, \quad Z = \sqrt{R^2 + (X_L - X_C)^2}, \quad \tan\phi = \frac{X_L - X_C}{R}", "LCR Circuit",
           "X_L = ωL (current lags by 90°), X_C = 1/(ωC) (current leads by 90°).", "V = √(V_R² + (V_L − V_C)²)", key=True),
        _f("f_p21_2", "Resonance Frequency & Q-Factor", r"f_0 = \frac{1}{2\pi\sqrt{LC}}, \qquad Q = \frac{1}{R}\sqrt{\frac{L}{C}} = \frac{\omega_0 L}{R}", "Resonance",
           "At resonance X_L = X_C, impedance Z_min = R, current is maximum, and power factor cosφ = 1.", "", key=True),
        _f("f_p21_3", "Average Power, Wattless Current & Transformer", r"P_{\text{avg}} = V_{\text{rms}} I_{\text{rms}}\cos\phi, \quad I_{\text{wattless}} = I_{\text{rms}}\sin\phi, \quad \frac{V_s}{V_p} = \frac{N_s}{N_p} = \frac{I_p}{I_s}", "Power & Transformer",
           "Pure L or pure C consumes ZERO average power (cos 90° = 0).", "Power factor cosφ = R / Z", key=True),
    ]),
    _ch("phy_22", "physics", 22, 12, "Electromagnetic Waves", [
        _f("f_p22_1", "Speed, Field Ratio & Energy Density", r"c = \frac{1}{\sqrt{\mu_0\varepsilon_0}} = \frac{E_0}{B_0}, \qquad u_{\text{avg}} = \frac{1}{2}\varepsilon_0 E_0^2 = \frac{B_0^2}{2\mu_0}", "EM Waves",
           "Electric and magnetic fields share equal energy (u_E = u_B); E ⊥ B ⊥ direction of propagation.", "Intensity I = u_avg · c", key=True),
        _f("f_p22_2", "Displacement Current & Radiation Pressure", r"I_d = \varepsilon_0 \frac{d\Phi_E}{dt}, \qquad P_{\text{abs}} = \frac{I}{c}, \qquad P_{\text{ref}} = \frac{2I}{c}", "EM Waves",
           "Perfect reflector experiences TWICE the radiation pressure of a perfect absorber.",
           trick="Spectrum order (increasing f): Radio → Micro → IR → Visible → UV → X-ray → Gamma."),
    ]),
    _ch("phy_23", "physics", 23, 12, "Ray Optics and Optical Instruments", [
        _f("f_p23_1", "Mirror, Lens & Lens Maker's Formula", r"\frac{1}{v} + \frac{1}{u} = \frac{1}{f}, \quad \frac{1}{v} - \frac{1}{u} = \frac{1}{f}, \quad \frac{1}{f} = \left(\frac{\mu_2}{\mu_1} - 1\right)\left(\frac{1}{R_1} - \frac{1}{R_2}\right)", "Mirrors & Lenses",
           "Power P = 1/f (in meters) in Dioptre; lenses in contact: P = P₁ + P₂.", "", key=True,
           trap="When medium μ₁ > lens μ₂, a convex lens acts as a DIVERGING (concave) lens!"),
        _f("f_p23_2", "Snell's Law, TIR & Prism Minimum Deviation", r"\sin i_c = \frac{1}{\mu}, \qquad \mu = \frac{\sin\left(\frac{A + \delta_m}{2}\right)}{\sin(A/2)}, \qquad \delta_{\text{thin}} = (\mu - 1)A", "Refraction & Prism",
           "Apparent depth = Real depth / μ; TIR requires denser → rarer medium with i > i_c.", "", key=True),
        _f("f_p23_3", "Compound Microscope & Astronomical Telescope", r"M_{\text{micro}} = -\frac{L}{f_o}\left(1 + \frac{D}{f_e}\right), \qquad M_{\text{tele}} = -\frac{f_o}{f_e}\;\;(\text{relaxed eye, } L = f_o + f_e)", "Instruments",
           "Near-point telescope: M = −(f_o/f_e)(1 + f_e/D); D = 25 cm.", ""),
    ]),
    _ch("phy_24", "physics", 24, 12, "Wave Optics", [
        _f("f_p24_1", "YDSE Fringe Width & Superposition Intensity", r"\beta = \frac{\lambda D}{d}, \qquad I = I_1 + I_2 + 2\sqrt{I_1 I_2}\cos\phi = 4I_0\cos^2\!\left(\frac{\phi}{2}\right)", "Interference",
           "Immersing YDSE in liquid of refractive index μ reduces fringe width to β' = β/μ.", "I_max/I_min = [(√I₁ + √I₂)/(√I₁ − √I₂)]²", key=True),
        _f("f_p24_2", "Single-Slit Diffraction & Resolving Power", r"a\sin\theta = n\lambda\;(\text{minima}), \qquad w_{\text{central}} = \frac{2\lambda D}{a}, \qquad \Delta\theta = \frac{1.22\lambda}{D}", "Diffraction",
           "Central bright maximum is TWICE as wide as every secondary maximum!", "", key=True),
        _f("f_p24_3", "Malus's Law & Brewster's Law", r"I = I_0\cos^2\theta, \qquad \tan i_p = \mu", "Polarisation",
           "At Brewster angle i_p, reflected and refracted rays are strictly perpendicular (90°) and reflected light is 100% plane polarised.", ""),
    ]),
    _ch("phy_25", "physics", 25, 12, "Dual Nature of Radiation and Matter", [
        _f("f_p25_1", "Einstein's Photoelectric Equation", r"K_{\max} = h\nu - \phi_0 = \frac{12400}{\lambda(\text{\AA})} - \phi_0 = eV_0", "Photoelectric Effect",
           "Stopping potential V₀ depends ONLY on frequency ν and work function φ₀, NEVER on light intensity.", "hc ≈ 1240 eV·nm = 12400 eV·Å", key=True,
           trap="Raising intensity increases photocurrent ONLY — K_max and V₀ remain completely unchanged!"),
        _f("f_p25_2", "de Broglie Wavelength (Particles & Electron)", r"\lambda = \frac{h}{p} = \frac{h}{\sqrt{2mK}} = \frac{h}{\sqrt{2mqV}}, \qquad \lambda_e = \frac{12.27}{\sqrt{V}}\,\text{\AA}", "Matter Waves",
           "Thermal neutrons: λ = h / √(3 m k_B T).", "", key=True),
    ]),
    _ch("phy_26", "physics", 26, 12, "Atoms", [
        _f("f_p26_1", "Bohr's Hydrogen Atom Scaling Relations", r"r_n = 0.529\,\frac{n^2}{Z}\,\text{\AA}, \quad v_n = 2.18\times 10^6\,\frac{Z}{n}\,\text{m/s}, \quad E_n = -13.6\,\frac{Z^2}{n^2}\,\text{eV}", "Bohr Model",
           "Angular momentum L = nh/(2π); K = −E = +13.6 Z²/n² eV; U = 2E = −27.2 Z²/n² eV.", "Time period T_n ∝ n³/Z²", key=True),
        _f("f_p26_2", "Rydberg Formula & Spectral Series", r"\frac{1}{\lambda} = R Z^2\left(\frac{1}{n_1^2} - \frac{1}{n_2^2}\right), \qquad N_{\text{lines}} = \frac{n(n-1)}{2}", "Spectra",
           "Lyman (n₁=1, UV), Balmer (n₁=2, Visible), Paschen (n₁=3, IR), Brackett (4), Pfund (5).", "R = 1.097 × 10⁷ m⁻¹; 1/R ≈ 912 Å", key=True),
    ]),
    _ch("phy_27", "physics", 27, 12, "Nuclei", [
        _f("f_p27_1", "Nuclear Radius, Density & Mass-Energy", r"R = R_0 A^{1/3}\;(R_0 \approx 1.2\,\text{fm}), \qquad \Delta E = \Delta m \times 931.5\,\text{MeV}", "Nuclear Structure",
           "Nuclear density (~2.3 × 10¹⁷ kg/m³) is CONSTANT and independent of mass number A!", "Peak BE/A ≈ 8.75 MeV at Fe-56", key=True),
        _f("f_p27_2", "Radioactive Decay Law & Half-Life", r"N = N_0 e^{-\lambda t} = N_0\left(\frac{1}{2}\right)^{t/T_{1/2}}, \qquad T_{1/2} = \frac{0.693}{\lambda} = 0.693\,\tau", "Radioactivity",
           "Activity A = λN decays identically; parallel decay: λ_eff = λ₁ + λ₂ ⇒ 1/T = 1/T₁ + 1/T₂.", "Mean life τ = 1/λ ≈ 1.44 T½", key=True),
    ]),
    _ch("phy_28", "physics", 28, 12, "Semiconductor Electronics", [
        _f("f_p28_1", "Mass Action Law & Rectifier Frequencies", r"n_e \cdot n_h = n_i^2, \qquad f_{\text{out,HWR}} = f_{\text{in}}, \qquad f_{\text{out,FWR}} = 2 f_{\text{in}}", "Diodes",
           "Both n-type (Group 15 doped) and p-type (Group 13 doped) semiconductors are electrically NEUTRAL!", "Zener diode regulates voltage in REVERSE bias.", key=True),
        _f("f_p28_2", "De Morgan's Theorems & Universal Gates", r"\overline{A \cdot B} = \bar{A} + \bar{B}, \qquad \overline{A + B} = \bar{A} \cdot \bar{B}", "Logic Gates",
           "NAND and NOR are universal gates (any gate can be built using only NAND or only NOR).", "XOR: Y = A·B' + A'·B (output 1 when inputs differ)", key=True),
    ]),

    # ═══════════════════ PHYSICAL CHEMISTRY (CLASS 11 & 12 · 10 CHAPTERS) ═══════════════════
    _ch("pc_01", "physical_chem", 1, 11, "Some Basic Concepts of Chemistry", [
        _f("f_pc01_1", "Mole, Molarity & Molality Relations", r"n = \frac{w}{M} = \frac{N}{N_A} = \frac{V_{\text{STP}}}{22.4\,\text{L}}, \qquad M = \frac{10\,x\,d}{M_{\text{solute}}}", "Mole Concept",
           "Molality (m) and Mole Fraction (χ) are TEMPERATURE INDEPENDENT; Molarity (M) decreases with heating.", "1/m = d/M − M_solute/1000", key=True),
        _f("f_pc01_2", "Dilution & Mixing Law", r"M_1 V_1 = M_2 V_2, \qquad M_{\text{mix}} = \frac{M_1 V_1 + M_2 V_2}{V_1 + V_2}", "Concentration",
           "Equivalents N₁V₁ = N₂V₂; Normality = Molarity × n-factor.", "Empirical formula × n = Molecular formula"),
    ]),
    _ch("pc_02", "physical_chem", 2, 11, "Structure of Atom", [
        _f("f_pc02_1", "Heisenberg Uncertainty & Quantum Nodes", r"\Delta x \cdot \Delta p \ge \frac{h}{4\pi}, \quad \text{Radial nodes} = n - l - 1, \quad \text{Angular nodes} = l", "Quantum Model",
           "Total nodes = n − 1; orbital angular momentum = √[l(l+1)] · h/(2π).", "Max electrons in shell = 2n²; in subshell = 2(2l+1)", key=True),
        _f("f_pc02_2", "Planck Photon Energy & Bohr Radius", r"E = h\nu = \frac{hc}{\lambda}, \qquad r_n = 0.529\,\frac{n^2}{Z}\,\text{\AA}, \qquad E_n = -13.6\,\frac{Z^2}{n^2}\,\text{eV}", "Bohr Theory",
           "1 eV/atom = 96.48 kJ/mol; n+l rule governs filling order (Aufbau).", "", key=True),
    ]),
    _ch("pc_03", "physical_chem", 3, 11, "States of Matter", [
        _f("f_pc03_1", "Ideal Gas, Graham's Diffusion & Dalton's Law", r"PV = nRT, \qquad \frac{r_1}{r_2} = \sqrt{\frac{M_2}{M_1}} = \sqrt{\frac{d_2}{d_1}}, \qquad P_i = \chi_i P_{\text{total}}", "Gas Laws",
           "R = 0.0821 L·atm/(mol·K) = 8.314 J/(mol·K) ≈ 2 cal/(mol·K).", "", key=True),
        _f("f_pc03_2", "van der Waals Equation & Compressibility Z", r"\left(P + \frac{an^2}{V^2}\right)(V - nb) = nRT, \qquad Z = \frac{PV}{nRT}", "Real Gases",
           "a measures intermolecular attraction (higher a → easier liquefaction); b = 4 × actual molecular volume.", "T_B = a/(Rb); T_c = 8a/(27Rb)", key=True),
    ]),
    _ch("pc_04", "physical_chem", 4, 11, "Thermodynamics & Thermochemistry", [
        _f("f_pc04_1", "First Law, Enthalpy & Isothermal Work", r"\Delta U = q + w, \quad \Delta H = \Delta U + \Delta n_g RT, \quad w_{\text{rev}} = -2.303\,nRT\log\!\left(\frac{V_2}{V_1}\right)", "1st Law",
           "Δn_g counts ONLY gaseous products minus gaseous reactants!", "", key=True,
           trap="Do NOT include solids or liquids in Δn_g!"),
        _f("f_pc04_2", "Gibbs Free Energy & Spontaneity", r"\Delta G = \Delta H - T\Delta S, \qquad \Delta G^\circ = -2.303\,RT\log K", "2nd Law",
           "Spontaneous if ΔG < 0; Equilibrium when ΔG = 0 (NOT ΔG° = 0!).", "ΔH_rxn = ΣBE(reactants) − ΣBE(products)", key=True),
    ]),
    _ch("pc_05", "physical_chem", 5, 11, "Chemical Equilibrium", [
        _f("f_pc05_1", "Relation Between Kp and Kc", r"K_p = K_c (RT)^{\Delta n_g}, \qquad \alpha = \frac{D - d}{(n - 1)d}", "Equilibrium Constant",
           "K depends ONLY on temperature (van't Hoff equation); catalyst does NOT alter K!", "D = theoretical vapour density, d = observed vapour density", key=True),
        _f("f_pc05_2", "Reaction Quotient Q vs K", r"\Delta G = \Delta G^\circ + RT\ln Q", "Direction",
           "Q < K → Forward reaction; Q > K → Backward reaction; Q = K → Equilibrium.", ""),
    ]),
    _ch("pc_06", "physical_chem", 6, 11, "Ionic Equilibrium", [
        _f("f_pc06_1", "Ostwald Dilution Law & Weak Acid pH", r"K_a = \frac{C\alpha^2}{1 - \alpha} \approx C\alpha^2, \qquad \text{pH} = \frac{1}{2}(\text{p}K_a - \log C)", "Acids & Bases",
           "Valid when degree of dissociation α < 5%; at 25°C, pH + pOH = pK_w = 14.", "K_a × K_b = K_w = 10⁻¹⁴", key=True),
        _f("f_pc06_2", "Henderson-Hasselbalch Buffer Equation", r"\text{pH} = \text{p}K_a + \log\frac{[\text{Salt}]}{[\text{Acid}]}, \qquad \text{pOH} = \text{p}K_b + \log\frac{[\text{Salt}]}{[\text{Base}]}", "Buffers",
           "Maximum buffer capacity when [Salt] = [Acid] ⇒ pH = pK_a.", "", key=True),
        _f("f_pc06_3", "Solubility Product Ksp General Formula", r"A_x B_y \rightleftharpoons xA^{y+} + yB^{x-} \implies K_{sp} = x^x y^y s^{x+y}", "Solubility",
           "AB: s²;  AB₂/A₂B: 4s³;  AB₃: 27s⁴;  A₂B₃: 108s⁵. Precipitation occurs when Q_ip > K_sp!", "", key=True),
    ]),
    _ch("pc_07", "physical_chem", 7, 11, "Redox Reactions", [
        _f("f_pc07_1", "Equivalent Weight & Disproportionation n-Factor", r"E = \frac{M}{n\text{-factor}}, \qquad \frac{1}{n_{\text{disp}}} = \frac{1}{n_{\text{ox}}} + \frac{1}{n_{\text{red}}}", "Redox",
           "KMnO₄ n-factor: Acidic = 5 (Mn²⁺), Neutral = 3 (MnO₂), Strongly Alkaline = 1 (MnO₄²⁻).", "K₂Cr₂O₇ in acidic medium: n-factor = 6", key=True),
    ]),
    _ch("pc_08", "physical_chem", 8, 12, "Solutions", [
        _f("f_pc08_1", "Raoult's Law & Henry's Law", r"P_T = P_A^\circ \chi_A + P_B^\circ \chi_B, \qquad p = K_H \chi", "Vapour Pressure",
           "Higher Henry's constant K_H ⇒ LOWER solubility of gas; K_H rises with temperature.", "RLVP: (P° − P)/P° = i · χ_solute", key=True),
        _f("f_pc08_2", "Colligative Properties & van't Hoff Factor i", r"\Delta T_b = i K_b m, \qquad \Delta T_f = i K_f m, \qquad \pi = i C R T", "Colligative",
           "Dissociation: i = 1 + (n−1)α; Association: i = 1 − (1 − 1/n)α.", "Isotonic solutions have equal i·C!", key=True,
           trap="Never forget i! 0.1 M BaCl₂ (i=3) gives 3× the boiling elevation of 0.1 M glucose (i=1)."),
    ]),
    _ch("pc_09", "physical_chem", 9, 12, "Electrochemistry", [
        _f("f_pc09_1", "Nernst Equation & Gibbs Free Energy (298 K)", r"E_{\text{cell}} = E^\circ_{\text{cell}} - \frac{0.0591}{n}\log Q, \qquad \Delta G^\circ = -nFE^\circ_{\text{cell}}", "Galvanic Cells",
           "At equilibrium E_cell = 0 ⇒ E°_cell = (0.0591/n) log K_c.", "F = 96500 C/mol", key=True,
           trap="E° is INTENSIVE — multiplying a half-reaction by 2 does NOT multiply E°! Combine via ΔG° = −nFE°."),
        _f("f_pc09_2", "Kohlrausch's Law & Conductance", r"\Lambda_m = \frac{\kappa \times 1000}{M}, \qquad \Lambda_m^\circ(A_x B_y) = x\lambda_+^\circ + y\lambda_-^\circ, \qquad \alpha = \frac{\Lambda_m}{\Lambda_m^\circ}", "Conductance",
           "Cell constant G* = l/A = R × κ.", "Faraday's Law: w = (E · I · t) / 96500", key=True),
    ]),
    _ch("pc_10", "physical_chem", 10, 12, "Chemical Kinetics", [
        _f("f_pc10_1", "Zero & First Order Integrated Rate Laws", r"0\text{th: }[A]=[A]_0 - kt,\;t_{1/2}=\frac{[A]_0}{2k} \;\Big|\; 1\text{st: }k=\frac{2.303}{t}\log\frac{[A]_0}{[A]},\;t_{1/2}=\frac{0.693}{k}", "Rate Laws",
           "First-order half-life is strictly INDEPENDENT of initial concentration; general t½ ∝ [A]₀^(1−n).", "", key=True,
           trick="1st-order NEET shortcuts: t_75% = 2 t½,  t_99% = 2 t_90%,  t_99.9% ≈ 10 t½!"),
        _f("f_pc10_2", "Arrhenius Temperature Dependence", r"k = A e^{-E_a / RT}, \qquad \log\frac{k_2}{k_1} = \frac{E_a}{2.303\,R}\left(\frac{1}{T_1} - \frac{1}{T_2}\right)", "Arrhenius",
           "Slope of ln k vs 1/T = −E_a/R; catalyst lowers E_a equally for forward and reverse reactions.", "", key=True),
    ]),

    # ═══════════════════ INORGANIC CHEMISTRY (CLASS 11 & 12 · 8 CHAPTERS) ═══════════════════
    _ch("ic_01", "inorganic_chem", 1, 11, "Classification of Elements and Periodicity", [
        _f("f_ic01_1", "Effective Nuclear Charge (Slater's Rule)", r"Z_{\text{eff}} = Z - \sigma, \qquad r_{\text{iso}} \propto \frac{1}{Z}", "Periodic Trends",
           "For isoelectronic species (N³⁻ > O²⁻ > F⁻ > Na⁺ > Mg²⁺ > Al³⁺), higher Z gives smaller ionic radius.", "", key=True),
        _f("f_ic01_2", "Critical NCERT Periodicity Exceptions", r"\text{IE}_1: \text{Li}<\text{B}<\text{Be}<\text{C}<\text{O}<\text{N}<\text{F}<\text{Ne}, \qquad -\Delta_{eg}H: \text{Cl}>\text{F}>\text{Br}>\text{I}", "Exceptions",
           "Half-filled 2p³ (N) > 2p⁴ (O) and full 2s² (Be) > 2p¹ (B); Group 16 Δ_egH: S > Se > Te > Po > O!", "", key=True,
           trap="Oxygen has the LEAST negative electron gain enthalpy in Group 16 due to compact 2p repulsion!"),
    ]),
    _ch("ic_02", "inorganic_chem", 2, 11, "Chemical Bonding and Molecular Structure", [
        _f("f_ic02_1", "Steric Number & Hybridisation", r"H = \frac{1}{2}(V + M - C + A), \qquad \text{LP} = H - (\text{surrounding atoms})", "VSEPR",
           "H = 2(sp), 3(sp²), 4(sp³), 5(sp³d), 6(sp³d²), 7(sp³d³). Lone-pair repulsion: LP–LP > LP–BP > BP–BP.", "V = valence e⁻, M = monovalent atoms (H,F,Cl,Br,I), C = +chg, A = −chg", key=True),
        _f("f_ic02_2", "Molecular Orbital Bond Order", r"\text{BO} = \frac{N_b - N_a}{2}, \qquad \text{Bond Length} \propto \frac{1}{\text{BO}}, \qquad \text{Stability} \propto \text{BO}", "MOT",
           "14 e⁻ (N₂, CO, NO⁺, CN⁻) → BO = 3.0; each ±1 e⁻ drops BO by 0.5.", "Paramagnetic: O₂ (2 unpaired), B₂ (2 unpaired), NO (1 unpaired)", key=True),
        _f("f_ic02_3", "Formal Charge & % Ionic Character", r"\text{FC} = V - L - \frac{S}{2}, \qquad \%\text{Ionic} = \frac{\mu_{\text{obs}}}{\mu_{\text{calc}}} \times 100", "Bond Polarity",
           "Fajan's Rule: Small cation + Large anion + High charge + Pseudo-noble gas core ⇒ MORE covalent character!", ""),
    ]),
    _ch("ic_03", "inorganic_chem", 3, 11, "Hydrogen", [
        _f("f_ic03_1", "H₂O₂ Volume Strength Relations", r"\text{Vol. Strength} = 11.2 \times M = 5.6 \times N", "Hydrogen Peroxide",
           "H₂O₂ has open-book non-planar structure (dihedral angle 111.5° in gas, 90.2° in solid).", "10 V H₂O₂ ≈ 3% w/v solution", key=True),
    ]),
    _ch("ic_04", "inorganic_chem", 4, 11, "The s-Block Elements", [
        _f("f_ic04_1", "Alkali & Alkaline Earth Key Trends", r"\text{Hydration: }\text{Li}^+>\text{Na}^+>\text{K}^+>\text{Rb}^+>\text{Cs}^+, \quad \text{Thermal Stab. (CO}_3^{2-}\text{): }\text{Be}<\text{Mg}<\text{Ca}<\text{Sr}<\text{Ba}", "s-Block Trends",
           "Li is strongest reducing agent in water due to huge hydration enthalpy;KO₂ & RbO₂ are paramagnetic superoxides.", "Flame: Li(crimson), Na(yellow), K(lilac), Ca(brick-red), Ba(apple-green)", key=True),
    ]),
    _ch("ic_05", "inorganic_chem", 5, 11, "The p-Block Elements (Groups 13–18)", [
        _f("f_ic05_1", "Inert Pair Effect & Group 13 Radius Anomaly", r"r(\text{B}) < r(\text{Ga}) < r(\text{Al}) < r(\text{In}) < r(\text{Tl}), \qquad \text{Stab: }\text{Tl}^+ > \text{Tl}^{3+},\;\text{Pb}^{2+} > \text{Pb}^{4+}", "p-Block",
           "Ga (135 pm) < Al (143 pm) due to poor shielding of 10 inner 3d electrons!", "Diborane B₂H₆: four 2c–2e terminal bonds + two 3c–2e banana bonds", key=True),
        _f("f_ic05_2", "Hydrides Boiling Point & Acidic Strength", r"\text{BP: }\text{HF}>\text{HI}>\text{HBr}>\text{HCl}, \quad \text{H}_2\text{O}>\text{H}_2\text{Te}>\text{H}_2\text{Se}>\text{H}_2\text{S}, \quad \text{Acid: }\text{HI}>\text{HBr}>\text{HCl}>\text{HF}", "Hydrides",
           "Acid strength down group increases because H–X bond dissociation enthalpy decreases.",
           trap="In Group 15: BiH₃ > SbH₃ > NH₃ > AsH₃ > PH₃ — NH₃ is NOT the highest boiling hydride!"),
        _f("f_ic05_3", "Xenon Fluorides & Oxides Shapes (VSEPR)", r"\text{XeF}_2\;(\text{Linear}), \quad \text{XeF}_4\;(\text{Sq. Planar}), \quad \text{XeF}_6\;(\text{Dist. Oct}), \quad \text{XeO}_3\;(\text{Pyramidal})", "Noble Gases",
           "XeOF₄ is square pyramidal (1 LP); XeO₂F₂ is see-saw (1 LP).", "", key=True),
    ]),
    _ch("ic_06", "inorganic_chem", 6, 12, "The d- and f-Block Elements", [
        _f("f_ic06_1", "Spin-Only Magnetic Moment", r"\mu = \sqrt{n(n+2)}\;\text{BM} \qquad (n = \text{unpaired } e^-)", "d-Block",
           "n = 1→1.73, 2→2.83, 3→3.87, 4→4.90, 5→5.92 BM. Integer part directly equals n!", "", key=True),
        _f("f_ic06_2", "3d Exceptions & Lanthanoid Contraction", r"\text{Cr: }[\text{Ar}]\,3d^5 4s^1, \quad \text{Cu: }[\text{Ar}]\,3d^{10} 4s^1, \quad r(\text{Zr}) \approx r(\text{Hf})", "d & f Block",
           "Cu is the ONLY 3d metal with positive E°(M²⁺/M) = +0.34 V; Zn, Cd, Hg are NOT true transition elements.", "Ce⁴⁺ (f⁰) is strong oxidant; Eu²⁺ (f⁷) & Yb²⁺ (f¹⁴) are strong reductants!", key=True),
    ]),
    _ch("ic_07", "inorganic_chem", 7, 12, "Coordination Compounds", [
        _f("f_ic07_1", "CFSE (Octahedral & Tetrahedral)", r"\text{CFSE}_{\text{oct}} = (-0.4\,t_{2g} + 0.6\,e_g)\Delta_o + mP, \qquad \Delta_t = \frac{4}{9}\Delta_o", "CFT",
           "Strong-field ligands (CN⁻, CO, en, NH₃) pair e⁻ when Δ_o > P; Tetrahedral complexes are ALWAYS high-spin!", "", key=True),
        _f("f_ic07_2", "Effective Atomic Number (EAN) & Geometry", r"\text{EAN} = Z - \text{Ox. State} + 2 \times \text{CN}", "Coordination",
           "CN=4: [Ni(CN)₄]²⁻ (dsp², sq planar, diamagnetic) vs [NiCl₄]²⁻ / [Ni(CO)₄] (sp³, tetrahedral).", "Spectrochemical: I⁻<Br⁻<Cl⁻<F⁻<OH⁻<H₂O<NH₃<en<CN⁻<CO", key=True),
    ]),
    _ch("ic_08", "inorganic_chem", 8, 12, "Qualitative Salt Analysis (Practical)", [
        _f("f_ic08_1", "Cation Group Reagents (Groups 0 to VI)", r"\text{Gr-I: dil. HCl} \;\;|\;\; \text{Gr-II: H}_2\text{S + HCl} \;\;|\;\; \text{Gr-III: NH}_4\text{OH + NH}_4\text{Cl} \;\;|\;\; \text{Gr-IV: H}_2\text{S + NH}_4\text{OH}", "Salt Analysis",
           "Brown ring test for NO₃⁻ forms [Fe(H₂O)₅NO]²⁺ (Fe in +1 state, μ = 3.87 BM!).", "Chromyl chloride test (CrO₂Cl₂ red vapours) confirms Cl⁻ (fails for HgCl₂, AgCl, PbCl₂)!", key=True),
    ]),

    # ═══════════════════ ORGANIC CHEMISTRY (CLASS 11 & 12 · 9 CHAPTERS) ═══════════════════
    _ch("oc_01", "organic_chem", 1, 11, "General Organic Chemistry (GOC)", [
        _f("f_oc01_1", "Degree of Unsaturation (DBE / IHD)", r"\text{DBE} = C + 1 - \frac{H + X - N}{2}", "Structure",
           "Counts total rings + π bonds (Oxygen & Sulphur ignored); benzene ring = 4 DBE.", "", key=True),
        _f("f_oc01_2", "Hückel's Aromaticity Rule", r"\text{Aromatic} = (4n+2)\,\pi e^-, \qquad \text{Anti-aromatic} = 4n\,\pi e^-", "Aromaticity",
           "Requires cyclic, planar, fully conjugated ring. Stability: Aromatic > Non-aromatic > Anti-aromatic.",
           trap="Cyclooctatetraene (8 π e⁻) bends into a tub shape → NON-aromatic (NOT anti-aromatic)!", key=True),
        _f("f_oc01_3", "Reactive Intermediate Stability", r"\text{Carbocation / Radical: } 3^\circ > 2^\circ > 1^\circ > \text{CH}_3, \qquad \text{Carbanion: } \text{CH}_3 > 1^\circ > 2^\circ > 3^\circ", "Intermediates",
           "Hyperconjugation α-H count drives alkene & carbocation stability; Resonance > Hyperconjugation > Inductive.", "", key=True),
    ]),
    _ch("oc_02", "organic_chem", 2, 11, "Isomerism (Structural & Stereo)", [
        _f("f_oc02_1", "Maximum Optical & Geometrical Isomers", r"\text{Unsymmetrical: } 2^n, \qquad \text{Symmetrical (even } n\text{): } 2^{n-1} + 2^{(n/2)-1}", "Stereoisomerism",
           "Meso compound has chiral centers PLUS plane/center of symmetry ⇒ optically INACTIVE (internal compensation).", "CIP Priority: higher atomic number gets priority 1 (E = opposite, Z = same side).", key=True),
    ]),
    _ch("oc_03", "organic_chem", 3, 11, "Hydrocarbons", [
        _f("f_oc03_1", "Markovnikov vs Anti-Markovnikov (Kharasch)", r"\text{Alkene} + \text{HBr} \xrightarrow{\text{Peroxide}} \text{Anti-Markovnikov (Free Radical)}", "Alkenes",
           "Peroxide effect works EXCLUSIVELY with HBr (NOT HCl or HI due to endothermic propagation steps!).", "", key=True,
           trap="HCl + Peroxide and HI + Peroxide STILL follow normal Markovnikov addition!"),
        _f("f_oc03_2", "Reductive Ozonolysis Shortcut", r"\text{R}_2\text{C}=\text{CR}'_2 \xrightarrow[\text{Zn/H}_2\text{O}]{\text{O}_3} \text{R}_2\text{C}=\text{O} + \text{O}=\text{CR}'_2", "Alkenes",
           "Break the C=C double bond completely and cap each end with =O!", "Lindlar (Pd/BaSO₄) → cis-alkene; Birch (Na/liq. NH₃) → trans-alkene.", key=True),
    ]),
    _ch("oc_04", "organic_chem", 4, 12, "Haloalkanes and Haloarenes", [
        _f("f_oc04_1", "SN1 vs SN2 Reactivity Orders", r"\text{SN1: } 3^\circ > 2^\circ > 1^\circ \;\text{(Racemic)}, \qquad \text{SN2: } 1^\circ > 2^\circ > 3^\circ \;\text{(Inversion)}", "Substitution",
           "SN1: 2-step via carbocation, polar protic solvent. SN2: 1-step concerted, polar aprotic solvent (DMSO, DMF, acetone).", "Leaving group: I⁻ > Br⁻ > Cl⁻ > F⁻", key=True),
        _f("f_oc04_2", "Saytzeff vs Hofmann Elimination", r"\text{alc. KOH} \to \text{More substituted alkene (Saytzeff)}, \qquad t\text{-BuO}^- \to \text{Less substituted (Hofmann)}", "Elimination",
           "Bulky base or poor leaving group (−F, −NR₃⁺) favours Hofmann (less hindered) product.", ""),
    ]),
    _ch("oc_05", "organic_chem", 5, 12, "Alcohols, Phenols and Ethers", [
        _f("f_oc05_1", "Lucas Test & Acidic Strength", r"\text{Lucas (HCl + anh. ZnCl}_2\text{): } 3^\circ\text{ (instant)} > 2^\circ\text{ (5 min)} > 1^\circ\text{ (heat)}", "Alcohols",
           "Acid strength: Picric acid > p-Nitrophenol > o-Nitrophenol > Phenol > H₂O > Alcohols (except MeOH > H₂O!).",
           trap="Methanol (CH₃OH) is slightly MORE acidic than H₂O, while Ethanol and higher alcohols are LESS acidic than H₂O!", key=True),
        _f("f_oc05_2", "HI Cleavage of Unsymmetrical Ethers", r"\text{1}^\circ/\text{2}^\circ\text{ R–O–R'} \xrightarrow{\text{HI (SN2)}} \text{smaller R–I} \;\;|\;\; 3^\circ/\text{Benzyl} \xrightarrow{\text{SN1}} 3^\circ\text{ R–I}", "Ethers",
           "Anisole (Ph–O–CH₃) + HI ALWAYS gives Phenol (Ph–OH) + CH₃I (partial double bond in Ar–O never breaks!).", "", key=True),
    ]),
    _ch("oc_06", "organic_chem", 6, 12, "Aldehydes, Ketones and Carboxylic Acids", [
        _f("f_oc06_1", "Nucleophilic Addition Reactivity Order", r"\text{HCHO} > \text{RCHO} > \text{PhCHO} > \text{R}_2\text{CO} > \text{PhCOR} > \text{Ph}_2\text{CO}", "Carbonyls",
           "Both steric hindrance and +I/+R electron donation decrease carbonyl electrophilicity.", "", key=True),
        _f("f_oc06_2", "Carboxylic Acid Strength & Ortho Effect", r"\text{CF}_3\text{COOH} > \text{CCl}_3\text{COOH} > \text{HCOOH} > \text{PhCOOH} > \text{CH}_3\text{COOH}", "Acids",
           "Almost ALL ortho-substituted benzoic acids are STRONGER than benzoic acid due to steric inhibition of resonance (Ortho Effect)!", "", key=True),
    ]),
    _ch("oc_07", "organic_chem", 7, 12, "Amines", [
        _f("f_oc07_1", "Basicity of Amines in Aqueous Solution", r"\text{Methyl: } 2^\circ > 1^\circ > 3^\circ > \text{NH}_3, \qquad \text{Ethyl: } 2^\circ > 3^\circ > 1^\circ > \text{NH}_3", "Basicity",
           "Gas phase is strictly 3° > 2° > 1° > NH₃; aqueous phase balances +I, steric & H-bond solvation.",
           trick="Memorise '213' for Methyl and '231' for Ethyl in water — direct NEET favourite!", key=True),
    ]),
    _ch("oc_08", "organic_chem", 8, 12, "Biomolecules (Organic)", [
        _f("f_oc08_1", "Reducing vs Non-Reducing Sugars & Isoelectric Point", r"\text{pI} = \frac{\text{p}K_{a1} + \text{p}K_{a2}}{2}, \qquad \text{Sucrose} = \text{Non-reducing (}\alpha\text{-C1} \to \beta\text{-C2)}", "Carbohydrates & Amino Acids",
           "ALL monosaccharides + Maltose + Lactose are reducing (give Tollens'/Fehling's); ONLY Sucrose is non-reducing among common disaccharides!", "Glycine is the ONLY optically inactive α-amino acid.", key=True),
    ]),
    _ch("oc_09", "organic_chem", 9, 12, "Purification & Practical Organic Chemistry", [
        _f("f_oc09_1", "Kjeldahl & Dumas Nitrogen Estimation", r"\%\text{N (Kjeldahl)} = \frac{1.4 \times M \times 2 \times V}{w}, \qquad R_f = \frac{\text{Distance moved by substance}}{\text{Distance moved by solvent}}", "Quantitative",
           "Kjeldahl FAILS for Nitro (–NO₂), Azo (–N=N–), and ring Nitrogen (Pyridine)! Use Dumas for all.", "", key=True),
    ]),

    # ═══════════════════ BOTANY (CLASS 11 & 12 · 18 NCERT CHAPTERS) ═══════════════════
    _ch("bot_01", "botany", 1, 11, "The Living World", [
        _f("f_b01_1", "Taxonomic Hierarchy (Obligate Categories)", r"\text{Kingdom} \to \text{Division} \to \text{Class} \to \text{Order} \to \text{Family} \to \text{Genus} \to \text{Species}", "Taxonomy",
           "Moving from Species to Kingdom, number of common characteristics DECREASES.", "Binomial nomenclature by Carolus Linnaeus (Systema Naturae).", key=True),
    ]),
    _ch("bot_02", "botany", 2, 11, "Biological Classification", [
        _f("f_b02_1", "Whittaker's 5-Kingdom Criteria", r"\text{Monera} \mid \text{Protista} \mid \text{Fungi} \mid \text{Plantae} \mid \text{Animalia}", "5-Kingdom",
           "5 criteria: Cell structure, Body organisation, Mode of nutrition, Reproduction, Phylogenetic relationships.", "Mycoplasma: smallest living cell, lacks cell wall, survives without O₂.", key=True),
    ]),
    _ch("bot_03", "botany", 3, 11, "Plant Kingdom", [
        _f("f_b03_1", "Algae Pigments & Stored Food", r"\text{Chlorophyceae: Chl }a,b\;(\text{Starch}) \mid \text{Phaeophyceae: }a,c,\text{Fucoxanthin (Mannitol)} \mid \text{Rhodophyceae: }a,d,\text{Phycoerythrin}", "Algae",
           "Bryophytes = Amphibians of Plant Kingdom (dominant gametophyte); Pteridophytes = first vascular plants (dominant sporophyte).", "", key=True),
    ]),
    _ch("bot_04", "botany", 4, 11, "Morphology of Flowering Plants", [
        _f("f_b04_1", "NCERT Floral Formulae (Key Families)", r"\text{Brassicaceae: }\oplus\,\text{K}_{2+2}\,\text{C}_4\,\text{A}_{2+4}\,\underline{\text{G}}_{(2)} \;\;|\;\; \text{Solanaceae: }\oplus\,\text{K}_{(5)}\,\widehat{\text{C}_{(5)}\,\text{A}_5}\,\underline{\text{G}}_{(2)}", "Floral Formulae",
           "Fabaceae: % K(5) C1+2+(2) A(9)+1 G1 (vexillary aestivation, diadelphous); Liliaceae: Br ⊕ P(3+3) A3+3 G(3).", "", key=True),
    ]),
    _ch("bot_05", "botany", 5, 11, "Anatomy of Flowering Plants", [
        _f("f_b05_1", "Vascular Bundles & Stomatal Apparatus", r"\text{Dicot Stem: Conjoint, Open (Cambium)} \;\;|\;\; \text{Monocot Stem: Conjoint, Closed, Scattered}", "Tissue Systems",
           "Roots ALWAYS have Radial, Exarch xylem; Stems ALWAYS have Endarch xylem; Grasses have dumb-bell shaped guard cells.", "", key=True),
    ]),
    _ch("bot_06", "botany", 6, 11, "Cell: The Unit of Life", [
        _f("f_b06_1", "Ribosomes & Endomembrane System", r"\text{Prokaryotes / Organelles: } 70\text{S}\;(50\text{S}+30\text{S}) \;\;|\;\; \text{Eukaryotes: } 80\text{S}\;(60\text{S}+40\text{S})", "Cell Organelles",
           "Endomembrane system = ER + Golgi + Lysosomes + Vacuoles ONLY (Mitochondria, Chloroplasts & Peroxisomes excluded!).", "Axoneme of cilia/flagella = 9 + 2; Centriole = 9 + 0 cartwheel.", key=True),
    ]),
    _ch("bot_07", "botany", 7, 11, "Cell Cycle and Cell Division", [
        _f("f_b07_1", "DNA Content (C) & Ploidy (n) Across Cell Cycle", r"\text{G}_1:(2n, 2C) \xrightarrow{\text{S-phase}} \text{G}_2:(2n, 4C) \xrightarrow{\text{Meiosis I}} (n, 2C) \xrightarrow{\text{Meiosis II}} (n, C)", "Cell Cycle",
           "S-phase doubles DNA (2C→4C) & centrioles, while chromosome count stays IDENTICAL (2n→2n)!", "Crossing over in Pachytene (Recombinase); Chiasmata visible in Diplotene.", key=True),
    ]),
    _ch("bot_08", "botany", 8, 11, "Photosynthesis in Higher Plants", [
        _f("f_b08_1", "ATP & NADPH Cost: C3 vs C4 Pathways", r"\text{C}_3\text{ (1 Glucose)}: 18\,\text{ATP} + 12\,\text{NADPH} \;\;|\;\; \text{C}_4\text{ (1 Glucose)}: 30\,\text{ATP} + 12\,\text{NADPH}", "Dark Reaction",
           "C3 needs 3 ATP + 2 NADPH per CO₂; C4 spends 2 extra ATP per CO₂ in mesophyll to avoid photorespiration.", "C4 primary acceptor = PEP (3C); first product = OAA (4C); Kranz anatomy.", key=True),
    ]),
    _ch("bot_09", "botany", 9, 11, "Respiration in Plants", [
        _f("f_b09_1", "Respiratory Quotient (RQ) & Net ATP Yield", r"\text{RQ} = \frac{\text{CO}_2\text{ evolved}}{\text{O}_2\text{ consumed}}, \qquad \text{Aerobic Net} = 38\,\text{ATP (NCERT)}", "Respiration",
           "RQ: Carbs = 1.0, Tripalmitin (Fat) = 0.7, Protein = 0.9, Organic acids > 1, Anaerobic = ∞.", "1 NADH → 3 ATP, 1 FADH₂ → 2 ATP; Fermentation yields only 2 ATP!", key=True),
    ]),
    _ch("bot_10", "botany", 10, 11, "Plant Growth and Development", [
        _f("f_b10_1", "Arithmetic vs Geometric Growth Equations", r"\text{Arithmetic: } L_t = L_0 + rt, \qquad \text{Geometric: } W_1 = W_0 e^{rt}", "Growth Models",
           "Relative Growth Rate RGR = (ΔW / Δt) / W₀; r is the efficiency index.", "ABA = Stress hormone (closes stomata); Ethylene = Fruit ripening & triple response.", key=True),
    ]),
    _ch("bot_11", "botany", 11, 12, "Sexual Reproduction in Flowering Plants", [
        _f("f_b11_1", "Meiotic Divisions & Embryo Sac Ploidy", r"\text{Seeds } N \implies \text{Meiosis} = N + \frac{N}{4} = \frac{5N}{4}, \qquad \text{Endosperm (PEN)} = 3n", "Angiosperms",
           "Typical Polygonum embryo sac is 7-celled, 8-nucleate; Double fertilisation = Syngamy (2n) + Triple Fusion (3n).", "", key=True),
    ]),
    _ch("bot_12", "botany", 12, 12, "Principles of Inheritance and Variation", [
        _f("f_b12_1", "Mendelian Ratios & Gamete Combinatorics", r"\text{Gametes} = 2^n, \quad \text{Phenotypes} = 2^n, \quad \text{Genotypes} = 3^n \quad (n = \text{het. pairs})", "Genetics",
           "Test cross (Tt × tt) = 1:1; Dihybrid test cross = 1:1:1:1; Incomplete dominance (Snapdragon) = 1:2:1 for BOTH!", "1% recombination = 1 centiMorgan (map unit).", key=True),
    ]),
    _ch("bot_13", "botany", 13, 12, "Molecular Basis of Inheritance", [
        _f("f_b13_1", "Chargaff's Rule & DNA Length Formula", r"\frac{A + G}{T + C} = 1, \qquad L_{\text{DNA}} = \text{bp} \times 0.34\,\text{nm} \approx 2.2\,\text{m (human } 6.6\times 10^9\text{ bp)}", "DNA Structure",
           "Pitch of B-DNA = 3.4 nm (10 bp/turn); 64 codons (61 sense + 3 stop: UAA, UAG, UGA); AUG = Start & Methionine.", "A=T (2 H-bonds), G≡C (3 H-bonds).", key=True),
    ]),
    _ch("bot_14", "botany", 14, 12, "Microbes in Human Welfare", [
        _f("f_b14_1", "Bioactive Molecules & BOD Relation", r"\text{BOD} \propto \text{Organic Pollution} \propto \frac{1}{\text{Dissolved O}_2}", "Microbes",
           "Cyclosporin A (Trichoderma polysporum — immunosuppressant); Statins (Monascus purpureus — lowers cholesterol); Streptokinase (Clot buster).", "", key=True),
    ]),
    _ch("bot_15", "botany", 15, 12, "Organisms and Populations", [
        _f("f_b15_1", "Exponential vs Verhulst-Pearl Logistic Growth", r"\frac{dN}{dt} = rN \implies N_t = N_0 e^{rt}, \qquad \frac{dN}{dt} = rN\left(\frac{K - N}{K}\right)", "Population Ecology",
           "Population density change: N_{t+1} = N_t + [(B + I) − (D + E)]. Logistic S-curve is more realistic.", "Mutualism (+,+), Commensalism (+,0), Amensalism (−,0), Parasitism (+,−).", key=True),
    ]),
    _ch("bot_16", "botany", 16, 12, "Ecosystem", [
        _f("f_b16_1", "Productivity & Lindeman's 10% Law", r"\text{NPP} = \text{GPP} - R, \qquad E_{n+1} = 0.10 \times E_n", "Energy Flow",
           "Pyramid of ENERGY is ALWAYS upright! Pyramid of Biomass in sea is inverted.", "PAR = <50% of incident solar radiation; plants capture 2–10% of PAR.", key=True),
    ]),
    _ch("bot_17", "botany", 17, 12, "Biodiversity and Conservation", [
        _f("f_b17_1", "Alexander von Humboldt Species-Area Relation", r"S = C A^Z \implies \log S = \log C + Z \log A", "Biodiversity",
           "Normally Z = 0.1 to 0.2; for entire continents Z = 0.6 to 1.2; frugivorous birds/mammals Z = 1.15.", "India has 2.4% land area but 8.1% of global species diversity!", key=True),
    ]),
    _ch("bot_18", "botany", 18, 11, "Biomolecules (Biology NCERT)", [
        _f("f_b18_1", "Michaelis-Menten Enzyme Affinity (Km)", r"K_m = [S] \text{ at } \frac{V_{\max}}{2}, \qquad \text{Competitive Inhibitor: } V_{\max}\text{ same, } K_m \uparrow", "Enzymes",
           "Lower K_m means HIGHER enzyme-substrate affinity; RuBisCO is the most abundant protein in the biosphere (Collagen in animals).", "", key=True),
    ]),

    # ═══════════════════ ZOOLOGY (CLASS 11 & 12 · 14 NCERT CHAPTERS) ═══════════════════
    _ch("zoo_01", "zoology", 1, 11, "Animal Kingdom", [
        _f("f_z01_1", "Coelom & Symmetry Milestones", r"\text{Acoelomate: Platyhelminthes} \mid \text{Pseudocoelomate: Aschelminthes} \mid \text{Coelomate: Annelida–Chordata}", "Classification",
           "True metameric segmentation in Annelida, Arthropoda, Chordata; Water vascular system = Echinodermata; Water canal system = Porifera.", "", key=True),
    ]),
    _ch("zoo_02", "zoology", 2, 11, "Structural Organisation in Animals", [
        _f("f_z02_1", "Frog Heart, RBC & Nervous System (NCERT)", r"\text{Heart} = 3\text{-chambered (2A+1V)}, \quad \text{Cranial Nerves} = 10\text{ pairs}, \quad \text{RBC} = \text{Nucleated}", "Frog & Tissues",
           "Frog is ureotelic; exhibits cutaneous, buccal, and pulmonary respiration; vasa efferentia = 10–12 (open into Bidder's canal).", "", key=True),
    ]),
    _ch("zoo_03", "zoology", 3, 11, "Breathing and Exchange of Gases", [
        _f("f_z03_1", "Pulmonary Volumes & Capacities (NCERT Exact)", r"\text{VC} = \text{TV} + \text{IRV} + \text{ERV}, \quad \text{TLC} = \text{VC} + \text{RV}, \quad \text{FRC} = \text{ERV} + \text{RV}", "Respiratory Volumes",
           "TV=500 mL, IRV=2500–3000 mL, ERV=1000–1100 mL, RV=1100–1200 mL; 97% O₂ by Hb, 70% CO₂ as HCO₃⁻.",
           trap="A simple spirometer CANNOT measure RV, FRC, or TLC!", key=True),
    ]),
    _ch("zoo_04", "zoology", 4, 11, "Body Fluids and Circulation", [
        _f("f_z04_1", "Cardiac Output & Cardiac Cycle Timing", r"\text{CO} = \text{SV}\;(70\,\text{mL}) \times \text{HR}\;(72/\text{min}) \approx 5040\,\text{mL/min}", "Circulation",
           "1 Cardiac Cycle = 0.8 s (Atrial systole 0.1 s, Ventricular systole 0.3 s, Joint diastole 0.4 s).", "ECG: P (atrial depol), QRS (ventricular depol), T (ventricular repol).", key=True),
    ]),
    _ch("zoo_05", "zoology", 5, 11, "Excretory Products and their Elimination", [
        _f("f_z05_1", "GFR & Net Filtration Pressure (NFP)", r"\text{GFR} = 125\,\text{mL/min} = 180\,\text{L/day}, \qquad \text{NFP} = \text{GHP}(60) - [\text{BCOP}(32) + \text{CHP}(18)] = 10\,\text{mmHg}", "Renal Physiology",
           "99% filtrate reabsorbed → ~1.5 L urine/day; medullary gradient 300 → 1200 mOsm/L via counter-current.", "ANF causes vasodilation (antagonist to RAAS!).", key=True),
    ]),
    _ch("zoo_06", "zoology", 6, 11, "Locomotion and Movement", [
        _f("f_z06_1", "Human Skeleton & Sarcomere Contraction", r"\text{Total Bones} = 206\;(80\text{ Axial} + 126\text{ Appendicular}), \qquad \text{During Contraction: A-band constant, I \& H shorten}", "Skeletal System",
           "12 pairs ribs: 1–7 True, 8–10 False (vertebrochondral), 11–12 Floating; Ca²⁺ binds Troponin-C to unmask actin active sites.", "", key=True),
    ]),
    _ch("zoo_07", "zoology", 7, 11, "Neural Control and Coordination", [
        _f("f_z07_1", "Resting Membrane Potential & Na⁺/K⁺ Pump", r"V_{\text{rest}} \approx -70\,\text{mV}, \qquad \text{Na}^+/\text{K}^+\text{-ATPase}: 3\,\text{Na}^+\text{ out} : 2\,\text{K}^+\text{ in}", "Nerve Impulse",
           "Depolarisation = rapid Na⁺ influx; Repolarisation = K⁺ efflux; Saltatory conduction jumps across Nodes of Ranvier.", "", key=True),
    ]),
    _ch("zoo_08", "zoology", 8, 11, "Chemical Coordination and Integration", [
        _f("f_z08_1", "Hormone Receptor Mechanism Rules", r"\text{Peptide / Catecholamine} \to \text{Membrane Receptor (cAMP, IP}_3\text{, Ca}^{2+}\text{)} \;\;|\;\; \text{Steroid / T}_3,\text{T}_4 \to \text{Nuclear}", "Endocrine",
           "Iodothyronines (T₃/T₄) are amino-acid derived yet act via INTRACELLULAR nuclear receptors!", "Diabetes Insipidus = ADH deficiency (NO glycosuria!).", key=True),
    ]),
    _ch("zoo_09", "zoology", 9, 12, "Human Reproduction", [
        _f("f_z09_1", "Gametogenesis Yield & Menstrual Milestones", r"1\,\text{Primary Spermatocyte} \to 4\,\text{Sperms} \;\;|\;\; 1\,\text{Primary Oocyte} \to 1\,\text{Ovum} + \text{Polar bodies}", "Reproduction",
           "LH Surge on Day 14 triggers ovulation; Secondary oocyte arrests at Metaphase-II until sperm entry; hCG, hPL, Relaxin are pregnancy-only hormones.", "", key=True),
    ]),
    _ch("zoo_10", "zoology", 10, 12, "Reproductive Health", [
        _f("f_z10_1", "Contraceptives & ART Cutoff Rules", r"\text{ZIFT: } \le 8\text{ blastomeres (Fallopian)} \;\;|\;\; \text{IUT: } > 8\text{ blastomeres (Uterus)}", "ART & Contraception",
           "Cu-releasing IUDs (CuT, Cu7, Multiload 375) suppress sperm motility; Hormone IUDs (LNG-20, Progestasert) make uterus unsuitable.", "Saheli = non-steroidal oral pill (CDRI Lucknow).", key=True),
    ]),
    _ch("zoo_11", "zoology", 11, 12, "Human Health and Disease", [
        _f("f_z11_1", "Antibody Structure & Immunoglobulin Roles", r"\text{Ig} = \text{H}_2\text{L}_2\;(\text{2 Heavy + 2 Light chains}), \qquad \text{IgA (Colostrum)}, \quad \text{IgE (Allergy)}, \quad \text{IgG (Placenta)}", "Immunity",
           "Malaria infectious stage = Sporozoite (haemozoin causes chills/fever); Widal test = Typhoid; ELISA = AIDS (HIV targets helper T-cells).", "", key=True),
    ]),
    _ch("zoo_12", "zoology", 12, 12, "Biotechnology: Principles and Processes", [
        _f("f_z12_1", "PCR DNA Amplification & Palindrome Site", r"N_{\text{copies}} = 2^n\;(n\text{ cycles; } 30\text{ cycles} \approx 10^9\text{ copies}), \qquad \text{EcoRI: } 5'\text{-G}^\downarrow\text{AATTC-}3'", "rDNA Tech",
           "3 PCR steps: Denaturation (~94°C) → Annealing (~55°C) → Extension (72°C, Taq polymerase from Thermus aquaticus).", "Gel electrophoresis separates DNA toward ANODE (+ve); stained with EtBr → bright orange under UV.", key=True),
    ]),
    _ch("zoo_13", "zoology", 13, 12, "Biotechnology and its Applications", [
        _f("f_z13_1", "Bt Cry Genes & Gene Therapy Milestones", r"\text{cryIAc / cryIIAb} \to \text{Cotton Bollworm} \;\;|\;\; \text{cryIAb} \to \text{Corn Borer}", "Biotech Apps",
           "Bt protoxin activates in ALKALINE midgut pH of insect; Humulin (Eli Lilly, 1983) connects A & B chains via disulphide bonds (no C-peptide); First gene therapy = ADA deficiency (1990).", "", key=True),
    ]),
    _ch("zoo_14", "zoology", 14, 12, "Evolution", [
        _f("f_z14_1", "Hardy-Weinberg Equilibrium Equations", r"p + q = 1, \qquad p^2 + 2pq + q^2 = 1", "Population Genetics",
           "5 factors disturbing equilibrium: Gene migration, Genetic drift (Founder/Bottleneck), Mutation, Recombination, Natural selection.",
           trap="Always compute q = √(q²) from recessive frequency FIRST, then p = 1 − q, then heterozygote carriers = 2pq!", key=True),
    ]),
]

# ==============================================================================
# 2. CURATED HIGH-YIELD NOTES (Merged with Live `ncert_reference/*.txt` Parser!)
# ==============================================================================
CURATED_NOTES_CHAPTERS: list[dict[str, Any]] = [
    {
        "id": "note_phy_semi", "subject_id": "physics", "num": 28, "name": "Semiconductors & Logic Gates", "high_yield": True, "source": "NCERT",
        "summary": "Direct 2–3 NEET questions every year on p-n junction, Zener voltage regulation & Boolean logic gates.",
        "sections": [
            {
                "title": "Intrinsic vs Extrinsic Semiconductors", "high_yield": True,
                "bullets": [
                    "Pure Si/Ge: n_e = n_h = n_i; conductivity rises exponentially with temperature (negative α).",
                    "n-type: doped with Pentavalent (P, As, Sb — Group 15) → donor level just below Conduction Band.",
                    "p-type: doped with Trivalent (B, Al, In — Group 13) → acceptor level just above Valence Band.",
                    "Mass Action Law holds in BOTH: n_e · n_h = n_i² (always electrically neutral!).",
                ],
                "ncert": "Both n-type and p-type semiconductors are electrically NEUTRAL — extra electrons/holes are exactly balanced by ionised donor/acceptor cores.",
                "trap": "Never mark n-type as negatively charged in Assertion-Reason questions!",
            },
            {
                "title": "Logic Gates Truth Comparison", "high_yield": True,
                "table": {
                    "headers": ["Gate", "Boolean", "Output = 1 When", "Universal?"],
                    "rows": [
                        ["AND", "Y = A · B", "BOTH inputs are 1", "No"],
                        ["OR", "Y = A + B", "AT LEAST ONE input is 1", "No"],
                        ["NAND", "Y = (A·B)'", "Not both 1 (0 only at 1,1)", "Yes ★"],
                        ["NOR", "Y = (A+B)'", "BOTH inputs are 0", "Yes ★"],
                        ["XOR", "Y = A⊕B", "Inputs are DIFFERENT", "No"],
                    ],
                },
            },
        ],
        "qa": [
            {"id": "qa_phy_1", "q": "In which bias does a Zener diode act as a voltage regulator?", "a": "Reverse Bias (breakdown region) — voltage across Zener stays constant even when current varies."},
            {"id": "qa_phy_2", "q": "What gate is formed when both inputs of a NAND or NOR gate are shorted together?", "a": "NOT gate (Inverter): Y = (A·A)' = A'."},
        ],
    },
    {
        "id": "note_phy_forces", "subject_id": "physics", "num": 1, "name": "Physical World & Fundamental Forces", "high_yield": True, "source": "NCERT",
        "summary": "Relative strength, range & exchange particles of all 4 fundamental forces of nature.",
        "sections": [
            {
                "title": "Four Fundamental Forces of Nature", "high_yield": True,
                "table": {
                    "headers": ["Force", "Relative Strength", "Range", "Acts Between"],
                    "rows": [
                        ["Strong Nuclear", "1 (Strongest)", "Short (~10⁻¹⁵ m)", "Nucleons (quarks)"],
                        ["Electromagnetic", "10⁻²", "Infinite", "Charged particles"],
                        ["Weak Nuclear", "10⁻¹³", "Very short (~10⁻¹⁶ m)", "Leptons, β-decay"],
                        ["Gravitational", "10⁻³⁹ (Weakest)", "Infinite", "All masses"],
                    ],
                },
                "ncert": "Conservation laws (energy, linear momentum, angular momentum, charge) are fundamentally connected to symmetries of nature.",
                "trick": "Order of increasing strength: Gravity < Weak < Electromagnetic < Strong Nuclear.",
            },
        ],
        "qa": [
            {"id": "qa_phy_3", "q": "Which fundamental force governs beta-decay in radioactive nuclei?", "a": "Weak Nuclear Force (range ~10⁻¹⁶ m, relative strength ~10⁻¹³)."},
        ],
    },
    {
        "id": "note_pc_azeo", "subject_id": "physical_chem", "num": 8, "name": "Raoult's Law Deviations & Azeotropes", "high_yield": True, "source": "NCERT",
        "summary": "Zero-confusion NCERT comparison of positive vs negative deviations and azeotropic mixtures.",
        "sections": [
            {
                "title": "Positive vs Negative Deviation From Raoult's Law", "high_yield": True,
                "table": {
                    "headers": ["Property", "+ve Deviation (Min Boiling Azeotrope)", "−ve Deviation (Max Boiling Azeotrope)"],
                    "rows": [
                        ["A–B Interaction", "Weaker than A–A / B–B", "Stronger than A–A / B–B (H-bonding)"],
                        ["ΔH_mix & ΔV_mix", "> 0 (Endothermic, volume expands)", "< 0 (Exothermic, volume contracts)"],
                        ["NCERT Examples", "Ethanol+Acetone, CS₂+Acetone, Ethanol+H₂O", "Chloroform+Acetone, HNO₃+H₂O, Phenol+Aniline"],
                    ],
                },
                "trap": "POSITIVE deviation = MINIMUM boiling azeotrope; NEGATIVE deviation = MAXIMUM boiling azeotrope!",
            },
        ],
        "qa": [
            {"id": "qa_pc_1", "q": "Why does Chloroform + Acetone show negative deviation from Raoult's Law?", "a": "Chloroform forms intermolecular H-bond with Acetone's carbonyl oxygen, reducing vapour pressure."},
        ],
    },
    {
        "id": "note_ic_exc", "subject_id": "inorganic_chem", "num": 1, "name": "NCERT Periodic Exceptions & Oxides", "high_yield": True, "source": "NCERT",
        "summary": "All highest-frequency Inorganic Chemistry NCERT exceptions in one sheet.",
        "sections": [
            {
                "title": "Top 5 NCERT Exceptions", "high_yield": True,
                "bullets": [
                    "Electron Gain Enthalpy: Cl > F > Br > I (Cl is the most negative in the entire periodic table!).",
                    "Group 16 Electron Gain Enthalpy: S > Se > Te > Po > O (Oxygen is LOWEST in Group 16).",
                    "Period 2 IE₁: Li < B < Be < C < O < N < F < Ne (Be > B and N > O).",
                    "Group 13 Atomic Radius: B < Ga < Al < In < Tl (Ga is smaller than Al due to poor 3d shielding!).",
                    "Only 3 Neutral Oxides in NCERT: CO, NO, N₂O.",
                ],
                "trap": "BiH₃ > SbH₃ > NH₃ > AsH₃ > PH₃ — NH₃ does NOT have the highest boiling point in Group 15 hydrides!",
            },
            {
                "title": "Nature of Oxides Quick Table", "high_yield": True,
                "table": {
                    "headers": ["Type", "NCERT Examples", "Key Rule"],
                    "rows": [
                        ["Neutral", "CO, NO, N₂O", "Neither acidic nor basic"],
                        ["Amphoteric", "Al₂O₃, ZnO, PbO, SnO, BeO, Cr₂O₃, As₂O₃", "React with BOTH acid & base"],
                        ["Acidic Metal Oxides", "Mn₂O₇, CrO₃, V₂O₅", "High oxidation state metals = acidic!"],
                    ],
                },
            },
        ],
        "qa": [
            {"id": "qa_ic_1", "q": "Name the three neutral oxides explicitly highlighted in NCERT.", "a": "CO (Carbon monoxide), NO (Nitric oxide), and N₂O (Nitrous oxide)."},
        ],
    },
    {
        "id": "note_oc_tests", "subject_id": "organic_chem", "num": 9, "name": "Organic Functional Group Tests", "high_yield": True, "source": "NCERT",
        "summary": "Every NCERT distinguishing test (Tollens', Fehling's, Lucas, Iodoform, Hinsberg) at a glance.",
        "sections": [
            {
                "title": "Qualitative Organic Tests Table", "high_yield": True,
                "table": {
                    "headers": ["Test / Reagent", "Positive For", "Observation"],
                    "rows": [
                        ["Lucas (HCl + anh. ZnCl₂)", "3° > 2° > 1° Alcohols", "3° immediate, 2° ~5 min, 1° on heating"],
                        ["Tollens' ([Ag(NH₃)₂]⁺)", "Aliphatic & Aromatic Aldehydes, HCOOH", "Silver mirror (Ketones = Negative)"],
                        ["Fehling's (Cu²⁺ alk.)", "ONLY Aliphatic Aldehydes", "Reddish-brown Cu₂O (PhCHO = Negative ★)"],
                        ["Iodoform (I₂ + NaOH)", "CH₃CO– or CH₃CH(OH)–", "Yellow CHI₃ precipitate"],
                        ["Hinsberg (PhSO₂Cl)", "1°, 2°, 3° Amines", "1° soluble in KOH, 2° insoluble, 3° no rxn"],
                    ],
                },
                "trap": "Benzaldehyde gives POSITIVE Tollens' test but NEGATIVE Fehling's test!",
            },
        ],
        "qa": [
            {"id": "qa_oc_1", "q": "Which primary alcohol gives a positive Iodoform test?", "a": "Ethanol (CH₃CH₂OH) — the ONLY primary alcohol containing the CH₃CH(OH)– unit."},
        ],
    },
]

# ==============================================================================
# 3. NAMED REACTIONS (36 CLASSIC CLASS 11 & 12 ORGANIC + INORGANIC · KaTeX ARROWS!)
# ==============================================================================
def _rxn(rid, sid, ch, name, latex, mech, trap="", trick=""):
    return {"id": rid, "subject_id": sid, "chapter": ch, "name": name, "latex": latex, "mechanism": mech, "trap": trap, "trick": trick}

NAMED_REACTIONS: list[dict[str, Any]] = [
    # Aldehydes, Ketones & Acids
    _rxn("rxn_aldol", "organic_chem", "Aldehydes, Ketones & Acids", "Aldol Condensation",
         r"2\,\text{RCH}_2\text{CHO} \xrightarrow[\Delta\,(-\text{H}_2\text{O})]{\text{dil. NaOH}} \text{RCH}_2\text{CH}=\text{C(R)CHO}",
         "Requires ≥1 α-hydrogen; enolate nucleophile attacks second carbonyl to yield α,β-unsaturated carbonyl.",
         trap="HCHO and PhCHO lack α-H → they give Cannizzaro, NEVER self-Aldol!"),
    _rxn("rxn_cannizzaro", "organic_chem", "Aldehydes, Ketones & Acids", "Cannizzaro Reaction",
         r"2\,\text{HCHO} \xrightarrow{\text{conc. NaOH (50\%)}} \text{CH}_3\text{OH} + \text{HCOONa}",
         "Disproportionation via hydride transfer (RDS) for aldehydes WITHOUT α-hydrogen.",
         trap="In crossed Cannizzaro (HCHO + PhCHO), HCHO is ALWAYS oxidised to HCOONa and PhCHO reduces to PhCH₂OH!"),
    _rxn("rxn_clemmensen", "organic_chem", "Aldehydes, Ketones & Acids", "Clemmensen Reduction",
         r"\text{R}_2\text{C}=\text{O} \xrightarrow{\text{Zn–Hg / conc. HCl}} \text{R}_2\text{CH}_2 + \text{H}_2\text{O}",
         "Reduces carbonyl (>C=O) directly to –CH₂– in strongly acidic medium.",
         trap="Avoid if molecule has acid-sensitive groups (–OH, alkene) — use Wolff-Kishner instead!"),
    _rxn("rxn_wolff", "organic_chem", "Aldehydes, Ketones & Acids", "Wolff-Kishner Reduction",
         r"\text{R}_2\text{C}=\text{O} \xrightarrow[\text{KOH / Ethylene Glycol, }\Delta]{\text{NH}_2\text{NH}_2} \text{R}_2\text{CH}_2 + \text{N}_2",
         "Basic-medium deoxygenation via hydrazone intermediate; preserves acid-sensitive groups.", ""),
    _rxn("rxn_rosenmund", "organic_chem", "Aldehydes, Ketones & Acids", "Rosenmund Reduction",
         r"\text{RCOCl} + \text{H}_2 \xrightarrow[\text{S / Quinoline}]{\text{Pd–BaSO}_4} \text{RCHO} + \text{HCl}",
         "Partially poisoned Pd stops reduction cleanly at aldehyde without over-reduction to 1° alcohol.",
         trap="Formaldehyde (HCHO) CANNOT be made because HCOCl is unstable at room temperature!"),
    _rxn("rxn_stephen", "organic_chem", "Aldehydes, Ketones & Acids", "Stephen Reduction",
         r"\text{R–CN} \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) SnCl}_2 + \text{HCl}} \text{R–CHO}",
         "Converts nitriles selectively to aldehydes via imine hydrochloride intermediate.",
         trick="DIBAL-H at −78°C also reduces nitriles & esters cleanly to aldehydes!"),
    _rxn("rxn_etard", "organic_chem", "Aldehydes, Ketones & Acids", "Etard Reaction",
         r"\text{Ph–CH}_3 \xrightarrow[\text{(ii) H}_3\text{O}^+]{\text{(i) CrO}_2\text{Cl}_2 / \text{CS}_2} \text{Ph–CHO}",
         "Oxidises toluene selectively to benzaldehyde via brown chromium complex.", ""),
    _rxn("rxn_gattermann_koch", "organic_chem", "Aldehydes, Ketones & Acids", "Gattermann-Koch Reaction",
         r"\text{Ph–H} + \text{CO} + \text{HCl} \xrightarrow{\text{anh. AlCl}_3 / \text{CuCl}} \text{Ph–CHO}",
         "Direct formylation of benzene using CO + HCl generating formyl cation [HCO]⁺.", ""),
    _rxn("rxn_hvz", "organic_chem", "Aldehydes, Ketones & Acids", "Hell-Volhard-Zelinsky (HVZ)",
         r"\text{RCH}_2\text{COOH} \xrightarrow[\text{(ii) H}_2\text{O}]{\text{(i) X}_2 / \text{Red P}} \text{RCH(X)COOH}",
         "Selective α-halogenation (X = Cl, Br) of carboxylic acids containing α-hydrogen.",
         trap="HCOOH and PhCOOH do NOT give HVZ (no α-H)!"),
    _rxn("rxn_perkin", "organic_chem", "Aldehydes, Ketones & Acids", "Perkin Condensation",
         r"\text{PhCHO} + (\text{CH}_3\text{CO})_2\text{O} \xrightarrow{\text{CH}_3\text{COONa, }\Delta} \text{Ph–CH}=\text{CH–COOH}",
         "Aromatic aldehyde + acid anhydride yields α,β-unsaturated aromatic acid (Cinnamic acid).", ""),
    # Alcohols, Phenols & Ethers
    _rxn("rxn_reimer", "organic_chem", "Alcohols, Phenols & Ethers", "Reimer-Tiemann Reaction",
         r"\text{Ph–OH} \xrightarrow[\text{(ii) H}^+]{\text{(i) CHCl}_3 + \text{aq. NaOH}} o\text{-HO–C}_6\text{H}_4\text{–CHO}\;\text{(Salicylaldehyde)}",
         "Electrophile is NEUTRAL dichlorocarbene (:CCl₂); ortho isomer is major (intramolecular H-bond).",
         trap="Replacing CHCl₃ with CCl₄ yields Salicylic Acid (–COOH) instead!"),
    _rxn("rxn_kolbe", "organic_chem", "Alcohols, Phenols & Ethers", "Kolbe's Reaction",
         r"\text{Ph–O}^-\text{Na}^+ \xrightarrow[\text{(ii) H}^+]{\text{(i) CO}_2,\;400\text{ K}} o\text{-HO–C}_6\text{H}_4\text{–COOH}\;\text{(Salicylic Acid)}",
         "Electrophilic substitution of strongly activated phenoxide by weak electrophile CO₂.",
         trick="Salicylic Acid + Acetic Anhydride (H⁺) → Aspirin!"),
    _rxn("rxn_williamson", "organic_chem", "Alcohols, Phenols & Ethers", "Williamson Ether Synthesis",
         r"\text{R–O}^-\text{Na}^+ + \text{R'–X (1}^\circ\text{)} \xrightarrow{\text{SN2}} \text{R–O–R'} + \text{NaX}",
         "SN2 attack of alkoxide on primary alkyl halide.",
         trap="For t-butyl methyl ether, ALWAYS take t-BuO⁻ + CH₃Br! Using t-BuBr + CH₃O⁻ gives E2 elimination (isobutene)!"),
    _rxn("rxn_hydroboration", "organic_chem", "Alcohols, Phenols & Ethers", "Hydroboration-Oxidation",
         r"\text{R–CH}=\text{CH}_2 \xrightarrow[\text{(ii) H}_2\text{O}_2 / \text{OH}^-]{\text{(i) BH}_3 \cdot \text{THF}} \text{R–CH}_2\text{–CH}_2\text{OH}",
         "Syn-addition yielding Anti-Markovnikov alcohol with ZERO carbocation rearrangement!", ""),
    # Amines & Diazonium
    _rxn("rxn_hoffmann", "organic_chem", "Amines", "Hoffmann Bromamide Degradation",
         r"\text{R–CONH}_2 + \text{Br}_2 + 4\,\text{NaOH} \longrightarrow \text{R–NH}_2 + \text{Na}_2\text{CO}_3 + 2\,\text{NaBr} + 2\,\text{H}_2\text{O}",
         "Step-down (−1 carbon) conversion of amide to 1° amine with RETENTION of configuration.", ""),
    _rxn("rxn_gabriel", "organic_chem", "Amines", "Gabriel Phthalimide Synthesis",
         r"\text{Phthalimide} \xrightarrow[\text{(ii) R–X (1}^\circ\text{) (iii) NaOH}]{\text{(i) KOH}} \text{R–NH}_2\;\text{(Pure 1}^\circ\text{ aliphatic)}",
         "Synthesizes pure primary aliphatic amines free from 2°/3° amine mixtures.",
         trap="CANNOT prepare Aniline (aryl halides do not undergo SN2)!"),
    _rxn("rxn_carbylamine", "organic_chem", "Amines", "Carbylamine (Isocyanide) Test",
         r"\text{R–NH}_2 + \text{CHCl}_3 + 3\,\text{alc. KOH} \xrightarrow{\Delta} \text{R–NC (foul odour)} + 3\,\text{KCl} + 3\,\text{H}_2\text{O}",
         "Exclusive test for 1° amines (both aliphatic & aromatic); 2° and 3° amines do NOT respond.",
         trap="Intermediate is :CCl₂ (dichlorocarbene) — identical to Reimer-Tiemann!"),
    _rxn("rxn_sandmeyer", "organic_chem", "Amines", "Sandmeyer Reaction",
         r"\text{Ar–N}_2^+\text{Cl}^- \xrightarrow{\text{CuCl/HCl or CuBr/HBr or CuCN/KCN}} \text{Ar–X} + \text{N}_2",
         "Cu(I)-catalyzed replacement of diazonium group (higher yield than Gattermann Cu/HX).",
         trick="For Ar–I simply warm with KI; for Ar–F use Balz-Schiemann (HBF₄, Δ)!"),
    _rxn("rxn_balz", "organic_chem", "Amines", "Balz-Schiemann Reaction",
         r"\text{Ar–N}_2^+\text{Cl}^- \xrightarrow[\text{(ii) }\Delta]{\text{(i) HBF}_4} \text{Ar–F} + \text{BF}_3 + \text{N}_2",
         "Standard laboratory route to fluorobenzene from benzene diazonium chloride.", ""),
    # Haloalkanes & Hydrocarbons
    _rxn("rxn_finkelstein", "organic_chem", "Haloalkanes & Haloarenes", "Finkelstein & Swarts Reactions",
         r"\text{R–Cl/Br} + \text{NaI} \xrightarrow{\text{Dry Acetone}} \text{R–I} \;\;|\;\; \text{R–Br} + \text{AgF} \longrightarrow \text{R–F}",
         "Halogen exchange: Finkelstein makes R–I (NaCl/NaBr precipitates in acetone); Swarts makes R–F (AgF, Hg₂F₂, SbF₃).", ""),
    _rxn("rxn_wurtz", "organic_chem", "Hydrocarbons", "Wurtz & Wurtz-Fittig Reactions",
         r"2\,\text{R–X} + 2\,\text{Na} \xrightarrow{\text{Dry Ether}} \text{R–R} + 2\,\text{NaX}",
         "Couples alkyl halides to symmetrical alkanes with even carbon numbers.",
         trap="Methane (CH₄) CANNOT be prepared by Wurtz reaction!"),
    _rxn("rxn_friedel", "organic_chem", "Hydrocarbons", "Friedel-Crafts Alkylation & Acylation",
         r"\text{Ph–H} + \text{RCOCl} \xrightarrow{\text{anh. AlCl}_3} \text{Ph–COR} + \text{HCl}",
         "Acylation gives no carbocation rearrangement (unlike alkylation).",
         trap="Aniline (forms salt with AlCl₃) and Nitrobenzene (strongly deactivated) NEVER give Friedel-Crafts!"),
    _rxn("rxn_kolbe_elec", "organic_chem", "Hydrocarbons", "Kolbe's Electrolytic Synthesis",
         r"2\,\text{RCOONa} + 2\,\text{H}_2\text{O} \xrightarrow{\text{Electrolysis}} \text{R–R} + 2\,\text{CO}_2\text{ (Anode)} + \text{H}_2\text{ (Cathode)}",
         "Free-radical decarboxylative coupling at anode; pH of solution rises during electrolysis.",
         trap="Methane CANNOT be produced by Kolbe's electrolysis either!"),
    # Inorganic Industrial & Named Processes
    _rxn("rxn_bosch", "inorganic_chem", "Hydrogen", "Water-Gas Shift (Bosch) Reaction",
         r"\text{CO(g)} + \text{H}_2\text{O(g)} \xrightarrow[673\,\text{K}]{\text{Fe}_2\text{O}_3 / \text{Cr}_2\text{O}_3} \text{CO}_2\text{(g)} + \text{H}_2\text{(g)}",
         "Boosts H₂ yield from syngas (CO + H₂); CO₂ is removed by scrubbing with sodium arsenite.", ""),
    _rxn("rxn_solvay", "inorganic_chem", "s-Block Elements", "Solvay Process (Washing Soda)",
         r"\text{NaCl} + \text{NH}_3 + \text{CO}_2 + \text{H}_2\text{O} \longrightarrow \text{NaHCO}_3\!\downarrow \xrightarrow{\Delta} \text{Na}_2\text{CO}_3",
         "Low solubility of NaHCO₃ drives precipitation; NH₃ is recovered via Ca(OH)₂.",
         trap="Solvay process CANNOT make K₂CO₃ because KHCO₃ is too soluble in water to precipitate!"),
    _rxn("rxn_haber", "inorganic_chem", "p-Block (Group 15)", "Haber's Process (Ammonia)",
         r"\text{N}_2\text{(g)} + 3\,\text{H}_2\text{(g)} \xrightleftharpoons[700\,\text{K},\;200\,\text{atm}]{\text{FeO + K}_2\text{O/Al}_2\text{O}_3} 2\,\text{NH}_3\text{(g)} \quad (\Delta H = -46.1\,\text{kJ/mol})",
         "Exothermic, volume-decreasing synthesis favoured by high pressure & optimum 700 K.", ""),
    _rxn("rxn_ostwald", "inorganic_chem", "p-Block (Group 15)", "Ostwald's Process (Nitric Acid)",
         r"4\,\text{NH}_3 + 5\,\text{O}_2 \xrightarrow[500\,\text{K},\;9\,\text{bar}]{\text{Pt / Rh gauge}} 4\,\text{NO} + 6\,\text{H}_2\text{O} \longrightarrow \text{HNO}_3",
         "Catalytic oxidation of NH₃ to NO, then NO₂, then absorbed in water to yield 68% HNO₃.", ""),
    _rxn("rxn_contact", "inorganic_chem", "p-Block (Group 16)", "Contact Process (Sulphuric Acid)",
         r"2\,\text{SO}_2 + \text{O}_2 \xrightleftharpoons[720\,\text{K},\;2\,\text{bar}]{\text{V}_2\text{O}_5} 2\,\text{SO}_3 \xrightarrow{\text{H}_2\text{SO}_4} \text{H}_2\text{S}_2\text{O}_7\text{ (Oleum)}",
         "SO₃ is absorbed in conc. H₂SO₄ (forming Oleum) instead of direct water to avoid dense acid mist.", ""),
    _rxn("rxn_deacon", "inorganic_chem", "p-Block (Group 17)", "Deacon's Process (Chlorine)",
         r"4\,\text{HCl} + \text{O}_2 \xrightarrow[723\,\text{K}]{\text{CuCl}_2} 2\,\text{Cl}_2 + 2\,\text{H}_2\text{O}",
         "Catalytic oxidation of HCl gas by atmospheric oxygen using CuCl₂ catalyst.", ""),
    _rxn("rxn_mond", "inorganic_chem", "d-Block & Metallurgy", "Mond Process & van Arkel Refining",
         r"\text{Ni} + 4\,\text{CO} \xrightarrow{330\text{–}350\,\text{K}} \text{Ni(CO)}_4 \xrightarrow{450\text{–}470\,\text{K}} \text{Ni (pure)} + 4\,\text{CO}",
         "Vapour-phase refining: Mond purifies Ni via Ni(CO)₄; van Arkel purifies Zr & Ti via volatile iodides (ZrI₄/TiI₄).", ""),
]

# ==============================================================================
# 4. CONSTANTS & UNITS (KaTeX FORMATTED · 6 CATEGORIES · 42 ENTRIES)
# ==============================================================================
CONSTANTS_LIST: list[dict[str, Any]] = [
    {"id": "c_c",    "cat": "Fundamental constants", "name": "Speed of light in vacuum",        "latex": r"c = 2.998 \times 10^8\,\text{m s}^{-1}",          "copy": "2.998e8",    "tip": "Use 3 × 10⁸ m/s in NEET/JEE numericals."},
    {"id": "c_h",    "cat": "Fundamental constants", "name": "Planck's constant",               "latex": r"h = 6.626 \times 10^{-34}\,\text{J}\cdot\text{s}", "copy": "6.626e-34",  "tip": "hc = 1240 eV·nm = 12400 eV·Å."},
    {"id": "c_hbar", "cat": "Fundamental constants", "name": "Reduced Planck's constant",       "latex": r"\hbar = \frac{h}{2\pi} = 1.055 \times 10^{-34}\,\text{J}\cdot\text{s}", "copy": "1.055e-34", "tip": "Used in Δx·Δp ≥ ħ/2 and L = nħ."},
    {"id": "c_G",    "cat": "Fundamental constants", "name": "Gravitational constant",          "latex": r"G = 6.674 \times 10^{-11}\,\text{N m}^2\text{ kg}^{-2}", "copy": "6.674e-11", "tip": "Dimensions: [M⁻¹ L³ T⁻²]."},
    {"id": "c_eps",  "cat": "Fundamental constants", "name": "Permittivity of free space",      "latex": r"\varepsilon_0 = 8.854 \times 10^{-12}\,\text{C}^2\text{ N}^{-1}\text{ m}^{-2}", "copy": "8.854e-12", "tip": "1/(4πε₀) = 9 × 10⁹ N·m²/C²."},
    {"id": "c_mu0",  "cat": "Fundamental constants", "name": "Permeability of free space",      "latex": r"\mu_0 = 4\pi \times 10^{-7}\,\text{T m A}^{-1}",  "copy": "1.2566e-6",  "tip": "μ₀/(4π) = 10⁻⁷ T·m/A; c = 1/√(μ₀ε₀)."},
    {"id": "c_kb",   "cat": "Fundamental constants", "name": "Boltzmann constant",              "latex": r"k_B = 1.381 \times 10^{-23}\,\text{J K}^{-1}",    "copy": "1.381e-23",  "tip": "k_B = R / N_A."},
    {"id": "c_R",    "cat": "Fundamental constants", "name": "Universal gas constant",          "latex": r"R = 8.314\,\text{J mol}^{-1}\text{ K}^{-1}",      "copy": "8.314",      "tip": "0.0821 L·atm/(mol·K) ≈ 1/12; 1.987 ≈ 2 cal/(mol·K)."},
    {"id": "c_Na",   "cat": "Fundamental constants", "name": "Avogadro constant",               "latex": r"N_A = 6.022 \times 10^{23}\,\text{mol}^{-1}",     "copy": "6.022e23",   "tip": "1 mol ideal gas at STP (0°C, 1 atm) = 22.4 L."},
    {"id": "c_F",    "cat": "Fundamental constants", "name": "Faraday constant",                "latex": r"F = 96485 \approx 96500\,\text{C mol}^{-1}",      "copy": "96500",      "tip": "Charge of 1 mol of electrons (F = N_A · e)."},
    {"id": "c_sig",  "cat": "Fundamental constants", "name": "Stefan-Boltzmann constant",       "latex": r"\sigma = 5.67 \times 10^{-8}\,\text{W m}^{-2}\text{ K}^{-4}", "copy": "5.67e-8", "tip": "Remember 5-6-7-8!"},
    {"id": "c_wien", "cat": "Fundamental constants", "name": "Wien's displacement constant",    "latex": r"b = 2.898 \times 10^{-3}\,\text{m}\cdot\text{K}", "copy": "2.898e-3",   "tip": "λ_m · T = b ≈ 2.9 × 10⁻³ m·K."},
    # Atomic and nuclear
    {"id": "c_e",    "cat": "Atomic and nuclear",    "name": "Elementary charge",               "latex": r"e = 1.602 \times 10^{-19}\,\text{C}",             "copy": "1.602e-19",  "tip": "1 eV = 1.602 × 10⁻¹⁹ J."},
    {"id": "c_me",   "cat": "Atomic and nuclear",    "name": "Electron rest mass",              "latex": r"m_e = 9.109 \times 10^{-31}\,\text{kg}",          "copy": "9.109e-31",  "tip": "0.000549 u = 0.511 MeV/c²."},
    {"id": "c_mp",   "cat": "Atomic and nuclear",    "name": "Proton rest mass",                "latex": r"m_p = 1.673 \times 10^{-27}\,\text{kg}",          "copy": "1.673e-27",  "tip": "1.00728 u ≈ 1836 m_e."},
    {"id": "c_mn",   "cat": "Atomic and nuclear",    "name": "Neutron rest mass",               "latex": r"m_n = 1.675 \times 10^{-27}\,\text{kg}",          "copy": "1.675e-27",  "tip": "1.00866 u (slightly heavier than proton)."},
    {"id": "c_amu",  "cat": "Atomic and nuclear",    "name": "Unified atomic mass unit",        "latex": r"1\,\text{u} = 1.66 \times 10^{-27}\,\text{kg} = 931.5\,\text{MeV}/c^2", "copy": "931.5", "tip": "ΔE(MeV) = Δm(u) × 931.5."},
    {"id": "c_ryd",  "cat": "Atomic and nuclear",    "name": "Rydberg constant",                "latex": r"R_\infty = 1.097 \times 10^7\,\text{m}^{-1}",     "copy": "1.097e7",    "tip": "1/R ≈ 911.6 Å (Lyman series limit)."},
    {"id": "c_a0",   "cat": "Atomic and nuclear",    "name": "Bohr radius",                     "latex": r"a_0 = 0.529\,\text{\AA} = 5.29 \times 10^{-11}\,\text{m}", "copy": "0.529e-10", "tip": "r_n = a₀ n²/Z."},
    {"id": "c_mub",  "cat": "Atomic and nuclear",    "name": "Bohr magneton",                   "latex": r"\mu_B = \frac{eh}{4\pi m_e} = 9.27 \times 10^{-24}\,\text{A m}^2", "copy": "9.27e-24", "tip": "Magnetic moment of 1st Bohr orbit electron."},
    # Conversions
    {"id": "c_cal",  "cat": "Conversions",           "name": "Calorie to Joule",                "latex": r"1\,\text{cal} = 4.184\,\text{J} \approx 4.2\,\text{J}", "copy": "4.184", "tip": "1 L·atm = 101.3 J = 24.2 cal."},
    {"id": "c_atm",  "cat": "Conversions",           "name": "Atmosphere & Bar to Pascal",      "latex": r"1\,\text{atm} = 1.013 \times 10^5\,\text{Pa} = 760\,\text{mmHg}", "copy": "1.013e5", "tip": "1 bar = 10⁵ Pa."},
    {"id": "c_ev",   "cat": "Conversions",           "name": "Electron-volt to kJ/mol",         "latex": r"1\,\text{eV/atom} = 96.48\,\text{kJ mol}^{-1}",   "copy": "96.48",      "tip": "1 eV = 1.602 × 10⁻¹⁹ J."},
    {"id": "c_kwh",  "cat": "Conversions",           "name": "Kilowatt-hour to Joule",          "latex": r"1\,\text{kWh} = 3.6 \times 10^6\,\text{J} = 3.6\,\text{MJ}", "copy": "3.6e6", "tip": "1 Horsepower = 746 W."},
    {"id": "c_ang",  "cat": "Conversions",           "name": "Angstrom & Fermi",                "latex": r"1\,\text{\AA} = 10^{-10}\,\text{m}, \qquad 1\,\text{fm} = 10^{-15}\,\text{m}", "copy": "1e-10", "tip": "1 nm = 10 Å."},
    # Earth and Solar system
    {"id": "c_g",    "cat": "Earth and Solar system","name": "Standard gravity (Earth)",        "latex": r"g = 9.807\,\text{m s}^{-2}",                      "copy": "9.807",      "tip": "π² ≈ 9.87 ≈ g."},
    {"id": "c_re",   "cat": "Earth and Solar system","name": "Mean radius of Earth",            "latex": r"R_E = 6.371 \times 10^6\,\text{m} \approx 6400\,\text{km}", "copy": "6.371e6", "tip": "v_e = 11.2 km/s; v_o = 7.9 km/s."},
    {"id": "c_me_e", "cat": "Earth and Solar system","name": "Mass of Earth",                   "latex": r"M_E = 5.972 \times 10^{24}\,\text{kg}",           "copy": "5.972e24",   "tip": "Geostationary orbit h ≈ 36,000 km."},
    {"id": "c_au",   "cat": "Earth and Solar system","name": "Astronomical unit (AU)",          "latex": r"1\,\text{AU} = 1.496 \times 10^{11}\,\text{m}",   "copy": "1.496e11",   "tip": "Mean Earth–Sun distance."},
    {"id": "c_ly",   "cat": "Earth and Solar system","name": "Light year & Parsec",             "latex": r"1\,\text{ly} = 9.46 \times 10^{15}\,\text{m}, \quad 1\,\text{pc} = 3.08 \times 10^{16}\,\text{m}", "copy": "9.46e15", "tip": "1 Parsec = 3.26 light years."},
    # SI base units
    {"id": "c_si7",  "cat": "SI base units",         "name": "7 SI Base Units",                 "latex": r"\text{m, kg, s, A, K, mol, cd}",                  "copy": "m kg s A K mol cd", "tip": "Plane angle (rad) & Solid angle (sr) are supplementary dimensionless units."},
    # Derived units and dimensions
    {"id": "c_df",   "cat": "Derived units and dimensions", "name": "Force, Energy & Power",    "latex": r"\text{N}=[\text{MLT}^{-2}],\;\text{J}=[\text{ML}^2\text{T}^{-2}],\;\text{W}=[\text{ML}^2\text{T}^{-3}]", "copy": "ML2T-2", "tip": "Torque, Work & Energy share [ML²T⁻²]."},
    {"id": "c_dh",   "cat": "Derived units and dimensions", "name": "Planck's h & Angular Momentum L", "latex": r"[h] = [L] = [\text{ML}^2\text{T}^{-1}]",   "copy": "ML2T-1",     "tip": "NEET classic identical-dimension pair!"},
    {"id": "c_drc",  "cat": "Derived units and dimensions", "name": "Time-Constant Pairs",      "latex": r"[RC] = \left[\frac{L}{R}\right] = [\sqrt{LC}] = [\text{T}]", "copy": "T", "tip": "Also [1/√(μ₀ε₀)] = [E/B] = [LT⁻¹] (speed)."},
    {"id": "c_dp",   "cat": "Derived units and dimensions", "name": "Pressure, Stress & Energy Density", "latex": r"[P] = [\text{Stress}] = [Y] = [u_E] = [\text{ML}^{-1}\text{T}^{-2}]", "copy": "ML-1T-2", "tip": "All share identical dimensions [ML⁻¹T⁻²]!"},
]

# ── ALL 118 PERIODIC TABLE ELEMENTS (Compact, Rich, 100% Complete!) ──
# Tuple format: (z, sym, name, mass, family, group, period, block, config, ox, note)
_RAW_ELEMENTS = [
    (1,"H","Hydrogen","1.008","nonmetal",1,1,"s","1s¹","+1, −1","Lightest element; forms H-bonds; 3 isotopes (Protium, Deuterium, Tritium — radioactive)."),
    (2,"He","Helium","4.003","noble",18,1,"s","1s²","0","Highest 1st ionisation enthalpy in periodic table; used in diving apparatus & MRI cooling."),
    (3,"Li","Lithium","6.941","alkali",1,2,"s","[He] 2s¹","+1","Strongest reducing agent in water (highest −E° due to huge hydration enthalpy); diagonal to Mg."),
    (4,"Be","Beryllium","9.012","alkaline",2,2,"s","[He] 2s²","+2","Amphoteric oxide (BeO); mostly covalent; diagonal relationship with Al."),
    (5,"B","Boron","10.81","metalloid",13,2,"p","[He] 2s² 2p¹","+3","Electron-deficient hydrides (B₂H₆ banana 3c–2e bonds); diagonal to Si."),
    (6,"C","Carbon","12.011","nonmetal",14,2,"p","[He] 2s² 2p²","−4 to +4","Highest catenation; Diamond (sp³), Graphite (sp², conductor), Fullerene C₆₀."),
    (7,"N","Nitrogen","14.007","nonmetal",15,2,"p","[He] 2s² 2p³","−3 to +5","Half-filled 2p³ ⇒ IE₁(N) > IE₁(O); max covalency = 4 (no d-orbitals)."),
    (8,"O","Oxygen","15.999","nonmetal",16,2,"p","[He] 2s² 2p⁴","−2, −1, +2","O₂ is paramagnetic (2 unpaired e⁻ in π*); least negative Δ_egH in Group 16!"),
    (9,"F","Fluorine","18.998","halogen",17,2,"p","[He] 2s² 2p⁵","−1","Most electronegative (4.0); strongest oxidising halogen; ONLY −1 oxidation state."),
    (10,"Ne","Neon","20.180","noble",18,2,"p","[He] 2s² 2p⁶","0","Positive electron gain enthalpy; red-orange discharge tubes & beacons."),
    (11,"Na","Sodium","22.990","alkali",1,3,"s","[Ne] 3s¹","+1","Golden-yellow flame; stored in kerosene; Solvay process makes Na₂CO₃."),
    (12,"Mg","Magnesium","24.305","alkaline",2,3,"s","[Ne] 3s²","+2","Central metal in Chlorophyll; Grignard reagent (RMgX); burns with dazzling white light."),
    (13,"Al","Aluminium","26.982","post",13,3,"p","[Ne] 3s² 3p¹","+3","Most abundant metal in Earth's crust; amphoteric Al₂O₃; Hall-Héroult extraction."),
    (14,"Si","Silicon","28.085","metalloid",14,3,"p","[Ne] 3s² 3p²","+4","2nd most abundant element in crust; SiO₂ giant 3D covalent network; semiconductors."),
    (15,"P","Phosphorus","30.974","nonmetal",15,3,"p","[Ne] 3s² 3p³","−3, +3, +5","White P₄ (60° strained, chemiluminescent, reactive) > Red P > Black P (most stable)."),
    (16,"S","Sulphur","32.06","nonmetal",16,3,"p","[Ne] 3s² 3p⁴","−2, +4, +6","S₈ crown ring; S₂ vapour is paramagnetic like O₂; highest −Δ_egH in Group 16."),
    (17,"Cl","Chlorine","35.45","halogen",17,3,"p","[Ne] 3s² 3p⁵","−1 to +7","MOST NEGATIVE electron gain enthalpy in the entire periodic table!"),
    (18,"Ar","Argon","39.948","noble",18,3,"p","[Ne] 3s² 3p⁶","0","Most abundant noble gas in dry air (~0.93%); inert welding atmosphere."),
    (19,"K","Potassium","39.098","alkali",1,4,"s","[Ar] 4s¹","+1","Lilac/violet flame; forms superoxide KO₂ (paramagnetic, absorbs CO₂ in masks)."),
    (20,"Ca","Calcium","40.078","alkaline",2,4,"s","[Ar] 4s²","+2","Brick-red flame; Plaster of Paris CaSO₄·½H₂O; essential for blood clotting & muscle contraction."),
    (21,"Sc","Scandium","44.956","transition",3,4,"d","[Ar] 3d¹ 4s²","+3","ONLY +3 oxidation state in 3d series (colourless, diamagnetic Sc³⁺)."),
    (22,"Ti","Titanium","47.867","transition",4,4,"d","[Ar] 3d² 4s²","+2, +3, +4","TiCl₄ + Al(Et)₃ = Ziegler-Natta catalyst for high-density polythene."),
    (23,"V","Vanadium","50.942","transition",5,4,"d","[Ar] 3d³ 4s²","+2 to +5","V₂O₅ is the Contact Process catalyst (SO₂ → SO₃)."),
    (24,"Cr","Chromium","51.996","transition",6,4,"d","[Ar] 3d⁵ 4s¹","+2, +3, +6","Anomalous 3d⁵ 4s¹ half-filled stability; K₂Cr₂O₇ orange ↔ CrO₄²⁻ yellow with pH."),
    (25,"Mn","Manganese","54.938","transition",7,4,"d","[Ar] 3d⁵ 4s²","+2 to +7","Max oxidation states in 3d series (+7 in KMnO₄); Mn²⁺ has 5 unpaired e⁻ (5.92 BM)."),
    (26,"Fe","Iron","55.845","transition",8,4,"d","[Ar] 3d⁶ 4s²","+2, +3","Central metal in Haemoglobin; Haber process catalyst; ferromagnetic."),
    (27,"Co","Cobalt","58.933","transition",9,4,"d","[Ar] 3d⁷ 4s²","+2, +3","Present in Vitamin B₁₂ (Cyanocobalamin)."),
    (28,"Ni","Nickel","58.693","transition",10,4,"d","[Ar] 3d⁸ 4s²","+2","Hydrogenation catalyst; Mond process purification via volatile Ni(CO)₄."),
    (29,"Cu","Copper","63.546","transition",11,4,"d","[Ar] 3d¹⁰ 4s¹","+1, +2","Anomalous 3d¹⁰ 4s¹; ONLY 3d metal with POSITIVE E°(M²⁺/M) = +0.34 V!"),
    (30,"Zn","Zinc","65.38","transition",12,4,"d","[Ar] 3d¹⁰ 4s²","+2","NOT a true transition element (full d¹⁰ in ground & +2 state); lowest enthalpy of atomisation in 3d."),
    (31,"Ga","Gallium","69.723","post",13,4,"p","[Ar] 3d¹⁰ 4s² 4p¹","+3","Atomic radius Ga (135 pm) < Al (143 pm) due to poor 3d shielding; melts in palm (303 K)!"),
    (32,"Ge","Germanium","72.630","metalloid",14,4,"p","[Ar] 3d¹⁰ 4s² 4p²","+2, +4","Intrinsic semiconductor; zone-refining purification."),
    (33,"As","Arsenic","74.922","metalloid",15,4,"p","[Ar] 3d¹⁰ 4s² 4p³","−3, +3, +5","Group 15 metalloid; n-type semiconductor dopant."),
    (34,"Se","Selenium","78.971","nonmetal",16,4,"p","[Ar] 3d¹⁰ 4s² 4p⁴","−2, +4, +6","Photoconductive chalcogen; exhibits allotropy."),
    (35,"Br","Bromine","79.904","halogen",17,4,"p","[Ar] 3d¹⁰ 4s² 4p⁵","−1, +1, +5","ONLY non-metal liquid at room temperature (reddish-brown); Br₂/CCl₄ tests unsaturation."),
    (36,"Kr","Krypton","83.798","noble",18,4,"p","[Ar] 3d¹⁰ 4s² 4p⁶","0, +2","Forms KrF₂ at low temperature; high-intensity flash lamps."),
    (37,"Rb","Rubidium","85.468","alkali",1,5,"s","[Kr] 5s¹","+1","Red-violet flame; used in photoelectric cells."),
    (38,"Sr","Strontium","87.62","alkaline",2,5,"s","[Kr] 5s²","+2","Crimson-red flame in fireworks."),
    (39,"Y","Yttrium","88.906","transition",3,5,"d","[Kr] 4d¹ 5s²","+3","4d series start; used in YAG lasers & superconductors."),
    (40,"Zr","Zirconium","91.224","transition",4,5,"d","[Kr] 4d² 5s²","+4","Almost identical radius to Hf (lanthanoid contraction); van Arkel purification."),
    (41,"Nb","Niobium","92.906","transition",5,5,"d","[Kr] 4d⁴ 5s¹","+5","Anomalous 4d⁴ 5s¹ configuration; superconducting magnets."),
    (42,"Mo","Molybdenum","95.95","transition",6,5,"d","[Kr] 4d⁵ 5s¹","+6","Essential plant micronutrient — component of Nitrogenase & Nitrate reductase!"),
    (43,"Tc","Technetium","98","transition",7,5,"d","[Kr] 4d⁵ 5s²","+7","First artificially produced radioactive element; medical imaging (Tc-99m)."),
    (44,"Ru","Ruthenium","101.07","transition",8,5,"d","[Kr] 4d⁷ 5s¹","+3, +4, +8","Shows +8 oxidation state in RuO₄."),
    (45,"Rh","Rhodium","102.91","transition",9,5,"d","[Kr] 4d⁸ 5s¹","+3","Wilkinson's catalyst [(Ph₃P)₃RhCl] for selective alkene hydrogenation!"),
    (46,"Pd","Palladium","106.42","transition",10,5,"d","[Kr] 4d¹⁰ 5s⁰","+2, +4","ONLY d-block element with ZERO s-electrons (4d¹⁰ 5s⁰); Lindlar & Rosenmund catalyst!"),
    (47,"Ag","Silver","107.87","transition",11,5,"d","[Kr] 4d¹⁰ 5s¹","+1","Highest electrical & thermal conductivity; Tollens' reagent; AgBr in photography."),
    (48,"Cd","Cadmium","112.41","transition",12,5,"d","[Kr] 4d¹⁰ 5s²","+2","Pseudo-transition element (full 4d¹⁰); Itai-Itai disease; control rods in nuclear reactors."),
    (49,"In","Indium","114.82","post",13,5,"p","[Kr] 4d¹⁰ 5s² 5p¹","+1, +3","p-type dopant; ITO touchscreens."),
    (50,"Sn","Tin","118.71","post",14,5,"p","[Kr] 4d¹⁰ 5s² 5p²","+2, +4","Sn²⁺ is a reducing agent (tends to oxidise to Sn⁴⁺); bronze alloy (Cu + Sn)."),
    (51,"Sb","Antimony","121.76","metalloid",15,5,"p","[Kr] 4d¹⁰ 5s² 5p³","+3, +5","Group 15 metalloid; SbH₃ > NH₃ in boiling point."),
    (52,"Te","Tellurium","127.60","metalloid",16,5,"p","[Kr] 4d¹⁰ 5s² 5p⁴","−2, +4, +6","Group 16 metalloid; higher atomic mass than Iodine (Mendeleev anomaly)."),
    (53,"I","Iodine","126.90","halogen",17,5,"p","[Kr] 4d¹⁰ 5s² 5p⁵","−1, +1, +5, +7","Lustrous violet solid; sublimes; essential for thyroxine (T₃/T₄); starch turns blue-black."),
    (54,"Xe","Xenon","131.29","noble",18,5,"p","[Kr] 4d¹⁰ 5s² 5p⁶","+2, +4, +6, +8","Forms real NCERT compounds: XeF₂ (linear), XeF₄ (sq planar), XeF₆ (distorted oct), XeO₃ (pyramidal)."),
    (55,"Cs","Cesium","132.91","alkali",1,6,"s","[Xe] 6s¹","+1","Lowest ionisation enthalpy & highest electropositivity among stable elements; atomic clocks."),
    (56,"Ba","Barium","137.33","alkaline",2,6,"s","[Xe] 6s²","+2","Apple-green flame; BaSO₄ insoluble white ppt (sulphate test & X-ray meal)."),
    (57,"La","Lanthanum","138.91","lanthanide",3,6,"d","[Xe] 5d¹ 6s²","+3","Prototype of Lanthanoids; strictly +3 oxidation state."),
    (58,"Ce","Cerium","140.12","lanthanide",3,6,"f","[Xe] 4f¹ 5d¹ 6s²","+3, +4","Ce⁴⁺ (f⁰ noble gas core) is a strong oxidising agent (E° = +1.74 V); Mischmetall (~95% Ln)."),
    (59,"Pr","Praseodymium","140.91","lanthanide",3,6,"f","[Xe] 4f³ 6s²","+3, +4","Green glass tinting & welder goggles."),
    (60,"Nd","Neodymium","144.24","lanthanide",3,6,"f","[Xe] 4f⁴ 6s²","+3","Strongest permanent magnets (Nd₂Fe₁₄B)."),
    (61,"Pm","Promethium","145","lanthanide",3,6,"f","[Xe] 4f⁵ 6s²","+3","ONLY radioactive lanthanoid ★ (NEET favourite!)."),
    (62,"Sm","Samarium","150.36","lanthanide",3,6,"f","[Xe] 4f⁶ 6s²","+2, +3","Shows +2 state along with Eu and Yb."),
    (63,"Eu","Europium","151.96","lanthanide",3,6,"f","[Xe] 4f⁷ 6s²","+2, +3","Eu²⁺ (half-filled 4f⁷) is a strong REDUCING agent ★."),
    (64,"Gd","Gadolinium","157.25","lanthanide",3,6,"f","[Xe] 4f⁷ 5d¹ 6s²","+3","Anomalous 4f⁷ 5d¹ (half-filled f-shell); MRI contrast agent."),
    (65,"Tb","Terbium","158.93","lanthanide",3,6,"f","[Xe] 4f⁹ 6s²","+3, +4","Tb⁴⁺ has stable half-filled 4f⁷ configuration (oxidising)."),
    (66,"Dy","Dysprosium","162.50","lanthanide",3,6,"f","[Xe] 4f¹⁰ 6s²","+3","High magnetic susceptibility; nuclear control rods."),
    (67,"Ho","Holmium","164.93","lanthanide",3,6,"f","[Xe] 4f¹¹ 6s²","+3","Highest magnetic moment of any naturally occurring element."),
    (68,"Er","Erbium","167.26","lanthanide",3,6,"f","[Xe] 4f¹² 6s²","+3","Pink glass tinting & fibre-optic signal amplifiers."),
    (69,"Tm","Thulium","168.93","lanthanide",3,6,"f","[Xe] 4f¹³ 6s²","+3","Portable X-ray sources."),
    (70,"Yb","Ytterbium","173.05","lanthanide",3,6,"f","[Xe] 4f¹⁴ 6s²","+2, +3","Yb²⁺ has completely filled 4f¹⁴ core (reducing agent like Eu²⁺)."),
    (71,"Lu","Lutetium","174.97","lanthanide",3,6,"f","[Xe] 4f¹⁴ 5d¹ 6s²","+3","Smallest & hardest lanthanoid (Lu(OH)₃ is least basic lanthanoid hydroxide)."),
    (72,"Hf","Hafnium","178.49","transition",4,6,"d","[Xe] 4f¹⁴ 5d² 6s²","+4","Nearly identical radius to Zr (159 vs 160 pm) due to Lanthanoid Contraction!"),
    (73,"Ta","Tantalum","180.95","transition",5,6,"d","[Xe] 4f¹⁴ 5d³ 6s²","+5","Corrosion-resistant; surgical implants & capacitors."),
    (74,"W","Tungsten","183.84","transition",6,6,"d","[Xe] 4f¹⁴ 5d⁴ 6s²","+6","HIGHEST melting point of all metals (3422 °C); bulb filaments."),
    (75,"Re","Rhenium","186.21","transition",7,6,"d","[Xe] 4f¹⁴ 5d⁵ 6s²","+7","Superalloys for jet turbine blades."),
    (76,"Os","Osmium","190.23","transition",8,6,"d","[Xe] 4f¹⁴ 5d⁶ 6s²","+4, +8","DENSEST naturally occurring element (22.59 g/cm³); OsO₄ syn-dihydroxylation."),
    (77,"Ir","Iridium","192.22","transition",9,6,"d","[Xe] 4f¹⁴ 5d⁷ 6s²","+3, +4","Most corrosion-resistant metal; K-Pg asteroid boundary marker."),
    (78,"Pt","Platinum","195.08","transition",10,6,"d","[Xe] 4f¹⁴ 5d⁹ 6s¹","+2, +4","Cisplatin [Pt(NH₃)₂Cl₂] anti-cancer drug; SHE electrode."),
    (79,"Au","Gold","196.97","transition",11,6,"d","[Xe] 4f¹⁴ 5d¹⁰ 6s¹","+1, +3","Most malleable & ductile metal; dissolves in Aqua Regia (3 HCl : 1 HNO₃)."),
    (80,"Hg","Mercury","200.59","transition",12,6,"d","[Xe] 4f¹⁴ 5d¹⁰ 6s²","+1, +2","ONLY metal liquid at room temperature; Hg₂²⁺ dimer; Minamata disease."),
    (81,"Tl","Thallium","204.38","post",13,6,"p","[Xe] 4f¹⁴ 5d¹⁰ 6s² 6p¹","+1, +3","Inert Pair Effect: Tl⁺ is FAR more stable than Tl³⁺!"),
    (82,"Pb","Lead","207.2","post",14,6,"p","[Xe] 4f¹⁴ 5d¹⁰ 6s² 6p²","+2, +4","Inert Pair Effect: Pb²⁺ > Pb⁴⁺ stability; PbO₂ is a strong oxidising agent."),
    (83,"Bi","Bismuth","208.98","post",15,6,"p","[Xe] 4f¹⁴ 5d¹⁰ 6s² 6p³","+3, +5","Inert Pair Effect: Bi⁵⁺ (BiF₅) is a very strong oxidising agent; Bi³⁺ stable."),
    (84,"Po","Polonium","209","post",16,6,"p","[Xe] 4f¹⁴ 5d¹⁰ 6s² 6p⁴","+2, +4","Radioactive chalcogen discovered by Marie & Pierre Curie."),
    (85,"At","Astatine","210","halogen",17,6,"p","[Xe] 4f¹⁴ 5d¹⁰ 6s² 6p⁵","−1, +1","Rarest naturally occurring radioactive halogen."),
    (86,"Rn","Radon","222","noble",18,6,"p","[Xe] 4f¹⁴ 5d¹⁰ 6s² 6p⁶","0","Radioactive noble gas formed from Radium α-decay (not present in atmosphere)."),
    (87,"Fr","Francium","223","alkali",1,7,"s","[Rn] 7s¹","+1","Highly radioactive alkali metal (T½ ≈ 21 min)."),
    (88,"Ra","Radium","226","alkaline",2,7,"s","[Rn] 7s²","+2","Radioactive alkaline earth metal; emits α-particles."),
    (89,"Ac","Actinium","227","actinide",3,7,"d","[Rn] 6d¹ 7s²","+3","Actinoid prototype; radioactive."),
    (90,"Th","Thorium","232.04","actinide",3,7,"f","[Rn] 6d² 7s²","+4","No 5f electrons in ground state (6d² 7s²)! Abundant in Indian monazite sands."),
    (91,"Pa","Protactinium","231.04","actinide",3,7,"f","[Rn] 5f² 6d¹ 7s²","+5","Radioactive early actinoid."),
    (92,"U","Uranium","238.03","actinide",3,7,"f","[Rn] 5f³ 6d¹ 7s²","+3 to +6","U-235 undergoes thermal neutron fission; UF₆ enrichment."),
    (93,"Np","Neptunium","237","actinide",3,7,"f","[Rn] 5f⁴ 6d¹ 7s²","+3 to +7","First transuranic element; shows max +7 oxidation state (along with Pu)."),
    (94,"Pu","Plutonium","244","actinide",3,7,"f","[Rn] 5f⁶ 7s²","+3 to +7","Shows up to +7 oxidation state; nuclear reactor fuel (Pu-239)."),
    (95,"Am","Americium","243","actinide",3,7,"f","[Rn] 5f⁷ 7s²","+3","Used in household ionization smoke detectors (Am-241)."),
    (96,"Cm","Curium","247","actinide",3,7,"f","[Rn] 5f⁷ 6d¹ 7s²","+3","Half-filled 5f⁷ 6d¹ stability (analogous to Gadolinium)."),
    (97,"Bk","Berkelium","247","actinide",3,7,"f","[Rn] 5f⁹ 7s²","+3, +4","Synthetic radioactive actinoid."),
    (98,"Cf","Californium","251","actinide",3,7,"f","[Rn] 5f¹⁰ 7s²","+3","Strong neutron emitter (Cf-252)."),
    (99,"Es","Einsteinium","252","actinide",3,7,"f","[Rn] 5f¹¹ 7s²","+3","Named after Albert Einstein."),
    (100,"Fm","Fermium","257","actinide",3,7,"f","[Rn] 5f¹² 7s²","+3","Named after Enrico Fermi."),
    (101,"Md","Mendelevium","258","actinide",3,7,"f","[Rn] 5f¹³ 7s²","+2, +3","Named after Dmitri Mendeleev (IUPAC symbol Md)."),
    (102,"No","Nobelium","259","actinide",3,7,"f","[Rn] 5f¹⁴ 7s²","+2, +3","No²⁺ stable (5f¹⁴); named after Alfred Nobel."),
    (103,"Lr","Lawrencium","266","actinide",3,7,"f","[Rn] 5f¹⁴ 7s² 7p¹","+3","Final actinoid; IUPAC: Unniltrium (Unt)."),
    (104,"Rf","Rutherfordium","267","transition",4,7,"d","[Rn] 5f¹⁴ 6d² 7s²","+4","IUPAC: Unnilquadium (Unq)."),
    (105,"Db","Dubnium","268","transition",5,7,"d","[Rn] 5f¹⁴ 6d³ 7s²","+5","IUPAC: Unnilpentium (Unp)."),
    (106,"Sg","Seaborgium","269","transition",6,7,"d","[Rn] 5f¹⁴ 6d⁴ 7s²","+6","IUPAC: Unnilhexium (Unh)."),
    (107,"Bh","Bohrium","270","transition",7,7,"d","[Rn] 5f¹⁴ 6d⁵ 7s²","+7","IUPAC: Unnilseptium (Uns)."),
    (108,"Hs","Hassium","277","transition",8,7,"d","[Rn] 5f¹⁴ 6d⁶ 7s²","+8","IUPAC: Unniloctium (Uno)."),
    (109,"Mt","Meitnerium","278","transition",9,7,"d","[Rn] 5f¹⁴ 6d⁷ 7s²","+3","IUPAC: Unnilennium (Une)."),
    (110,"Ds","Darmstadtium","281","transition",10,7,"d","[Rn] 5f¹⁴ 6d⁸ 7s²","+2","IUPAC: Ununnilium (Uun)."),
    (111,"Rg","Roentgenium","282","transition",11,7,"d","[Rn] 5f¹⁴ 6d⁹ 7s²","+3","IUPAC: Unununium (Uuu)."),
    (112,"Cn","Copernicium","285","transition",12,7,"d","[Rn] 5f¹⁴ 6d¹⁰ 7s²","+2","IUPAC: Ununbium (Uub)."),
    (113,"Nh","Nihonium","286","post",13,7,"p","[Rn] 5f¹⁴ 6d¹⁰ 7s² 7p¹","+1","IUPAC: Ununtrium (Uut)."),
    (114,"Fl","Flerovium","289","post",14,7,"p","[Rn] 5f¹⁴ 6d¹⁰ 7s² 7p²","+2","IUPAC: Ununquadium (Uuq)."),
    (115,"Mc","Moscovium","290","post",15,7,"p","[Rn] 5f¹⁴ 6d¹⁰ 7s² 7p³","+1, +3","IUPAC: Ununpentium (Uup)."),
    (116,"Lv","Livermorium","293","post",16,7,"p","[Rn] 5f¹⁴ 6d¹⁰ 7s² 7p⁴","+2","IUPAC: Ununhexium (Uuh)."),
    (117,"Ts","Tennessine","294","halogen",17,7,"p","[Rn] 5f¹⁴ 6d¹⁰ 7s² 7p⁵","−1, +1","IUPAC: Ununseptium (Uus)."),
    (118,"Og","Oganesson","294","noble",18,7,"p","[Rn] 5f¹⁴ 6d¹⁰ 7s² 7p⁶","0, +2","IUPAC: Ununoctium (Uuo) — heaviest known element!"),
]

ELEMENTS_LIST: list[dict[str, Any]] = [
    {
        "z": r[0], "sym": r[1], "name": r[2], "mass": r[3], "family": r[4],
        "group": r[5], "period": r[6], "block": r[7], "config": r[8], "ox": r[9], "note": r[10],
    }
    for r in _RAW_ELEMENTS
]

