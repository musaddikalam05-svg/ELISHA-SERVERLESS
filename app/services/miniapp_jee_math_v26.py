# -*- coding: utf-8 -*-
"""✨ELISHA ACADEMY v26.1 — Complete 28-Chapter JEE Mathematics Engine + NEET/JEE Track Sync."""
from __future__ import annotations

from datetime import datetime
import json
import logging
from pathlib import Path
import sqlite3
from typing import Any
from zoneinfo import ZoneInfo

from app.services import miniapp_db as db

logger = logging.getLogger(__name__)
IST = ZoneInfo("Asia/Kolkata")

# Complete 28 Official NTA JEE Main + NCERT (Class 11 & 12) Mathematics Chapters (Zero Duplicates)
JEE_MATH_CHAPTERS: list[str] = [
    "Sets",
    "Relations and Functions",
    "Linear Inequalities",
    "Complex Numbers",
    "Quadratic Equations",
    "Permutations and Combinations",
    "Binomial Theorem",
    "Sequence and Series",
    "Matrices",
    "Determinants",
    "Trigonometric Functions",
    "Inverse Trigonometric Functions",
    "Straight Lines",
    "Circles",
    "Parabola",
    "Ellipse",
    "Hyperbola",
    "Limits",
    "Continuity and Differentiability",
    "Applications of Derivatives",
    "Indefinite Integrals",
    "Definite Integrals",
    "Area Under Curves",
    "Differential Equations",
    "Vector Algebra",
    "Three Dimensional Geometry",
    "Statistics",
    "Probability",
]

# Legacy v26.0 combined chapter names -> exact split mapping when migrating starter MCQs
_LEGACY_STARTER_CHAPTER_FIX: dict[str, str] = {
    "If a finite set A has 5 elements": "Sets",
    "The domain of the real-valued function f(x) = 1 / sqrt(9 - x^2)": "Relations and Functions",
    "The value of i^2026 + i^2027": "Complex Numbers",
    "If α and β are the roots of x^2 - 5x + 6 = 0": "Quadratic Equations",
    "If A is a square matrix of order 3 such that |A| = 4": "Determinants",
    "If A is a 3 × 3 matrix with |A| = 5": "Matrices",
    "The value of lim (x -> 0) [ sin(5x)": "Limits",
    "The derivative of y = e^(2x)": "Continuity and Differentiability",
    "The value of the definite integral ∫(0 to π/2)": "Definite Integrals",
    "The value of ∫ (1 / (1 + x^2)) dx from x = 0 to x = 1": "Definite Integrals",
    "The eccentricity of the ellipse": "Ellipse",
    "The length of the latus rectum of the parabola": "Parabola",
    "Two fair dice are thrown simultaneously": "Probability",
    "If P(A) = 0.4, P(B) = 0.5": "Probability",
    "The principal value of sin^-1": "Inverse Trigonometric Functions",
    "The maximum value of 3 sin x + 4 cos x": "Trigonometric Functions",
}

# 56 Verified JEE Main / NCERT Mathematics Starter MCQs (Exactly 2 per chapter across all 28 chapters!)
STARTER_MATH_MCQS: list[dict[str, Any]] = [
    # 1. Sets
    {
        "chapter": "Sets",
        "question": "If a finite set A has 5 elements, the number of non-empty proper subsets of A is:",
        "options": ["30", "31", "32", "29"],
        "correct": 0,
        "explanation": "Total subsets = 2^5 = 32. Excluding the empty set and A itself gives 32 - 2 = 30.",
    },
    {
        "chapter": "Sets",
        "question": "If n(A) = 25, n(B) = 20 and n(A ∩ B) = 8, then n(A ∪ B) is equal to:",
        "options": ["37", "45", "53", "33"],
        "correct": 0,
        "explanation": "n(A ∪ B) = n(A) + n(B) - n(A ∩ B) = 25 + 20 - 8 = 37.",
    },
    # 2. Relations and Functions
    {
        "chapter": "Relations and Functions",
        "question": "The domain of the real-valued function f(x) = 1 / sqrt(9 - x^2) is:",
        "options": ["[-3, 3]", "(-3, 3)", "(-∞, -3) ∪ (3, ∞)", "[0, 3)"],
        "correct": 1,
        "explanation": "For f(x) to be real and defined, 9 - x^2 > 0 => x^2 < 9 => x ∈ (-3, 3).",
    },
    {
        "chapter": "Relations and Functions",
        "question": "If a set A has 3 elements and a set B has 2 elements, the total number of relations from A to B is:",
        "options": ["6", "32", "64", "8"],
        "correct": 2,
        "explanation": "Number of relations from A to B is 2^(n(A)×n(B)) = 2^(3×2) = 2^6 = 64.",
    },
    # 3. Linear Inequalities
    {
        "chapter": "Linear Inequalities",
        "question": "The solution set of the inequality (2x - 3) / 4 >= (x + 1) / 3 for real x is:",
        "options": ["[13/2, ∞)", "(-∞, 13/2]", "[5/2, ∞)", "(13/2, ∞)"],
        "correct": 0,
        "explanation": "Multiply by 12: 3(2x - 3) >= 4(x + 1) => 6x - 9 >= 4x + 4 => 2x >= 13 => x >= 13/2.",
    },
    {
        "chapter": "Linear Inequalities",
        "question": "The set of all real values of x satisfying |x - 2| <= 5 is:",
        "options": ["[-3, 7]", "(-3, 7)", "[-7, 3]", "[2, 7]"],
        "correct": 0,
        "explanation": "|x - 2| <= 5 => -5 <= x - 2 <= 5 => -3 <= x <= 7, i.e. [-3, 7].",
    },
    # 4. Complex Numbers
    {
        "chapter": "Complex Numbers",
        "question": "The value of i^2026 + i^2027 + i^2028 + i^2029 (where i = sqrt(-1)) is:",
        "options": ["1", "-1", "0", "2i"],
        "correct": 2,
        "explanation": "Sum of any four consecutive integral powers of i is always 0.",
    },
    {
        "chapter": "Complex Numbers",
        "question": "The modulus of the complex number z = (3 + 4i) / (1 - i) is:",
        "options": ["5 / √2", "5", "5√2", "7 / √2"],
        "correct": 0,
        "explanation": "|z| = |3 + 4i| / |1 - i| = sqrt(9 + 16) / sqrt(1 + 1) = 5 / √2.",
    },
    # 5. Quadratic Equations
    {
        "chapter": "Quadratic Equations",
        "question": "If α and β are the roots of x^2 - 5x + 6 = 0, then the value of α^2 + β^2 is:",
        "options": ["13", "25", "19", "11"],
        "correct": 0,
        "explanation": "α + β = 5, αβ = 6 => α^2 + β^2 = (α + β)^2 - 2αβ = 25 - 12 = 13.",
    },
    {
        "chapter": "Quadratic Equations",
        "question": "If the quadratic equation x^2 - kx + 9 = 0 has equal real roots, then the positive value of k is:",
        "options": ["3", "6", "9", "18"],
        "correct": 1,
        "explanation": "For equal roots, D = k^2 - 4(1)(9) = 0 => k^2 = 36 => positive k = 6.",
    },
    # 6. Permutations and Combinations
    {
        "chapter": "Permutations and Combinations",
        "question": "The number of ways to arrange the letters of the word 'APPLE' is:",
        "options": ["120", "60", "24", "48"],
        "correct": 1,
        "explanation": "'APPLE' has 5 letters with P repeated twice => 5! / 2! = 60.",
    },
    {
        "chapter": "Permutations and Combinations",
        "question": "If C(n, 8) = C(n, 6), then the value of C(n, 2) is:",
        "options": ["91", "78", "105", "66"],
        "correct": 0,
        "explanation": "C(n, 8) = C(n, 6) => n = 8 + 6 = 14 => C(14, 2) = 14×13/2 = 91.",
    },
    # 7. Binomial Theorem
    {
        "chapter": "Binomial Theorem",
        "question": "The total number of terms in the expansion of (x + a)^10 + (x - a)^10 after simplification is:",
        "options": ["11", "10", "6", "5"],
        "correct": 2,
        "explanation": "For even n, (x + a)^n + (x - a)^n has (n/2 + 1) terms => 10/2 + 1 = 6.",
    },
    {
        "chapter": "Binomial Theorem",
        "question": "The sum of all binomial coefficients in the expansion of (1 + x)^8 is:",
        "options": ["128", "256", "512", "64"],
        "correct": 1,
        "explanation": "Putting x = 1 in (1 + x)^8 gives 2^8 = 256.",
    },
    # 8. Sequence and Series
    {
        "chapter": "Sequence and Series",
        "question": "The sum of the infinite geometric series 1 + 1/3 + 1/9 + 1/27 + ... is:",
        "options": ["3/2", "2", "4/3", "3"],
        "correct": 0,
        "explanation": "For |r| < 1, S_∞ = a / (1 - r) = 1 / (1 - 1/3) = 3/2.",
    },
    {
        "chapter": "Sequence and Series",
        "question": "If the 3rd term of an AP is 7 and the 7th term is 19, then the 10th term is:",
        "options": ["25", "28", "31", "22"],
        "correct": 1,
        "explanation": "4d = 19 - 7 = 12 => d = 3, a = 1 => T_10 = 1 + 9(3) = 28.",
    },
    # 9. Matrices
    {
        "chapter": "Matrices",
        "question": "If A is a 3 × 3 matrix with |A| = 5, then the determinant of adj(A) is:",
        "options": ["5", "15", "25", "125"],
        "correct": 2,
        "explanation": "For an n × n matrix, |adj(A)| = |A|^(n-1) = 5^(3-1) = 25.",
    },
    {
        "chapter": "Matrices",
        "question": "If A is a matrix of order 2 × 3 and B is a matrix of order 3 × 4, then the order of the product matrix AB is:",
        "options": ["3 × 3", "2 × 4", "4 × 2", "2 × 3"],
        "correct": 1,
        "explanation": "Product of an (m × n) matrix and an (n × p) matrix has order (m × p) = 2 × 4.",
    },
    # 10. Determinants
    {
        "chapter": "Determinants",
        "question": "If A is a square matrix of order 3 such that |A| = 4, then the value of |2A| is:",
        "options": ["8", "16", "32", "64"],
        "correct": 2,
        "explanation": "For an n × n matrix, |kA| = k^n |A| = 2^3 × 4 = 32.",
    },
    {
        "chapter": "Determinants",
        "question": "The value of the determinant of any skew-symmetric matrix of odd order (e.g. 3 × 3) is always:",
        "options": ["1", "-1", "0", "3"],
        "correct": 2,
        "explanation": "For skew-symmetric A, A^T = -A => |A| = (-1)^n |A|. For odd n, |A| = -|A| => |A| = 0.",
    },
    # 11. Trigonometric Functions
    {
        "chapter": "Trigonometric Functions",
        "question": "The maximum value of 3 sin x + 4 cos x for all real x is:",
        "options": ["7", "5", "4", "1"],
        "correct": 1,
        "explanation": "Max value of a sin x + b cos x is sqrt(a^2 + b^2) = sqrt(9 + 16) = 5.",
    },
    {
        "chapter": "Trigonometric Functions",
        "question": "The value of sin 75° + sin 15° is:",
        "options": ["√3 / √2", "√6 / 2", "1 / √2", "√3 / 2"],
        "correct": 1,
        "explanation": "sin 75° + sin 15° = 2 sin 45° cos 30° = 2 × (1/√2) × (√3/2) = √6 / 2.",
    },
    # 12. Inverse Trigonometric Functions
    {
        "chapter": "Inverse Trigonometric Functions",
        "question": "The principal value of sin^-1( -1/2 ) is:",
        "options": ["π/6", "-π/6", "5π/6", "-π/3"],
        "correct": 1,
        "explanation": "Principal range of sin^-1 is [-π/2, π/2], and sin(-π/6) = -1/2.",
    },
    {
        "chapter": "Inverse Trigonometric Functions",
        "question": "The value of tan^-1(1/2) + tan^-1(1/3) is:",
        "options": ["π/6", "π/4", "π/3", "π/2"],
        "correct": 1,
        "explanation": "tan^-1((1/2 + 1/3) / (1 - 1/6)) = tan^-1((5/6)/(5/6)) = tan^-1(1) = π/4.",
    },
    # 13. Straight Lines
    {
        "chapter": "Straight Lines",
        "question": "The perpendicular distance of the point (3, 4) from the line 3x + 4y - 10 = 0 is:",
        "options": ["3", "5", "2", "15"],
        "correct": 0,
        "explanation": "d = |3(3) + 4(4) - 10| / sqrt(3^2 + 4^2) = 15 / 5 = 3.",
    },
    {
        "chapter": "Straight Lines",
        "question": "If two lines 2x + ky = 5 and 3x - 6y = 7 are perpendicular to each other, then the value of k is:",
        "options": ["1", "-1", "4", "-4"],
        "correct": 0,
        "explanation": "For perpendicular lines a1·a2 + b1·b2 = 0 => 2(3) + k(-6) = 0 => 6k = 6 => k = 1.",
    },
    # 14. Circles
    {
        "chapter": "Circles",
        "question": "The radius of the circle x^2 + y^2 - 6x + 8y - 11 = 0 is:",
        "options": ["4", "5", "6", "7"],
        "correct": 2,
        "explanation": "Here g = -3, f = 4, c = -11 => r = sqrt(g^2 + f^2 - c) = sqrt(9 + 16 + 11) = sqrt(36) = 6.",
    },
    {
        "chapter": "Circles",
        "question": "The length of the tangent drawn from the point (5, 1) to the circle x^2 + y^2 + 6x - 4y - 3 = 0 is:",
        "options": ["7", "8", "6", "5"],
        "correct": 0,
        "explanation": "L = sqrt(S1) = sqrt(25 + 1 + 30 - 4 - 3) = sqrt(49) = 7.",
    },
    # 15. Parabola
    {
        "chapter": "Parabola",
        "question": "The length of the latus rectum of the parabola y^2 = 12x is:",
        "options": ["3", "6", "12", "24"],
        "correct": 2,
        "explanation": "Comparing with y^2 = 4ax gives 4a = 12, which is the length of the latus rectum.",
    },
    {
        "chapter": "Parabola",
        "question": "The coordinates of the focus of the parabola y^2 = 16x are:",
        "options": ["(4, 0)", "(0, 4)", "(8, 0)", "(16, 0)"],
        "correct": 0,
        "explanation": "Comparing y^2 = 16x with y^2 = 4ax gives a = 4, so focus is (a, 0) = (4, 0).",
    },
    # 16. Ellipse
    {
        "chapter": "Ellipse",
        "question": "The eccentricity of the ellipse x^2 / 25 + y^2 / 16 = 1 is:",
        "options": ["3/5", "4/5", "9/25", "1/5"],
        "correct": 0,
        "explanation": "a^2 = 25, b^2 = 16 => e = sqrt(1 - b^2/a^2) = sqrt(9/25) = 3/5.",
    },
    {
        "chapter": "Ellipse",
        "question": "The length of the latus rectum of the ellipse x^2 / 16 + y^2 / 9 = 1 is:",
        "options": ["9/2", "9/4", "16/3", "32/3"],
        "correct": 0,
        "explanation": "Here a = 4, b^2 = 9. Length of latus rectum = 2b^2 / a = 18 / 4 = 9/2.",
    },
    # 17. Hyperbola
    {
        "chapter": "Hyperbola",
        "question": "The eccentricity of the hyperbola x^2 / 9 - y^2 / 16 = 1 is:",
        "options": ["5/3", "5/4", "4/3", "√7/3"],
        "correct": 0,
        "explanation": "Here a^2 = 9, b^2 = 16 => e = sqrt(1 + b^2/a^2) = sqrt(1 + 16/9) = 5/3.",
    },
    {
        "chapter": "Hyperbola",
        "question": "The eccentricity of a rectangular hyperbola (where a = b) is always:",
        "options": ["1", "√2", "2", "1/√2"],
        "correct": 1,
        "explanation": "When a = b, e = sqrt(1 + b^2/a^2) = sqrt(1 + 1) = √2.",
    },
    # 18. Limits
    {
        "chapter": "Limits",
        "question": "The value of lim (x -> 0) [ sin(5x) / (3x) ] is:",
        "options": ["3/5", "5/3", "1", "0"],
        "correct": 1,
        "explanation": "lim (x -> 0) [(sin 5x / 5x) × (5/3)] = 1 × 5/3 = 5/3.",
    },
    {
        "chapter": "Limits",
        "question": "The value of lim (x -> 0) [ (1 - cos x) / x^2 ] is:",
        "options": ["0", "1", "1/2", "2"],
        "correct": 2,
        "explanation": "1 - cos x = 2 sin^2(x/2), so lim (x -> 0) [2(sin(x/2)/(x/2))^2 × (1/4)] = 1/2.",
    },
    # 19. Continuity and Differentiability
    {
        "chapter": "Continuity and Differentiability",
        "question": "The derivative of y = e^(2x) · sin(x) with respect to x at x = 0 is:",
        "options": ["0", "1", "2", "3"],
        "correct": 1,
        "explanation": "dy/dx = e^(2x)(2 sin x + cos x). At x = 0, dy/dx = 1(0 + 1) = 1.",
    },
    {
        "chapter": "Continuity and Differentiability",
        "question": "The function f(x) = |x - 3| is:",
        "options": ["Continuous and differentiable at x = 3", "Continuous but not differentiable at x = 3", "Discontinuous at x = 3", "Differentiable but not continuous at x = 3"],
        "correct": 1,
        "explanation": "|x - 3| has a sharp corner at x = 3 (LHD = -1, RHD = +1), so it is continuous but not differentiable at x = 3.",
    },
    # 20. Applications of Derivatives
    {
        "chapter": "Applications of Derivatives",
        "question": "The local minimum value of the function f(x) = x^2 - 6x + 13 for real x is:",
        "options": ["3", "4", "13", "-4"],
        "correct": 1,
        "explanation": "f'(x) = 2x - 6 = 0 => x = 3. f(3) = 9 - 18 + 13 = 4 (and f''(3) = 2 > 0).",
    },
    {
        "chapter": "Applications of Derivatives",
        "question": "The slope of the tangent to the curve y = x^3 - 2x + 1 at the point x = 2 is:",
        "options": ["10", "12", "8", "6"],
        "correct": 0,
        "explanation": "dy/dx = 3x^2 - 2. At x = 2, slope = 3(4) - 2 = 10.",
    },
    # 21. Indefinite Integrals
    {
        "chapter": "Indefinite Integrals",
        "question": "The value of the indefinite integral ∫ e^x (sin x + cos x) dx is:",
        "options": ["e^x cos x + C", "e^x sin x + C", "-e^x sin x + C", "e^x (sin x - cos x) + C"],
        "correct": 1,
        "explanation": "Using ∫ e^x [f(x) + f'(x)] dx = e^x f(x) + C with f(x) = sin x gives e^x sin x + C.",
    },
    {
        "chapter": "Indefinite Integrals",
        "question": "The integral ∫ [ (2x) / (x^2 + 1) ] dx is equal to:",
        "options": ["tan^-1(x) + C", "ln(x^2 + 1) + C", "2 ln(x^2 + 1) + C", "1 / (x^2 + 1) + C"],
        "correct": 1,
        "explanation": "Put t = x^2 + 1 => dt = 2x dx. Integral = ∫ dt/t = ln(x^2 + 1) + C.",
    },
    # 22. Definite Integrals
    {
        "chapter": "Definite Integrals",
        "question": "The value of the definite integral ∫(0 to π/2) [ sin x / (sin x + cos x) ] dx is:",
        "options": ["π/2", "π/4", "π", "1"],
        "correct": 1,
        "explanation": "By King's property, 2I = ∫(0 to π/2) 1 dx = π/2 => I = π/4.",
    },
    {
        "chapter": "Definite Integrals",
        "question": "The value of ∫(-1 to 1) x^5 · cos(x) dx is:",
        "options": ["0", "2", "1/3", "π/2"],
        "correct": 0,
        "explanation": "f(x) = x^5 cos x is an odd function (f(-x) = -f(x)), so its integral over symmetric limits [-1, 1] is 0.",
    },
    # 23. Area Under Curves
    {
        "chapter": "Area Under Curves",
        "question": "The area bounded by the curve y = x^2, the x-axis, and the vertical lines x = 0 and x = 3 is:",
        "options": ["3 sq. units", "9 sq. units", "27 sq. units", "9/2 sq. units"],
        "correct": 1,
        "explanation": "Area = ∫(0 to 3) x^2 dx = [x^3 / 3] from 0 to 3 = 27 / 3 = 9 sq. units.",
    },
    {
        "chapter": "Area Under Curves",
        "question": "The area enclosed by the parabola y^2 = 4x and the line y = x is:",
        "options": ["8/3 sq. units", "4/3 sq. units", "16/3 sq. units", "2 sq. units"],
        "correct": 0,
        "explanation": "Intersection points are x = 0 and x = 4. Area = ∫(0 to 4) (2√x - x) dx = [4/3 x^(3/2) - x^2/2]_0^4 = 32/3 - 8 = 8/3.",
    },
    # 24. Differential Equations
    {
        "chapter": "Differential Equations",
        "question": "The order and degree of the differential equation (d^2y/dx^2)^3 + (dy/dx)^4 + y = 0 are respectively:",
        "options": ["2 and 3", "3 and 2", "2 and 4", "1 and 4"],
        "correct": 0,
        "explanation": "Highest order derivative is d^2y/dx^2 (order = 2) with exponent 3 (degree = 3).",
    },
    {
        "chapter": "Differential Equations",
        "question": "The integrating factor (I.F.) of the linear differential equation dy/dx + (2/x)y = x^2 (x > 0) is:",
        "options": ["x", "x^2", "2x", "e^(2x)"],
        "correct": 1,
        "explanation": "I.F. = e^(∫ (2/x) dx) = e^(2 ln x) = e^(ln x^2) = x^2.",
    },
    # 25. Vector Algebra
    {
        "chapter": "Vector Algebra",
        "question": "If |a| = 3, |b| = 4 and the angle between vectors a and b is 60°, then a · b is:",
        "options": ["6", "12", "6√3", "0"],
        "correct": 0,
        "explanation": "a · b = |a||b| cos 60° = 3 × 4 × 1/2 = 6.",
    },
    {
        "chapter": "Vector Algebra",
        "question": "The area of the parallelogram whose adjacent sides are vectors a = i + 2j and b = 3i + j is:",
        "options": ["5 sq. units", "7 sq. units", "4 sq. units", "3 sq. units"],
        "correct": 0,
        "explanation": "a × b = (1×1 - 2×3)k = -5k => Area = |a × b| = 5 sq. units.",
    },
    # 26. Three Dimensional Geometry
    {
        "chapter": "Three Dimensional Geometry",
        "question": "If a line makes equal angles with the three coordinate axes, then the square of each direction cosine is:",
        "options": ["1/2", "1/3", "1/4", "1/√3"],
        "correct": 1,
        "explanation": "l^2 + m^2 + n^2 = 1 and l = m = n => 3l^2 = 1 => l^2 = 1/3.",
    },
    {
        "chapter": "Three Dimensional Geometry",
        "question": "The distance between the points P(1, -2, 3) and Q(4, 2, 3) in 3D space is:",
        "options": ["3", "4", "5", "7"],
        "correct": 2,
        "explanation": "PQ = sqrt((4-1)^2 + (2-(-2))^2 + (3-3)^2) = sqrt(9 + 16 + 0) = 5.",
    },
    # 27. Statistics
    {
        "chapter": "Statistics",
        "question": "The variance of the first 5 natural numbers (1, 2, 3, 4, 5) is:",
        "options": ["1", "2", "√2", "3"],
        "correct": 1,
        "explanation": "Variance of first n natural numbers = (n^2 - 1) / 12 = (25 - 1) / 12 = 2.",
    },
    {
        "chapter": "Statistics",
        "question": "If each observation of a data set with variance 9 is multiplied by 2, then the new variance becomes:",
        "options": ["9", "18", "36", "81"],
        "correct": 2,
        "explanation": "Multiplying all observations by k multiplies variance by k^2 => 2^2 × 9 = 36.",
    },
    # 28. Probability
    {
        "chapter": "Probability",
        "question": "Two fair dice are thrown simultaneously. The probability of getting a sum of 9 is:",
        "options": ["1/6", "1/9", "1/12", "5/36"],
        "correct": 1,
        "explanation": "Favourable outcomes: (3,6), (4,5), (5,4), (6,3) = 4 out of 36 => 1/9.",
    },
    {
        "chapter": "Probability",
        "question": "If P(A) = 0.4, P(B) = 0.5 and A, B are independent events, then P(A ∪ B) is:",
        "options": ["0.9", "0.7", "0.2", "0.8"],
        "correct": 1,
        "explanation": "P(A ∩ B) = 0.4 × 0.5 = 0.2 => P(A ∪ B) = 0.4 + 0.5 - 0.2 = 0.7.",
    },
]


def _now_iso() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _table_exists(con: sqlite3.Connection, table: str) -> bool:
    try:
        return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())
    except Exception:
        return False


def _get_cols(con: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()}
    except Exception:
        return set()


def ensure_v26_tables(con: sqlite3.Connection | None = None) -> None:
    own = con is None
    if con is None:
        con = db._connect_app()
    try:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS v26_user_track (
                user_id INTEGER PRIMARY KEY,
                exam_track TEXT DEFAULT 'NEET',
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v26_math_attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                chapter TEXT DEFAULT '',
                is_correct INTEGER NOT NULL,
                attempted_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_v26_math_uid ON v26_math_attempts(user_id, chapter);
        """)
        if own:
            con.commit()
    finally:
        if own:
            con.close()


def sync_all_28_math_chapters_in_db() -> dict[str, Any]:
    """Migrates v26.0 combined starter chapter names into exact 28 chapters AND ensures every single one of the 28 JEE chapters has starter MCQs!"""
    q_path = getattr(db, "QUIZ_DB_PATH", None)
    if not q_path:
        root = getattr(db, "ROOT_DIR", Path(__file__).resolve().parents[2])
        q_path = Path(root) / "quiz_bot.db"
    q_path = Path(q_path)
    if not q_path.is_file():
        return {"ok": False, "seeded": 0, "migrated": 0, "reason": "quiz_bot.db not found"}

    con = sqlite3.connect(q_path, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        if not _table_exists(con, "question_bank"):
            return {"ok": False, "seeded": 0, "migrated": 0, "reason": "question_bank missing"}

        cols = _get_cols(con, "question_bank")
        q_col = next((c for c in ("question_text", "question", "text", "prompt") if c in cols), None)
        if not q_col or "subject" not in cols or "chapter" not in cols:
            return {"ok": False, "seeded": 0, "migrated": 0, "reason": "Incompatible question_bank schema"}

        # 1) Migrate old v26.0 merged starter chapter names to exact new split chapter names!
        migrated = 0
        for prefix, exact_ch in _LEGACY_STARTER_CHAPTER_FIX.items():
            cur = con.execute(
                f"UPDATE question_bank SET chapter=? "
                f"WHERE LOWER(COALESCE(subject,'')) LIKE '%math%' AND {q_col} LIKE ? AND chapter != ?",
                (exact_ch, f"{prefix}%", exact_ch),
            )
            migrated += int(cur.rowcount or 0)

        # 2) Check which starter questions already exist (by normalized prefix) so we never duplicate!
        existing_prefixes = {
            str(r[0] or "").strip().lower()[:65]
            for r in con.execute(
                f"SELECT {q_col} FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%'"
            ).fetchall()
        }

        now = _now_iso()
        inserted = 0
        for item in STARTER_MATH_MCQS:
            pref = item["question"].strip().lower()[:65]
            if pref in existing_prefixes:
                continue
            existing_prefixes.add(pref)

            opts = item["options"]
            c_idx = int(item["correct"])
            c_letter = "ABCD"[c_idx]
            row_map: dict[str, Any] = {
                "subject": "Mathematics",
                "chapter": item["chapter"],
                q_col: item["question"],
            }
            if "topic" in cols:
                row_map["topic"] = item["chapter"]
            if "exam" in cols:
                row_map["exam"] = "JEE"
            if "options_json" in cols:
                row_map["options_json"] = json.dumps(opts, ensure_ascii=False)
            elif "options" in cols:
                row_map["options"] = json.dumps(opts, ensure_ascii=False)

            for grp in (
                ("option_a", "option_b", "option_c", "option_d"),
                ("opt_a", "opt_b", "opt_c", "opt_d"),
                ("option1", "option2", "option3", "option4"),
                ("a", "b", "c", "d"),
            ):
                if all(k in cols for k in grp):
                    for k, val in zip(grp, opts):
                        row_map[k] = val
                    break

            if "correct_option" in cols:
                row_map["correct_option"] = c_letter
            if "correct_index" in cols:
                row_map["correct_index"] = c_idx
            if "correct_answer" in cols:
                row_map["correct_answer"] = c_letter
            if "answer" in cols and "correct_option" not in cols:
                row_map["answer"] = c_letter

            for ec in ("explanation", "solution", "rationale"):
                if ec in cols:
                    row_map[ec] = item["explanation"]
                    break
            for sc in ("source", "origin"):
                if sc in cols:
                    row_map[sc] = "jee_ncert_verified"
                    break
            for vc in ("is_verified", "verified", "ai_verified", "audit_passed"):
                if vc in cols:
                    row_map[vc] = 1
            for tc in ("created_at", "added_at", "updated_at"):
                if tc in cols:
                    row_map[tc] = now

            import hashlib as _hl
            _qhash = _hl.sha256(f"mathematics|{item['chapter']}|{item['question']}".lower().encode("utf-8")).hexdigest()
            for _hc in ("question_hash", "q_hash", "content_hash", "text_hash", "hash"):
                if _hc in cols and _hc not in row_map:
                    row_map[_hc] = _qhash
            for _r in con.execute("PRAGMA table_info(question_bank)").fetchall():
                _cn, _ct, _nn, _dv, _pk = str(_r[1]), str(_r[2] or "").upper(), int(_r[3] or 0), _r[4], int(_r[5] or 0)
                if _nn and _dv is None and not _pk and _cn not in row_map:
                    row_map[_cn] = 0 if ("INT" in _ct or "REAL" in _ct) else ("medium" if "diff" in _cn.lower() else ("JEE" if "exam" in _cn.lower() else ""))
            klist = list(row_map.keys())
            ph = ",".join("?" for _ in klist)
            try:
                cur2 = con.execute(f"INSERT OR IGNORE INTO question_bank ({', '.join(klist)}) VALUES ({ph})", [row_map[k] for k in klist])
                if cur2.rowcount > 0:
                    inserted += 1
            except Exception as exc:
                logger.debug("Math seed insert skipped: %s", exc)

        con.commit()
        total_now = int(
            con.execute("SELECT COUNT(*) FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%'").fetchone()[0] or 0
        )
        ch_now = int(
            con.execute(
                "SELECT COUNT(DISTINCT TRIM(chapter)) FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%' AND TRIM(COALESCE(chapter,''))!=''"
            ).fetchone()[0]
            or 0
        )
        return {"ok": True, "migrated": migrated, "seeded": inserted, "total_math_qs": total_now, "total_math_chapters": ch_now}
    finally:
        con.close()


# Keep backward-compatible alias
seed_starter_math_if_empty = sync_all_28_math_chapters_in_db


def get_user_exam_track(user_id: int) -> str:
    con = db._connect_app()
    try:
        ensure_v26_tables(con)
        row = con.execute("SELECT exam_track FROM v26_user_track WHERE user_id=?", (int(user_id),)).fetchone()
        val = str(row["exam_track"] if row else "NEET").upper()
        return "JEE" if val == "JEE" else "NEET"
    finally:
        con.close()


def set_user_exam_track(user_id: int, track: str) -> dict[str, Any]:
    clean = "JEE" if str(track or "").strip().upper() == "JEE" else "NEET"
    con = db._connect_app()
    try:
        ensure_v26_tables(con)
        con.execute(
            """
            INSERT INTO v26_user_track (user_id, exam_track, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET exam_track=excluded.exam_track, updated_at=excluded.updated_at
            """,
            (int(user_id), clean, _now_iso()),
        )
        con.commit()
        return {"ok": True, "exam_track": clean}
    finally:
        con.close()


def get_math_practice_overview(user_id: int) -> dict[str, Any]:
    total_q = 0
    db_counts: dict[str, int] = {}
    db_exact_names: dict[str, str] = {}

    qcon = db._connect_quiz_ro()
    if qcon is not None and _table_exists(qcon, "question_bank"):
        try:
            total_q = int(
                qcon.execute("SELECT COUNT(*) FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%'").fetchone()[0]
                or 0
            )
            rows = qcon.execute(
                "SELECT COALESCE(NULLIF(TRIM(chapter),''), 'General Mathematics') AS ch, COUNT(*) AS cnt "
                "FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%' "
                "GROUP BY ch"
            ).fetchall()
            for r in rows:
                name = str(r["ch"]).strip()
                k = name.lower()
                db_counts[k] = db_counts.get(k, 0) + int(r["cnt"] or 0)
                db_exact_names[k] = name
        finally:
            qcon.close()

    # Build ordered list starting with ALL 28 official JEE Mathematics chapters (plus any extra DB chapters!)
    chapters_out: list[dict[str, Any]] = []
    seen_low: set[str] = set()
    for official_ch in JEE_MATH_CHAPTERS:
        k = official_ch.lower()
        seen_low.add(k)
        chapters_out.append({"chapter": official_ch, "count": db_counts.get(k, 0)})

    for k, cnt in sorted(db_counts.items(), key=lambda x: -x[1]):
        if k not in seen_low and cnt > 0:
            chapters_out.append({"chapter": db_exact_names[k], "count": cnt})

    attempted = 0
    correct = 0
    ch_stats: dict[str, dict[str, int]] = {}
    acon = db._connect_app()
    try:
        ensure_v26_tables(acon)
        row = acon.execute(
            "SELECT COUNT(*) AS att, COALESCE(SUM(is_correct), 0) AS cor FROM v26_math_attempts WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        if row:
            attempted = int(row["att"] or 0)
            correct = int(row["cor"] or 0)
        for cr in acon.execute(
            "SELECT chapter, COUNT(*) AS att, COALESCE(SUM(is_correct), 0) AS cor FROM v26_math_attempts WHERE user_id=? GROUP BY chapter",
            (int(user_id),),
        ).fetchall():
            ch_stats[str(cr["chapter"] or "").lower()] = {"attempted": int(cr["att"] or 0), "correct": int(cr["cor"] or 0)}
    finally:
        acon.close()

    for ch in chapters_out:
        st = ch_stats.get(ch["chapter"].lower()) or {"attempted": 0, "correct": 0}
        ch["attempted"] = st["attempted"]
        ch["accuracy"] = round((st["correct"] / st["attempted"]) * 100) if st["attempted"] > 0 else None

    acc_pct = round((correct / attempted) * 100) if attempted > 0 else None
    return {
        "ok": True,
        "subject": "Mathematics",
        "total_questions": total_q,
        "total_chapters": len(chapters_out),
        "attempted": attempted,
        "correct": correct,
        "accuracy_pct": acc_pct,
        "chapters": chapters_out,
        "exam_track": get_user_exam_track(user_id),
    }


def _extract_math_q(row: sqlite3.Row) -> dict[str, Any]:
    r = dict(row)
    qid = int(r.get("id") or 0)
    q_text = ""
    for k in ("question_text", "question", "text", "prompt"):
        if r.get(k):
            q_text = str(r[k]).strip()
            break

    opts: list[str] = []
    for k in ("options_json", "options", "choices_json"):
        if r.get(k):
            try:
                p = json.loads(r[k]) if isinstance(r[k], str) else r[k]
                if isinstance(p, list) and len(p) >= 2:
                    opts = [str(x).strip() for x in p[:4]]
                    break
            except Exception:
                pass
    if not opts:
        for grp in (
            ("option_a", "option_b", "option_c", "option_d"),
            ("opt_a", "opt_b", "opt_c", "opt_d"),
            ("option1", "option2", "option3", "option4"),
            ("a", "b", "c", "d"),
        ):
            vals = [r.get(k) for k in grp]
            if sum(1 for v in vals if v is not None and str(v).strip()) >= 2:
                opts = [str(v or "").strip() for v in vals]
                break
    while len(opts) < 4:
        opts.append(f"Option {'ABCD'[len(opts)]}")

    c_idx = 0
    for k in ("correct_index", "correct_option", "correct_answer", "answer"):
        v = r.get(k)
        if v is None or str(v).strip() == "":
            continue
        sv = str(v).strip().upper()
        if sv in ("A", "B", "C", "D"):
            c_idx = "ABCD".index(sv)
            break
        if sv in ("0", "1", "2", "3"):
            c_idx = int(sv)
            break
        if sv == "4":
            c_idx = 3
            break

    exp = ""
    for k in ("explanation", "solution", "rationale"):
        if r.get(k):
            exp = str(r[k]).strip()
            break

    img = ""
    for k in ("image_url", "diagram_url", "img_url", "image"):
        v = str(r.get(k) or "").strip()
        if v.startswith(("http", "/", "data:image")):
            img = v
            break

    return {
        "id": qid,
        "subject": "Mathematics",
        "chapter": str(r.get("chapter") or "General Mathematics"),
        "text": q_text,
        "options": opts,
        "correct_index": c_idx,
        "explanation": exp,
        "image_url": img,
    }


def get_math_practice_questions(chapter: str = "ALL", limit: int = 20) -> dict[str, Any]:
    lim = max(1, min(60, int(limit or 20)))
    ch = str(chapter or "ALL").strip()
    qcon = db._connect_quiz_ro()
    if qcon is None or not _table_exists(qcon, "question_bank"):
        if qcon:
            qcon.close()
        return {"ok": True, "chapter": ch, "questions": []}
    try:
        if ch.upper() == "ALL" or not ch:
            rows = qcon.execute(
                "SELECT * FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%' ORDER BY RANDOM() LIMIT ?",
                (lim,),
            ).fetchall()
        else:
            rows = qcon.execute(
                "SELECT * FROM question_bank WHERE LOWER(COALESCE(subject,'')) LIKE '%math%' AND LOWER(TRIM(COALESCE(chapter,'')))=? ORDER BY RANDOM() LIMIT ?",
                (ch.lower(), lim),
            ).fetchall()
        return {"ok": True, "chapter": ch, "questions": [_extract_math_q(r) for r in rows]}
    finally:
        qcon.close()


def record_math_practice_answer(user_id: int, question_id: int, chapter: str, is_correct: bool) -> dict[str, Any]:
    con = db._connect_app()
    try:
        ensure_v26_tables(con)
        con.execute(
            "INSERT INTO v26_math_attempts (user_id, question_id, chapter, is_correct, attempted_at) VALUES (?, ?, ?, ?, ?)",
            (int(user_id), int(question_id or 0), str(chapter or "")[:100], 1 if is_correct else 0, _now_iso()),
        )
        con.commit()
        return {"ok": True}
    finally:
        con.close()
