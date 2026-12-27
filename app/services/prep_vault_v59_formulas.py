# -*- coding: utf-8 -*-
"""✨ ELISHA Prep Vault v59.0 — Deep Class 11 & 12 NCERT Formula Expansion (+265 KaTeX Formulas -> 630+ Total)."""
from __future__ import annotations
from typing import Any


def _f(fid: str, title: str, latex: str, sec: str, exp: str, vars_t: str = "", *, key: bool = False, trap: str = "", trick: str = "") -> dict[str, Any]:
    return {
        "id": fid, "title": title, "latex": latex, "section": sec,
        "explanation": exp, "vars": vars_t, "key": key, "trap": trap, "trick": trick,
    }


V59_EXTRA_FORMULAS: dict[str, list[dict[str, Any]]] = {
    # ═══════════════════ PHYSICS (DEEP EXPANSION: 28 CHAPTERS) ═══════════════════
    "phy_01": [
        _f("f59_p01_6", "Error in Addition & Subtraction", r"Z = A \pm B \implies \Delta Z = \Delta A + \Delta B", "Errors",
           "Absolute errors ALWAYS add for both sum and difference.", "", key=True),
        _f("f59_p01_7", "Order of Magnitude & Astronomical Units", r"1\,\text{AU} = 1.496\times 10^{11}\,\text{m}, \quad 1\,\text{ly} = 9.46\times 10^{15}\,\text{m}, \quad 1\,\text{pc} = 3.26\,\text{ly}", "Measurement",
           "Parsec is the largest practical unit of astronomical distance.", ""),
        _f("f59_p01_8", "Same-Dimension Golden Pairs (NEET)", r"[\text{Torque}] = [\text{Work}], \quad [h] = [L], \quad [RC] = [L/R] = [\sqrt{LC}] = [T]", "Dimensions",
           "Pressure, Stress, Young's Modulus & Energy Density all share [ML⁻¹T⁻²].", "", key=True),
    ],
    "phy_02": [
        _f("f59_p02_6", "Calculus Forms of Kinematics", r"v = \frac{dx}{dt}, \qquad a = \frac{dv}{dt} = v\frac{dv}{dx} = \frac{d^2 x}{dt^2}", "Calculus Kinematics",
           "Slope of x-t graph = velocity; slope of v-t graph = acceleration; area under v-t = displacement.", "", key=True),
        _f("f59_p02_7", "Vertical Throw Upward (Time & Max Height)", r"H_{\max} = \frac{u^2}{2g}, \qquad t_{\text{up}} = t_{\text{down}} = \frac{u}{g}, \qquad T_{\text{total}} = \frac{2u}{g}", "Free Fall & Braking",
           "With constant air drag a_d: t_up = u/(g+a_d) < t_down = u/√((g+a_d)(g−a_d)) — descent takes LONGER than ascent!",
           trap="When air resistance is present, time of descent is ALWAYS greater than time of ascent!"),
        _f("f59_p02_8", "Relative Velocity in 1D & Overtaking", r"v_{AB} = v_A - v_B, \qquad t_{\text{meet}} = \frac{d_{\text{rel}}}{v_{\text{rel}}}", "Relative Motion",
           "Same direction: subtract speeds; opposite direction: add speeds.", ""),
    ],
    "phy_03": [
        _f("f59_p03_6", "Dot Product & Cross Product", r"\vec{A}\cdot\vec{B} = AB\cos\theta, \qquad |\vec{A}\times\vec{B}| = AB\sin\theta", "Vectors",
           "Two vectors are perpendicular if A·B = 0; parallel if A×B = 0; area of parallelogram = |A×B|.", "", key=True),
        _f("f59_p03_7", "Horizontal Projectile From Tower Height H", r"T = \sqrt{\frac{2H}{g}}, \qquad R = u\sqrt{\frac{2H}{g}}, \qquad v = \sqrt{u^2 + 2gH}", "Projectile",
           "Impact angle with horizontal: tanα = √(2gH) / u.", ""),
        _f("f59_p03_8", "Projectile on an Inclined Plane (Angle β)", r"T = \frac{2u\sin(\alpha-\beta)}{g\cos\beta}, \qquad R_{\max} = \frac{u^2}{g(1 \pm \sin\beta)}", "Projectile",
           "Use + for throwing UP the incline, − for throwing DOWN the incline.", ""),
        _f("f59_p03_9", "Rain-Man Umbrella Angle", r"\vec{v}_{rm} = \vec{v}_r - \vec{v}_m, \qquad \tan\theta = \frac{v_m}{v_r}", "Relative Motion",
           "Hold umbrella tilted forward at angle θ = tan⁻¹(v_man / v_rain) with vertical.", ""),
    ],
    "phy_04": [
        _f("f59_p04_6", "Minimum Force to Pull Block on Rough Surface", r"F_{\min} = \frac{\mu m g}{\sqrt{1 + \mu^2}} = mg\sin\lambda \quad (\text{at }\theta = \tan^{-1}\mu)", "Friction",
           "Pulling at angle θ = λ (angle of friction) requires LESS force than horizontal pull μmg!", "", key=True),
        _f("f59_p04_7", "Block on Smooth & Rough Inclined Plane", r"a_{\text{smooth}} = g\sin\theta, \qquad a_{\text{down}} = g(\sin\theta - \mu\cos\theta), \qquad a_{\text{up}} = g(\sin\theta + \mu\cos\theta)", "Friction",
           "Block slides down on its own only if tanθ > μ_s.", ""),
        _f("f59_p04_8", "Conical Pendulum Time Period & Tension", r"T = 2\pi\sqrt{\frac{L\cos\theta}{g}}, \qquad \tan\theta = \frac{v^2}{rg} = \frac{\omega^2 r}{g}", "Circular Dynamics",
           "Independent of bob mass; depends only on vertical height h = L cosθ.", ""),
        _f("f59_p04_9", "Spring Cutting & Connected Blocks", r"k_1 l_1 = k_2 l_2 = k L, \qquad F_{\text{contact}} = \frac{m_2 F}{m_1 + m_2}", "Constraints",
           "Cutting a spring of stiffness k into n equal pieces gives each piece stiffness nk!", ""),
    ],
    "phy_05": [
        _f("f59_p05_6", "Kinetic Energy & Momentum Relation", r"K = \frac{p^2}{2m}, \qquad p = \sqrt{2mK}", "Work & Energy",
           "If momentum increases by 100% (doubles), KE increases by 300% (becomes 4×)!",
           trick="Small % change (<5%): %ΔK ≈ 2 × (%Δp); for large change: %ΔK = [(1 + x)² − 1] × 100%.", key=True),
        _f("f59_p05_7", "Oblique Elastic Collision of Equal Masses", r"\theta_1 + \theta_2 = 90^\circ \quad (m_1 = m_2,\;u_2 = 0,\;e = 1)", "Collisions",
           "Two identical billiard balls always scatter strictly at right angles after a glancing elastic collision!", ""),
        _f("f59_p05_8", "Rebound Height After n Bounces", r"h_n = e^{2n} h_0, \qquad D_{\text{total}} = h_0\left(\frac{1 + e^2}{1 - e^2}\right), \qquad T_{\text{total}} = \sqrt{\frac{2h_0}{g}}\left(\frac{1 + e}{1 - e}\right)", "Collisions",
           "Speed after n-th bounce v_n = e^n v₀.", "", key=True),
        _f("f59_p05_9", "Pulling Hanging Chain onto Table", r"W = \frac{MgL}{2n^2} \quad \left(\text{for } \frac{1}{n}\text{th length hanging}\right)", "Work & Energy",
           "Mass of hanging part = M/n; its CM rises by L/(2n).", ""),
    ],
    "phy_06": [
        _f("f59_p06_6", "Rotational Kinematics Equations", r"\omega = \omega_0 + \alpha t, \quad \theta = \omega_0 t + \frac{1}{2}\alpha t^2, \quad \omega^2 = \omega_0^2 + 2\alpha\theta", "Rotational Kinematics",
           "Exact rotational analogues of 1D kinematic equations (valid for constant α).", ""),
        _f("f59_p06_7", "Moment of Inertia of Cylinder, Cone & Rectangular Plate", r"I_{\text{solid cyl}} = \frac{1}{2}MR^2, \quad I_{\text{cone}} = \frac{3}{10}MR^2, \quad I_{\text{plate}} = \frac{M(a^2+b^2)}{12}", "Moment of Inertia",
           "Solid cylinder behaves identically to a disc (k²/R² = 1/2).", ""),
        _f("f59_p06_8", "Rolling Kinetic Energy Split", r"\frac{K_{\text{rot}}}{K_{\text{trans}}} = \frac{k^2}{R^2}, \qquad \frac{K_{\text{rot}}}{K_{\text{total}}} = \frac{k^2/R^2}{1 + k^2/R^2}", "Rolling Motion",
           "Ring: 50% rot / 50% trans; Disc: 33.3% rot; Solid Sphere: 28.6% rot.", "", key=True),
        _f("f59_p06_9", "Instantaneous Axis of Rotation (Pure Rolling)", r"v_{\text{top}} = 2v_{\text{cm}}, \quad v_{\text{center}} = v_{\text{cm}}, \quad v_{\text{bottom}} = 0", "Rolling Motion",
           "Bottom contact point is instantaneously at rest; speed at angle θ from bottom is 2v_cm sin(θ/2).", ""),
    ],
    "phy_07": [
        _f("f59_p07_5", "Variation of g With Earth's Rotation (Latitude λ)", r"g' = g - R\omega^2\cos^2\lambda", "Gravity",
           "At poles (λ=90°): g'=g (unaffected by spin). At equator (λ=0°): g'=g−Rω². Weightlessness at equator if ω = √(g/R) (17× present speed!).", "", key=True),
        _f("f59_p07_6", "Satellite Binding Energy & Time Period", r"\text{BE} = +\frac{GMm}{2r} = K = -E, \qquad T = 2\pi\sqrt{\frac{r^3}{GM}}", "Satellites",
           "Near Earth surface (r ≈ R): T ≈ 84.6 minutes (independent of satellite mass).", ""),
        _f("f59_p07_7", "Launch Velocity Greater Than Escape Speed", r"v_\infty = \sqrt{v_{\text{launch}}^2 - v_e^2}", "Satellites",
           "Interstellar speed remaining at infinity when launched at v > v_e.", ""),
    ],
    "phy_08": [
        _f("f59_p08_6", "Breaking Stress & Max Hanging Length", r"L_{\max} = \frac{\sigma_{\text{break}}}{\rho g}", "Elasticity",
           "Maximum self-supporting length depends ONLY on breaking stress and density, independent of cross-sectional area!", ""),
        _f("f59_p08_7", "Depression of Cantilever & Center-Loaded Beam", r"\delta_{\text{beam}} = \frac{WL^3}{4 Y b d^3}", "Bending",
           "To prevent buckling/sagging, increase depth d (since δ ∝ 1/d³) — reason I-shaped girders are used!", ""),
    ],
    "phy_09": [
        _f("f59_p09_6", "Venturimeter Flow Rate & Dynamic Lift", r"Q = A_1 A_2 \sqrt{\frac{2gh}{A_1^2 - A_2^2}}, \qquad F_{\text{lift}} = \frac{1}{2}\rho(v_{\text{top}}^2 - v_{\text{bot}}^2)A", "Fluid Dynamics",
           "Magnus effect (spinning ball) and airplane wing lift both stem from Bernoulli's principle.", ""),
        _f("f59_p09_7", "Coalescing Soap Bubbles (Isothermal)", r"R_{\text{new}} = \sqrt{R_1^2 + R_2^2} \;\;(\text{vacuum}), \qquad R_{\text{common}} = \frac{R_1 R_2}{|R_1 - R_2|}", "Surface Tension",
           "Common interface between two bubbles of radii R₁ < R₂ bulges toward the LARGER bubble (smaller has higher pressure!).", "", key=True),
    ],
    "phy_10": [
        _f("f59_p10_5", "Calorimetry & Principle of Mixtures", r"Q = m s \Delta T \;\text{(sensible)}, \qquad Q = m L \;\text{(latent)}", "Calorimetry",
           "For water: s = 1 cal/(g·°C) = 4186 J/(kg·K); L_f(ice) = 80 cal/g; L_v(steam) = 540 cal/g.", "", key=True),
        _f("f59_p10_6", "Time to Freeze Ice Layer on Pond", r"t = \frac{\rho L}{2 K \Delta T}(x_2^2 - x_1^2) \propto (x_2^2 - x_1^2)", "Heat Transfer",
           "Thickness grows as x ∝ √t (freezing from 1→2 cm takes 3× longer than 0→1 cm!).", ""),
        _f("f59_p10_7", "Pendulum Clock Thermal Error", r"\frac{\Delta T}{T} = \frac{1}{2}\alpha\Delta\theta \implies \text{Loss/Gain per day} = 43200\,\alpha\,\Delta\theta\;\text{s}", "Expansion",
           "In summer (T rises) pendulum lengthens → clock runs SLOW (loses time).", ""),
    ],
    "phy_11": [
        _f("f59_p11_6", "Isobaric Heat Fraction Split", r"\frac{\Delta U}{\Delta Q} = \frac{1}{\gamma}, \qquad \frac{\Delta W}{\Delta Q} = 1 - \frac{1}{\gamma}", "Processes",
           "For diatomic gas (γ=7/5): 5/7 of heat goes to ΔU and 2/7 to Work!", "", key=True),
        _f("f59_p11_7", "Second Law & Entropy Change", r"\Delta S = \int \frac{dQ_{\text{rev}}}{T}, \qquad \eta_{\text{Carnot}} = 1 - \frac{T_2}{T_1} \ge \eta_{\text{real}}", "2nd Law",
           "Efficiency of a reversible Carnot engine depends ONLY on source and sink temperatures, never on working substance.", ""),
    ],
    "phy_12": [
        _f("f59_p12_5", "Degree of Freedom & Molar Heat Capacities", r"C_v = \frac{f}{2}R, \quad C_p = \left(\frac{f}{2}+1\right)R, \quad \gamma = 1 + \frac{2}{f}", "Specific Heats",
           "Monoatomic (He, Ar): f=3, γ=1.67; Diatomic rigid (N₂, O₂): f=5, γ=1.40; Non-linear polyatomic (H₂O, CH₄): f=6, γ=1.33.", "", key=True),
        _f("f59_p12_6", "Graham's Law & Root Mean Square Speed Ratios", r"\frac{v_{\text{rms},1}}{v_{\text{rms},2}} = \sqrt{\frac{T_1 M_2}{T_2 M_1}}, \qquad \lambda \propto \frac{T}{P}", "KTG",
           "At constant pressure, mean free path λ increases linearly with absolute temperature T.", ""),
    ],
    "phy_13": [
        _f("f59_p13_6", "Liquid in U-Tube & Floating Cylinder SHM", r"T_{\text{U-tube}} = 2\pi\sqrt{\frac{L}{2g}}, \qquad T_{\text{float}} = 2\pi\sqrt{\frac{h_{\text{sub}}}{g}}", "SHM Applications",
           "Tunnel through Earth (along diameter or ANY chord!): T = 2π√(R/g) ≈ 84.6 min!", "", key=True),
        _f("f59_p13_7", "Superposition of Two Collinear SHMs", r"A_{\text{net}} = \sqrt{A_1^2 + A_2^2 + 2A_1 A_2\cos\Delta\phi}", "SHM Superposition",
           "Phase difference between displacement & velocity is π/2; between displacement & acceleration is π.", ""),
    ],
    "phy_14": [
        _f("f59_p14_6", "Sonometer & Harmonics on Stretched String", r"f_n = \frac{n}{2L}\sqrt{\frac{T}{\mu}} = \frac{n}{2L}\sqrt{\frac{T}{\pi r^2 \rho}}", "Standing Waves",
           "Distance between two consecutive nodes (or antinodes) = λ/2; node to adjacent antinode = λ/4.", "", key=True),
        _f("f59_p14_7", "Resonance Tube End Correction", r"\lambda = 2(l_2 - l_1), \qquad e = \frac{l_2 - 3l_1}{2} \approx 0.6\,r", "Organ Pipes",
           "Eliminates end correction completely: speed of sound v = 2 f (l₂ − l₁).", ""),
    ],
    "phy_15": [
        _f("f59_p15_6", "Equilibrium of Third Charge Between Two Charges", r"x = \frac{d}{\sqrt{q_2 / q_1} \pm 1}", "Coulomb's Law",
           "Use + for LIKE charges (lies between them, closer to smaller); use − for UNLIKE charges (lies outside, closer to smaller!).", "", key=True),
        _f("f59_p15_7", "Dipole Oscillations in Uniform Electric Field", r"T = 2\pi\sqrt{\frac{I}{pE}}, \qquad W_{\theta_1\to\theta_2} = pE(\cos\theta_1 - \cos\theta_2)", "Dipole",
           "Work to rotate dipole from stable (0°) to unstable (180°) equilibrium = 2pE.", ""),
    ],
    "phy_16": [
        _f("f59_p16_6", "Coalescing n Identical Charged Drops", r"R' = n^{1/3}R, \quad C' = n^{1/3}C, \quad V' = n^{2/3}V, \quad U' = n^{5/3}U", "Capacitors",
           "Super-high-yield NEET scaling shortcut when n identical droplets merge into 1 big drop!", "", key=True),
        _f("f59_p16_7", "RC Circuit Charging & Discharging", r"q(t) = q_0(1 - e^{-t/RC}), \qquad I(t) = I_0 e^{-t/RC}, \qquad \tau = RC", "RC Circuits",
           "At t = 0 uncharged capacitor acts as SHORT circuit; at t = ∞ (steady state) acts as OPEN circuit!", ""),
    ],
    "phy_17": [
        _f("f59_p17_6", "Kirchhoff's Laws & Colour Code Mnemonic", r"\sum I_{\text{junction}} = 0\;(\text{Charge}), \qquad \sum \Delta V_{\text{loop}} = 0\;(\text{Energy})", "Circuits",
           "KCL is conservation of Charge; KVL is conservation of Energy.", "", key=True),
        _f("f59_p17_7", "Joule Heating & Fuse Wire Scaling", r"H = I^2 R t, \qquad I_{\text{fuse}}^2 \propto r^3 \implies I_{\text{fuse}} \propto r^{3/2}", "Heating Effect",
           "Safe fusing current is INDEPENDENT of fuse wire length — depends only on radius r^(3/2) and material!", ""),
    ],
    "phy_18": [
        _f("f59_p18_6", "Circular Arc Magnetic Field & Velocity Selector", r"B_{\text{arc}} = \frac{\mu_0 I \theta}{4\pi R}, \qquad v = \frac{E}{B}\;\;(\text{undeflected in crossed }E,B)", "Magnetic Fields",
           "Full circle: θ = 2π; Semicircle: θ = π ⇒ B = μ₀I/(4R).", "", key=True),
        _f("f59_p18_7", "Cyclotron Maximum Kinetic Energy & Frequency", r"f_c = \frac{qB}{2\pi m}, \qquad K_{\max} = \frac{q^2 B^2 R^2}{2m}", "Cyclotron",
           "Cyclotron cannot accelerate electrons (relativistic mass rises too fast) or neutrons (uncharged).", ""),
    ],
    "phy_19": [
        _f("f59_p19_5", "Earth's Magnetism Elements (Dip & Declination)", r"B_H = B\cos\delta, \quad B_V = B\sin\delta, \quad \tan\delta = \frac{B_V}{B_H}", "Earth Magnetism",
           "At magnetic equator δ = 0° (B_V = 0); at magnetic poles δ = 90° (B_H = 0); apparent dip tanδ' = tanδ / cosα.", "", key=True),
        _f("f59_p19_6", "Hysteresis Loop & Core Selection", r"\text{Soft Iron: Low retentivity, low coercivity, thin loop} \;\;|\;\; \text{Steel: Permanent magnets}", "Magnetic Materials",
           "Area of B–H hysteresis loop equals energy lost as heat per unit volume per cycle.", ""),
    ],
    "phy_20": [
        _f("f59_p20_6", "Mutual Inductance of Coaxial Solenoids", r"M = \frac{\mu_0 N_1 N_2 A_{\text{inner}}}{l}", "Mutual Inductance",
           "Always uses the cross-sectional area of the SMALLER (inner) solenoid!", ""),
        _f("f59_p20_7", "Work & Power to Pull Conducting Loop Out of B", r"F = \frac{B^2 l^2 v}{R}, \qquad P = F v = \frac{B^2 l^2 v^2}{R} = I^2 R", "Motional EMF",
           "Mechanical power expended equals exact Joule heat dissipated in the loop (Lenz's law = energy conservation!).", "", key=True),
    ],
    "phy_21": [
        _f("f59_p21_6", "Choke Coil & Transformer Efficiency", r"\eta = \frac{V_s I_s}{V_p I_p} \times 100\%, \qquad \text{Ideal: } P_{\text{in}} = P_{\text{out}}", "Transformers",
           "Transformer works ONLY on AC (never DC); Step-up: N_s > N_p ⇒ V_s > V_p and I_s < I_p.", ""),
        _f("f59_p21_7", "Phase Angles in R, L, C Circuits", r"\text{Pure }R: \phi=0, \quad \text{Pure }L: V\text{ leads }I\text{ by }\frac{\pi}{2}, \quad \text{Pure }C: I\text{ leads }V\text{ by }\frac{\pi}{2}", "AC Circuits",
           "Memory aid: CIVIL (In C, I leads V; in L, V leads I)!", "", key=True),
    ],
    "phy_22": [
        _f("f59_p22_5", "Maxwell's Four Equations Summary", r"\oint \vec{B}\cdot d\vec{l} = \mu_0\left(I_c + \varepsilon_0\frac{d\Phi_E}{dt}\right)", "Maxwell Equations",
           "Conduction current in wire equals displacement current between capacitor plates (I_c = I_d)!", ""),
        _f("f59_p22_6", "EM Spectrum Wavelength Landmarks", r"\gamma(<10^{-11}) < \text{X} < \text{UV} < \text{Vis}(400\text{–}700\text{ nm}) < \text{IR} < \text{Micro} < \text{Radio}", "EM Spectrum",
           "Visible violet ≈ 400 nm (4000 Å), red ≈ 700 nm (7000 Å). All travel at c = 3×10⁸ m/s in vacuum!", "", key=True),
    ],
    "phy_23": [
        _f("f59_p23_6", "Magnification Formulas (Mirror & Lens)", r"m_{\text{mirror}} = -\frac{v}{u} = \frac{f}{f-u} = \frac{f-v}{f}, \qquad m_{\text{lens}} = +\frac{v}{u} = \frac{f}{f+u} = \frac{f-v}{f}", "Magnification",
           "Real inverted image: m < 0; Virtual erect image: m > 0. Longitudinal magnification m_L = m².", "", key=True),
        _f("f59_p23_7", "Dispersive Power & Achromatic Combination", r"\omega = \frac{\mu_v - \mu_r}{\mu_y - 1}, \qquad \frac{\omega_1}{f_1} + \frac{\omega_2}{f_2} = 0\;\;(\text{achromatic lenses})", "Dispersion",
           "Condition for no grazing emergence from prism: A > 2 i_c.", ""),
        _f("f59_p23_8", "Radius of Circle of Illuminance (Fish Eye View)", r"r = \frac{h}{\sqrt{\mu^2 - 1}}, \qquad \text{Full cone angle} = 2 i_c", "TIR",
           "A fish at depth h sees the entire outside world compressed inside a cone of half-angle i_c ≈ 48.6°.", ""),
    ],
    "phy_24": [
        _f("f59_p24_6", "Path Difference & Phase Difference Relation", r"\Delta\phi = \frac{2\pi}{\lambda}\Delta x, \qquad \text{Constructive: }\Delta x = n\lambda, \qquad \text{Destructive: }\Delta x = \left(n-\frac{1}{2}\right)\lambda", "Interference",
           "Coherent sources have constant phase difference and identical frequency.", "", key=True),
        _f("f59_p24_7", "Unpolarised Light Through Polariser", r"I_1 = \frac{I_0}{2}, \qquad I_2 = \frac{I_0}{2}\cos^2\theta", "Polarisation",
           "First polaroid ALWAYS cuts unpolarised intensity to exactly HALF (I₀/2), regardless of orientation!", ""),
    ],
    "phy_25": [
        _f("f59_p25_5", "Threshold Wavelength & Work Function", r"\phi_0 = h\nu_0 = \frac{hc}{\lambda_0} = \frac{12400}{\lambda_0(\text{\AA})}\,\text{eV}", "Photoelectric Effect",
           "Photoemission occurs ONLY if λ ≤ λ₀ (or ν ≥ ν₀); slope of V₀ vs ν graph is h/e for ALL metals!", "", key=True),
        _f("f59_p25_6", "X-Ray Cutoff Wavelength (Duane-Hunt)", r"\lambda_{\min} = \frac{hc}{eV} = \frac{12400}{V(\text{volts})}\,\text{\AA}", "X-Rays",
           "Minimum continuous X-ray wavelength depends ONLY on accelerating voltage V, independent of target metal!", ""),
    ],
    "phy_26": [
        _f("f59_p26_5", "Hydrogen Ionisation & Excitation Energies", r"E_1 = -13.6, \quad E_2 = -3.4, \quad E_3 = -1.51, \quad E_4 = -0.85\,\text{eV}", "Bohr Levels",
           "1st excitation energy of H = 10.2 eV (n=1→2); 2nd = 12.09 eV (n=1→3); Ionisation = 13.6 eV.", "", key=True),
        _f("f59_p26_6", "Shortest & Longest Wavelengths in Spectral Series", r"\text{Series Limit (}\lambda_{\min}\text{): } n_2 = \infty, \qquad \text{First Line (}\lambda_{\max}\text{): } n_2 = n_1 + 1", "Spectra",
           "Balmer H_α (3→2) = 6563 Å (red); Balmer limit (∞→2) = 3646 Å.", ""),
    ],
    "phy_27": [
        _f("f59_p27_5", "Activity Units & Decay Fraction", r"1\,\text{Bq} = 1\,\text{decay/s}, \qquad 1\,\text{Ci} = 3.7\times 10^{10}\,\text{Bq}, \qquad f_{\text{decayed}} = 1 - \left(\frac{1}{2}\right)^n", "Radioactivity",
           "After 1 mean life τ = 1/λ, remaining fraction = 1/e ≈ 37%, decayed fraction ≈ 63%!", "", key=True),
        _f("f59_p27_6", "Binding Energy & Packing Fraction", r"\text{BE} = [Z m_p + (A-Z)m_n - M_{\text{nuc}}]c^2", "Nuclear Binding",
           "Fission of 1 U-235 nucleus releases ~200 MeV; Fusion releases MORE energy per unit mass than fission.", ""),
    ],
    "phy_28": [
        _f("f59_p28_5", "Zener Voltage Regulator Equations", r"I_S = \frac{V_{\text{in}} - V_Z}{R_S}, \qquad I_L = \frac{V_Z}{R_L}, \qquad I_Z = I_S - I_L", "Zener Diode",
           "Zener regulates output at V_Z as long as I_Z > 0 (i.e. V_in > V_Z) and I_Z < I_Z,max.", "", key=True),
        _f("f59_p28_6", "Dynamic Resistance & Conductivity of Semiconductor", r"r_d = \frac{\Delta V}{\Delta I}, \qquad \sigma = e(n_e \mu_e + n_h \mu_h)", "Semiconductors",
           "Electron mobility μ_e > hole mobility μ_h; Silicon band gap E_g ≈ 1.1 eV, Germanium ≈ 0.7 eV.", ""),
    ],

    # ═══════════════════ PHYSICAL CHEMISTRY (DEEP EXPANSION: 10 CHAPTERS) ═══════════════════
    "pc_01": [
        _f("f59_pc01_5", "Molarity–Molality Exact Bridge", r"m = \frac{1000\,M}{1000\,d - M \cdot M_{\text{solute}}}", "Concentration",
           "Converts Molarity M and solution density d (g/mL) directly to Molality m.", "", key=True),
        _f("f59_pc01_6", "Average Atomic Mass & Vapour Density", r"M_{\text{avg}} = \frac{\sum (\%_i \cdot M_i)}{100}, \qquad \text{Molar Mass} = 2 \times \text{Vapour Density}", "Mole Concept",
           "Eudiometry & Dulong-Petit law: Atomic Mass × Specific Heat (cal/g°C) ≈ 6.4 (for solid metals).", ""),
    ],
    "pc_02": [
        _f("f59_pc02_5", "Total Orbitals & Electrons in Shell/Subshell", r"\text{Orbitals in }n = n^2, \quad \text{Max }e^- = 2n^2, \quad \text{Subshell }l = 2l+1\text{ orbitals}", "Quantum Numbers",
           "Spin multiplicity = 2S + 1 (where S = n_unpaired / 2); n+l rule: lower (n+l) fills first; if tie, lower n fills first.", "", key=True),
        _f("f59_pc02_6", "Hydrogen Spectrum Transitions & Degeneracy", r"\text{Degeneracy of H-atom }n\text{th level} = n^2, \qquad \bar{\nu} = R Z^2\left(\frac{1}{n_1^2} - \frac{1}{n_2^2}\right)", "Spectra",
           "In multi-electron atoms, orbital energy depends on (n+l); in H-like 1-electron species, energy depends ONLY on n (2s = 2p)!", ""),
    ],
    "pc_03": [
        _f("f59_pc03_5", "Compressibility Factor Z & Real Gas Regimes", r"Z = \frac{PV}{nRT} = \frac{V_{\text{real}}}{V_{\text{ideal}}}", "Real Gases",
           "Z < 1 (attractive forces dominate, more compressible); Z > 1 (repulsive forces dominate — H₂ & He at 298K always have Z > 1!).", "", key=True),
        _f("f59_pc03_6", "Barometric & Combined Gas Law", r"\frac{P_1 V_1}{T_1} = \frac{P_2 V_2}{T_2}, \qquad PM = dRT", "Gas Laws",
           "At low pressure & high temperature, real gases approach ideal gas behaviour (Z → 1).", ""),
    ],
    "pc_04": [
        _f("f59_pc04_5", "Irreversible vs Reversible Work & Enthalpy of Neutralisation", r"w_{\text{irrev}} = -P_{\text{ext}}(V_2 - V_1), \qquad \Delta H_{\text{neut}}(\text{SA+SB}) = -57.1\,\text{kJ/mol} = -13.7\,\text{kcal/mol}", "Thermochemistry",
           "For weak acid/base, |ΔH_neut| < 57.1 kJ/mol (part used for ionisation) — EXCEPTION: HF + NaOH gives −68.6 kJ/mol due to huge F⁻ hydration!", "", key=True),
        _f("f59_pc04_6", "Kirchhoff's Equation & Spontaneity Sign Table", r"\Delta H_2 - \Delta H_1 = \Delta C_p (T_2 - T_1), \qquad T_{\text{eq}} = \frac{\Delta H}{\Delta S}", "Thermodynamics",
           "ΔH>0, ΔS>0 → Spontaneous at HIGH T; ΔH<0, ΔS<0 → Spontaneous at LOW T.", ""),
    ],
    "pc_05": [
        _f("f59_pc05_5", "Degree of Dissociation From Vapour Density", r"\alpha = \frac{D - d}{(n - 1)d} = \frac{M_{\text{th}} - M_{\text{obs}}}{(n - 1)M_{\text{obs}}}", "Equilibrium",
           "For PCl₅ ⇌ PCl₃ + Cl₂ (n = 2): α = (D − d)/d.", "", key=True),
        _f("f59_pc05_6", "Heterogeneous Equilibrium Rule", r"\text{CaCO}_3\text{(s)} \rightleftharpoons \text{CaO(s)} + \text{CO}_2\text{(g)} \implies K_p = p_{\text{CO}_2}", "Equilibrium",
           "Pure solids and pure liquids have constant active mass = 1 and are OMITTED from K_p / K_c expressions!", ""),
    ],
    "pc_06": [
        _f("f59_pc06_6", "Very Dilute Strong Acid pH (Include Water H⁺)", r"[\text{H}^+]_{\text{total}} = C_{\text{acid}} + [\text{H}^+]_{\text{water}} \implies \text{pH of }10^{-8}\text{ M HCl} \approx 6.98\;\;(<7!)", "pH Traps",
           "An acidic solution can NEVER have pH > 7 at 25°C! Always add 10⁻⁷ M from water when C ≤ 10⁻⁶ M.", "", key=True,
           trap="10⁻⁸ M HCl has pH ≈ 6.98 (NOT 8!), and 10⁻⁸ M NaOH has pH ≈ 7.02 (NOT 6!)!"),
        _f("f59_pc06_7", "Conjugate Acid-Base & Temperature Effect on Kw", r"K_a \times K_b = K_w, \qquad \text{p}K_a + \text{p}K_b = \text{p}K_w", "Acids & Bases",
           "Heating pure water increases K_w (>10⁻¹⁴) → neutral pH DROPS below 7 (still neutral because [H⁺] = [OH⁻]!).", ""),
    ],
    "pc_07": [
        _f("f59_pc07_5", "Iodometry & Back Titration Equivalents", r"2\,\text{S}_2\text{O}_3^{2-} + \text{I}_2 \longrightarrow \text{S}_4\text{O}_6^{2-} + 2\,\text{I}^- \quad (n\text{-factor of Na}_2\text{S}_2\text{O}_3 = 1)", "Titration",
           "n-factor of Hypo (Na₂S₂O₃) with I₂ is 1 (average S goes from +2 to +2.5: 2 × 0.5 = 1); with Cl₂ it is 8!", "", key=True),
    ],
    "pc_08": [
        _f("f59_pc08_5", "Vapour Phase Mole Fraction (Dalton + Raoult)", r"y_A = \frac{P_A}{P_T} = \frac{P_A^\circ \chi_A}{P_A^\circ \chi_A + P_B^\circ \chi_B}, \qquad \frac{1}{P_T} = \frac{y_A}{P_A^\circ} + \frac{y_B}{P_B^\circ}", "Ideal Solutions",
           "Vapour phase is ALWAYS richer in the MORE VOLATILE component (higher P°)!", "", key=True),
        _f("f59_pc08_6", "Relative Lowering of Vapour Pressure (Exact)", r"\frac{P^\circ - P}{P^\circ} = i\,\chi_{\text{solute}} \approx i\,\frac{n_2}{n_1}", "Colligative",
           "Osmotic pressure (π = CRT) is the BEST method to determine molar masses of polymers & proteins (measured at room T with large magnitude).", ""),
    ],
    "pc_09": [
        _f("f59_pc09_5", "Combining Two Half-Cells via ΔG°", r"n_3 E_3^\circ = n_1 E_1^\circ + n_2 E_2^\circ \implies E_3^\circ = \frac{n_1 E_1^\circ + n_2 E_2^\circ}{n_3}", "Electrode Potential",
           "NEVER add E° values directly when electrons don't cancel — always use n₁E₁° + n₂E₂° = n₃E₃°!", "", key=True),
        _f("f59_pc09_6", "Debye-Hückel-Onsager Equation", r"\Lambda_m = \Lambda_m^\circ - A\sqrt{C}", "Conductance",
           "Valid for strong electrolytes; slope −A depends on electrolyte charge type (1-1, 1-2, 2-2).", ""),
    ],
    "pc_10": [
        _f("f59_pc10_5", "First-Order Pressure & Optical Rotation Forms", r"k = \frac{2.303}{t}\log\frac{P_i}{2P_i - P_t}\;(A\to B+C), \qquad k = \frac{2.303}{t}\log\frac{r_0 - r_\infty}{r_t - r_\infty}", "First Order",
           "Pressure form for gas-phase decomposition A(g) → B(g) + C(g); optical form for cane sugar inversion!", "", key=True),
        _f("f59_pc10_6", "Parallel & Sequential First-Order Reactions", r"k_{\text{eff}} = k_1 + k_2, \qquad \%B = \frac{k_1}{k_1 + k_2}\times 100, \qquad E_{a,\text{eff}} = \frac{k_1 E_{a1} + k_2 E_{a2}}{k_1 + k_2}", "Complex Kinetics",
           "Overall half-life for parallel paths: 1/t½ = 1/t½(1) + 1/t½(2).", ""),
    ],

    # ═══════════════════ INORGANIC & ORGANIC DEEP EXPANSION ═══════════════════
    "ic_01": [
        _f("f59_ic01_5", "Ionic Radius & Isoelectronic Order", r"\text{N}^{3-} > \text{O}^{2-} > \text{F}^- > \text{Na}^+ > \text{Mg}^{2+} > \text{Al}^{3+}", "Trends",
           "All have 10 electrons; higher nuclear charge Z pulls the electron cloud tighter!", "", key=True),
        _f("f59_ic01_6", "Acidic/Basic Character of Oxides", r"\text{Across period: Basic} \to \text{Amphoteric} \to \text{Acidic} \;\;|\;\; \text{Higher Ox. State} \implies \text{More Acidic}", "Oxides",
           "Example: MnO (basic) < MnO₂ (amphoteric) < Mn₂O₇ (strongly acidic)!", ""),
    ],
    "ic_02": [
        _f("f59_ic02_5", "MOT Electronic Order (≤14 e⁻ vs >14 e⁻)", r"\le 14\,e^-: \pi 2p_x = \pi 2p_y < \sigma 2p_z \;\;|\;\; > 14\,e^-: \sigma 2p_z < \pi 2p_x = \pi 2p_y", "MOT",
           "2s–2p mixing raises σ2p_z above π2p in B₂, C₂, N₂! That's why B₂ is paramagnetic and C₂ has 2 pure π bonds!", "", key=True),
        _f("f59_ic02_6", "Hydrogen Bonding Types & Boiling Point Effect", r"\text{Intermolecular: } \uparrow \text{BP \& Viscosity (H}_2\text{O, HF, NH}_3\text{)} \;\;|\;\; \text{Intramolecular: } \downarrow \text{BP (o-Nitrophenol)}", "H-Bonding",
           "Each H₂O molecule forms 4 H-bonds in tetrahedral ice structure → open cage makes ice LESS dense than liquid water!", ""),
    ],
    "ic_05": [
        _f("f59_ic05_5", "Allotropes of Carbon, Phosphorus & Sulphur", r"\text{Diamond }(sp^3)\;\mid\;\text{Graphite }(sp^2,\text{ 141.5 pm})\;\mid\;\text{C}_{60}\text{ (20 hex + 12 pent)}", "Allotropes",
           "Rhombic (α) sulphur is stable below 369 K, Monoclinic (β) above 369 K; 369 K is the transition temperature!", "", key=True),
        _f("f59_ic05_6", "Interhalogen Compounds (XX'ₙ) Geometries", r"\text{XX}'_3\text{ (T-shaped, }sp^3d\text{)} \;\mid\; \text{XX}'_5\text{ (Sq. Pyramidal, }sp^3d^2\text{)} \;\mid\; \text{IF}_7\text{ (Pent. Bipyramidal, }sp^3d^3\text{)}", "Halogens",
           "Interhalogens are ALWAYS more reactive than dihalogens (except F₂) because X–X' bond is weaker than X–X!", ""),
    ],
    "ic_06": [
        _f("f59_ic06_5", "Colour & Unpaired Electrons of 3d Ions", r"\text{Sc}^{3+},\text{Ti}^{4+},\text{Cu}^+,\text{Zn}^{2+}\;(d^0/d^{10})\text{ = Colourless} \;\;|\;\; \text{Mn}^{2+}(d^5)\text{ = Pale Pink}", "d-Block",
           "Interstitial compounds (TiC, Mn₄N, Fe₃H) are non-stoichiometric, ultra-hard, retain metallic conductivity & are chemically inert.", ""),
    ],
    "ic_07": [
        _f("f59_ic07_5", "Coordination Number & Ambidentate Ligands", r"\text{Ambidentate: }\text{NO}_2^-\text{ (N/O)},\;\text{SCN}^-\text{ (S/N)},\;\text{CN}^-\text{ (C/N)} \implies \text{Linkage Isomerism}", "Ligands",
           "EDTA⁴⁻ is a hexadentate chelating ligand (2 N + 4 O donors) used to estimate Ca²⁺/Mg²⁺ hardness of water!", "", key=True),
    ],
    "oc_01": [
        _f("f59_oc01_5", "Hyperconjugation & Heat of Hydrogenation", r"\text{Alkene Stability} \propto \text{Number of }\alpha\text{-H} \propto \frac{1}{\text{Heat of Hydrogenation}}", "Stability",
           "More substituted alkene (tetrasubstituted > trisubstituted > trans > cis > terminal) is more stable and releases LESS heat on hydrogenation!", "", key=True),
        _f("f59_oc01_6", "Electrophiles vs Nucleophiles (NCERT Traps)", r"\text{Neutral Electrophiles: BF}_3,\text{AlCl}_3,\text{SO}_3,:\text{CCl}_2 \;\;|\;\; \text{NOT Electrophile: NH}_4^+,\text{H}_3\text{O}^+\text{ (complete octet!)}", "Reagents",
           "NH₄⁺ has a positive charge yet is NOT an electrophile because nitrogen already has a complete octet and no vacant d-orbitals!", "", key=True),
    ],
    "oc_03": [
        _f("f59_oc03_5", "Halogenation Selectivity (Chlorination vs Bromination)", r"\text{Cl}_2/h\nu\text{ (Fast, less selective: }3^\circ:2^\circ:1^\circ = 5:3.8:1\text{)} \;\;|\;\; \text{Br}_2/h\nu\text{ (Ultra-selective: }1600:82:1\text{)}", "Alkanes",
           "Bromination almost exclusively substitutes the 3° hydrogen; Fluorination is explosive; Iodination is reversible (needs HIO₃/HNO₃)!", ""),
    ],
    "oc_04": [
        _f("f59_oc04_5", "Allylic, Benzylic & Bridgehead Reactivity", r"\text{SN1: Benzyl/Allyl } > 3^\circ > 2^\circ > 1^\circ \;\;|\;\; \text{Vinyl, Aryl \& Bridgehead halides: NO SN1/SN2!}", "Reactivity",
           "Optically active halide in SN2 gives 100% Walden inversion; in SN1 gives racemic mixture (with slight inversion excess).", ""),
    ],
    "oc_05": [
        _f("f59_oc05_5", "Dehydration of Alcohols & Pinacol Rearrangement", r"\text{Ease of Dehydration: } 3^\circ\;(20\%\text{ H}_3\text{PO}_4, 358\text{ K}) > 2^\circ > 1^\circ\;(conc.\text{ H}_2\text{SO}_4, 443\text{ K})", "Alcohols",
           "Acid dehydration proceeds via carbocation (E1) → watch for 1,2-hydride/methyl shift to form more stable Saytzeff alkene!", ""),
    ],
    "oc_06": [
        _f("f59_oc06_5", "Relative Reactivity of Acid Derivatives", r"\text{RCOCl} > (\text{RCO})_2\text{O} > \text{RCOOR'} > \text{RCONH}_2", "Acid Derivatives",
           "Governed by leaving group ability (Cl⁻ > RCOO⁻ > RO⁻ > NH₂⁻) and resonance donation into C=O!", "", key=True),
    ],
    "oc_07": [
        _f("f59_oc07_5", "Nitrous Acid (HNO₂) Action on 1°, 2°, 3° Amines", r"1^\circ\text{ RNH}_2 \xrightarrow{\text{HNO}_2} \text{ROH} + \text{N}_2\uparrow \;\;|\;\; 2^\circ\text{ R}_2\text{NH} \to \text{R}_2\text{N–NO (Yellow oil)}", "Amines",
           "Primary aromatic amine (Aniline) at 0–5°C forms stable Benzene Diazonium Chloride (Ar–N₂⁺Cl⁻) instead of phenol!", ""),
    ],

    # ═══════════════════ BOTANY & ZOOLOGY EXTRA HIGH-YIELD CARDS ═══════════════════
    "bot_08": [
        _f("f59_b08_5", "Pigment Colours & Action vs Absorption Spectrum", r"\text{Chl }a\text{ (Bright/Blue-Green)} \mid \text{Chl }b\text{ (Yellow-Green)} \mid \text{Xanthophyll (Yellow)} \mid \text{Carotenoids (Yellow-Orange)}", "Pigments",
           "Chl a is the chief reaction-centre pigment; accessory pigments absorb wider wavelengths and protect Chl a from photo-oxidation.", ""),
    ],
    "bot_12": [
        _f("f59_b12_5", "Epistasis & Polygenic Inheritance Ratios", r"\text{Human Skin Colour (3 gene pairs): } 1:6:15:20:15:6:1 \;\;(\text{Bell curve})", "Genetics",
           "Sickle-cell anaemia = single point mutation (GAG → GUG) substituting Glutamic acid by Valine at 6th position of β-globin chain!", "", key=True),
    ],
    "bot_13": [
        _f("f59_b13_5", "Genetic Code Salient Features (NCERT)", r"\text{64 Codons} = 61\text{ sense} + 3\text{ stop (UAA, UAG, UGA)}; \quad \text{Unambiguous, Degenerate, Comma-less, Nearly Universal}", "Genetic Code",
           "Exceptions to universality: Mitochondrial codons & some protozoans; AUG is dual-function (Start + Methionine); UGG = Tryptophan (single codon).", "", key=True),
    ],
    "zoo_03": [
        _f("f59_z03_5", "CO₂ Transport Split & Carbonic Anhydrase", r"\text{CO}_2\text{: } 70\%\text{ HCO}_3^- + 20\text{–}25\%\text{ Carbamino-Hb} + 7\%\text{ Dissolved Plasma}", "Transport",
           "Carbonic anhydrase (fastest enzyme, Zn²⁺ cofactor) is concentrated inside RBCs (very small amount in plasma); Hamburger's Chloride shift maintains ionic balance!", "", key=True),
    ],
    "zoo_04": [
        _f("f59_z04_5", "ECG Waves & Clinical Correlations", r"\text{P (Atrial Depol)} \to \text{QRS (Ventricular Depol)} \to \text{T (Ventricular Repol)}", "ECG",
           "Counting QRS complexes in a given time period determines heart beat rate; end of T-wave marks end of systole!", "", key=True),
    ],
    "zoo_08": [
        _f("f59_z08_5", "Endocrine Disorders Quick Match (NCERT)", r"\text{Exophthalmic Goitre (Graves': }\uparrow\text{T}_3/\text{T}_4\text{)} \mid \text{Addison's (}\downarrow\text{Adrenal Cortex)} \mid \text{Cretinism (}\downarrow\text{Thyroid in child)}", "Disorders",
           "Pineal gland secretes Melatonin regulating 24-hour diurnal rhythm (sleep-wake cycle); Thymus degenerates in old age → weaker immunity!", "", key=True),
    ],
}
