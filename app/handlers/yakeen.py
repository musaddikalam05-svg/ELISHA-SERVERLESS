from app.config.owners import (
    get_owner_ids as _elisha_get_owner_ids,
    is_owner_user as _elisha_is_owner,
    is_same_or_owner as _elisha_eq_owner,
)
import os
import asyncio
from datetime import date, datetime
from zoneinfo import ZoneInfo
from app.services.elisha_test_announcement_image import send_elisha_announcement_photo


# Yakeen NEET 2.0 2027 — Test Planner
# Physics uses the selected Physics syllabus column.
# Teacher names are intentionally NOT shown to users.

YAKEEN_TESTS = [
    {
        "date": "2026-07-19",
        "name": "NEET-1",
        "type": "Part Test",
        "physics": ["Basic Maths & Calculus (Mathematical Tools)"],
        "chemistry": ["Some Basic Concept of Chemistry"],
        "botany": ["Cell - The Unit of Life"],
        "zoology": ["Structural Organization in Animals"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-08-02",
        "name": "NEET-2",
        "type": "Part Test",
        "physics": ["Vectors"],
        "chemistry": ["Some Basic Concept of Chemistry"],
        "botany": ["Cell - The Unit of Life"],
        "zoology": [
            "Structural Organization in Animals",
            "Cell Junctions",
            "Connective Tissue",
            "Muscular Tissue",
            "Nervous Tissue",
            "FROG",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-08-16",
        "name": "Rank Booster Test-1",
        "type": "Part Test",
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
        ],
        "chemistry": ["Some Basic Concept of Chemistry"],
        "botany": ["Cell - The Unit of Life"],
        "zoology": ["Structural Organization in Animals"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-08-30",
        "name": "NEET-3",
        "type": "Part Test",
        "physics": [
            "Units and Measurements",
            "Motion in a straight line",
        ],
        "chemistry": [
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
        ],
        "botany": [
            "Cell Cycle and Cell Division",
            "The Living World",
        ],
        "zoology": ["Breathing and Exchange of Gases"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-09-13",
        "name": "NEET-4",
        "type": "Part Test",
        "physics": ["Motion in a plane"],
        "chemistry": [
            "Chemical Equilibrium",
            "Ionic Equilibrium",
        ],
        "botany": ["Biological Classification"],
        "zoology": ["Body Fluids and Circulation"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-09-27",
        "name": "Rank Booster Test-2",
        "type": "Part Test",
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
            "Ionic Equilibrium",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-10-04",
        "name": "AITS-1",
        "type": "Part Test",
        "physics": [
            "Mathematical Tools",
            "Motion in a Straight Line",
            "Motion in a Plane",
        ],
        "chemistry": [
            "Some Basic Concepts of Chemistry",
            "Redox Reactions",
        ],
        "botany": ["Cell - the unit of life"],
        "zoology": [
            "Structural Organization in Animals (including Frog & cockroach)"
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-10-18",
        "name": "NEET-5",
        "type": "Part Test",
        "physics": [
            "Laws of motion",
            "Work, energy and power",
            "Centre of mass and System of Particles",
        ],
        "chemistry": [
            "Electrochemistry",
            "Chemical Kinetics",
            "Structure of Atom",
        ],
        "botany": [
            "Plant Kingdom",
            "Morphology of Flowering Plants",
        ],
        "zoology": [
            "Excretory Products & their Elimination",
            "Locomotion & Movement",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-11-01",
        "name": "AITS-2",
        "type": "Part Test",
        "physics": [
            "Units and Measurements",
            "Laws of Motion",
            "Work, Energy and Power",
            "Centre of Mass & System of Particles",
        ],
        "chemistry": [
            "Stucture of Atom",
            "Thermodynamics & Thermochemistry",
        ],
        "botany": ["Cell Cycle and Cell Division"],
        "zoology": [
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-11-22",
        "name": "NEET-6",
        "type": "Part Test",
        "physics": [
            "Rotational Motion",
            "Gravitation",
            "Mechanical Properties of Solids",
        ],
        "chemistry": [
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
        ],
        "botany": [
            "Anatomy of Flowering Plants",
            "Respiration in Plants",
        ],
        "zoology": [
            "Neural Control & Coordination",
            "Chemical Coordination & Integration",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2026-12-27",
        "name": "Rank Booster Test-3",
        "type": "Part Test",
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
            "Laws of motion",
            "Work, energy and power",
            "Centre of mass and System of Particles",
            "Rotational Motion",
            "Gravitation",
            "Mechanical Properties of Solids",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
            "Ionic Equilibrium",
            "Electrochemistry",
            "Chemical Kinetics",
            "Structure of Atom",
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
            "Plant Kingdom",
            "Morphology of Flowering Plants",
            "Anatomy of Flowering Plants",
            "Respiration in Plants",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
            "Excretory Products & their Elimination",
            "Locomotion & Movement",
            "Neural Control & Coordination",
            "Chemical Coordination & Integration",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },


    {
        "date": "2026-12-12",
        "name": "AITS-3",
        "type": "Part Test",
        "physics": [
            "Rotational motion",
            "Mechanical Properties of Solids",
        ],
        "chemistry": ["Equilibrium"],
        "botany": [
            "The Living world",
            "Biological Classification",
        ],
        "zoology": [
            "Excretory Products and their Elimination",
            "Locomotion and Movement",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-01-10",
        "name": "NEET-7",
        "type": "Part Test",
        "physics": [
            "Mechanical Properties of Fluids",
            "Thermal Properties of matter",
            "Kinetic Theory",
            "Thermodynamics",
            "Oscillations",
            "Waves",
            "Electric Charges and Fields",
        ],
        "chemistry": [
            "Organic Chemistry: Some Basic principles and Techniques (IUPAC Naming)",
            "Organic Chemistry: Some Basic principles and Techniques (Isomerism)",
            "Organic Chemistry: Some Basic principles and Techniques (GOC)",
            "Hydrocarbon",
        ],
        "botany": [
            "Photosynthesis in Higher Plants",
            "Plant Growth and Development",
            "Sexual Reproduction in Flowering Plant",
        ],
        "zoology": [
            "Animal Kingdom",
            "Biomolecules",
            "Human Reproduction",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-01-17",
        "name": "AITS-4",
        "type": "Part Test",
        "physics": [
            "Gravitation",
            "Mechanical Properties of Fluids",
            "Thermal Properties of Matter",
            "Kinetic Theory",
        ],
        "chemistry": [
            "Solutions",
            "Electrochemistry",
        ],
        "botany": [
            "Plant Kingdom",
            "Morphology of Flowering Plants",
        ],
        "zoology": [
            "Neural Control and Coordination",
            "Chemical Coordination and Integration",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-01-31",
        "name": "Rank Booster Test-4",
        "type": "Part Test",
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
            "Laws of motion",
            "Work, energy and power",
            "Centre of mass and System of Particles",
            "Rotational Motion",
            "Gravitation",
            "Mechanical Properties of Solids",
            "Mechanical Properties of Fluids",
            "Thermal Properties of matter",
            "Kinetic Theory",
            "Thermodynamics",
            "Oscillations",
            "Waves",
            "Electric Charges and Fields",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
            "Ionic Equilibrium",
            "Electrochemistry",
            "Chemical Kinetics",
            "Structure of Atom",
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
            "Organic Chemistry: Some Basic principles and Techniques (IUPAC Naming)",
            "Organic Chemistry: Some Basic principles and Techniques (Isomerism)",
            "Organic Chemistry: Some Basic principles and Techniques (GOC)",
            "Hydrocarbon",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
            "Plant Kingdom",
            "Morphology of Flowering Plants",
            "Anatomy of Flowering Plants",
            "Respiration in Plants",
            "Photosynthesis in Higher Plants",
            "Plant Growth and Development",
            "Sexual Reproduction in Flowering Plant",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
            "Excretory Products & their Elimination",
            "Locomotion & Movement",
            "Neural Control & Coordination",
            "Chemical Coordination & Integration",
            "Animal Kingdom",
            "Biomolecules",
            "Human Reproduction",
            "Reproductive Health",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-02-14",
        "name": "NEET-8",
        "type": "Part Test",
        "physics": [
            "Electrostatic Potential and Capacitance",
            "Current Electricity",
            "Moving Charges and Magnetism",
            "Magnetism and Matter",
            "Electromagnetic Induction",
        ],
        "chemistry": [
            "Haloalkanes and Haloarenes",
            "Alcohols, Ethers and Phenols",
            "Aldehydes, Ketones and Carboxylic Acids",
        ],
        "botany": ["Molecular Basis of Inheritance"],
        "zoology": [
            "Reproductive Health",
            "Human Health and Diseases",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-02-21",
        "name": "AITS-5",
        "type": "Part Test",
        "physics": [
            "Thermodynamics",
            "Oscillations",
            "Waves",
            "Electric Charges and Fields",
        ],
        "chemistry": [
            "Organic Chemistry - IUPAC Nomenclature",
            "Organic Chemistry - Isomerism",
            "Chemical Kinetics",
        ],
        "botany": [
            "Anatomy of Flowering Plants",
            "Sexual Reproduction in Flowering Plants",
        ],
        "zoology": [
            "Animal Kingdom",
            "Human Reproduction",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-02-28",
        "name": "NEET-9",
        "type": "Part Test",
        "physics": [
            "Alternating Current",
            "Electromagnetic Waves",
        ],
        "chemistry": [
            "Amines",
            "Biomolecules",
            "Purification and Qualitative and Quantitative Analysis",
        ],
        "botany": [
            "Principle of Inheritance and Variation",
            "Microbes in Human Welfare",
        ],
        "zoology": [
            "Biotechnology: Principles & Processes",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-03-07",
        "name": "Rank Booster Test-5",
        "type": "Part Test",
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
            "Laws of motion",
            "Work, energy and power",
            "Centre of mass and System of Particles",
            "Rotational Motion",
            "Gravitation",
            "Mechanical Properties of Solids",
            "Mechanical Properties of Fluids",
            "Thermal Properties of matter",
            "Kinetic Theory",
            "Thermodynamics",
            "Oscillations",
            "Waves",
            "Electric Charges and Fields",
            "Electrostatic Potential and Capacitance",
            "Current Electricity",
            "Moving Charges and Magnetism",
            "Magnetism and Matter",
            "Electromagnetic Induction",
            "Alternating Current",
            "Electromagnetic Waves",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
            "Ionic Equilibrium",
            "Electrochemistry",
            "Chemical Kinetics",
            "Structure of Atom",
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
            "Organic Chemistry: Some Basic principles and Techniques (IUPAC Naming)",
            "Organic Chemistry: Some Basic principles and Techniques (Isomerism)",
            "Organic Chemistry: Some Basic principles and Techniques (GOC)",
            "Hydrocarbon",
            "Haloalkanes and Haloarenes",
            "Alcohols, Ethers and Phenols",
            "Aldehydes, Ketones and Carboxylic Acids",
            "Amines",
            "Biomolecules",
            "Purification and Qualitative and quantitative analysis",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
            "Plant Kingdom",
            "Morphology of Flowering Plants",
            "Anatomy of Flowering Plants",
            "Respiration in Plants",
            "Photosynthesis in Higher Plants",
            "Plant Growth and Development",
            "Sexual Reproduction in Flowering Plant",
            "Molecular Basis of Inheritance",
            "Principle of Inheritance and Variation",
            "Microbes in Human Welfare",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
            "Excretory Products & their Elimination",
            "Locomotion & Movement",
            "Neural Control & Coordination",
            "Chemical Coordination & Integration",
            "Animal Kingdom",
            "Biomolecules",
            "Human Reproduction",
            "Reproductive Health",
            "Human Health and Diseases",
            "Biotechnology: Principles & Processes",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-03-14",
        "name": "AITS-6",
        "type": "Part Test",
        "physics": [
            "Electrostatic Potential and Capacitance",
            "Current Electricity",
        ],
        "chemistry": [
            "Organic Chemistry - General Organic Chemistry",
            "Hydrocarbon",
            "Haloalkanes and Haloarenes",
        ],
        "botany": ["Molecular Basis of Inheritance"],
        "zoology": [
            "Reproductive Health",
            "Biomolecules",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-03-17",
        "name": "NEET-10",
        "type": "Full Test",
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-03-21",
        "name": "AITS-7",
        "type": "Part Test",
        "physics": [
            "Moving Charges and Magnetism",
            "Magnetism and Matter",
            "Electromagnetic Induction",
        ],
        "chemistry": [
            "Alcohols, Phenols and Ethers",
            "Aldehydes, Ketones and Carboxylic Acids",
            "Amines",
        ],
        "botany": ["Bio-molecules"],
        "zoology": [
            "Principles of Inheritance and Variation",
            "Human Health and Disease",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-03-24",
        "name": "NEET-11",
        "type": "Full Test",
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-03-28",
        "name": "AITS-8",
        "type": "Part Test",
        "physics": [
            "Alternating Current",
            "Electromagnetic Waves",
            "Ray Optics and Optical Instruments",
            "Wave Optics",
        ],
        "chemistry": [
            "Purification and Analysis of Organic Compound",
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
        ],
        "botany": [
            "Respiration in Plants",
            "Photosynthesis in Higher Plants",
            "Plant Growth and Development",
        ],
        "zoology": ["Evolution"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-04-04",
        "name": "AITS-9",
        "type": "Full Test",
        "physics": [
            "Dual Nature of Radiation and Matter",
            "Atoms",
            "Nuclei",
            "Semiconductor Electronics - Materials, Devices and Simple Circuits",
        ],
        "chemistry": [
            "Coordination Compounds",
            "The p-Block Elements",
            "The d- and f- block Elements",
            "Salt Analysis",
        ],
        "botany": [
            "Organisms and Population",
            "Ecosystem",
            "Biodiversity and Conservation",
        ],
        "zoology": [
            "Biotechnology - Principles and Processes",
            "Biotechnology and its Applications",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-04-11",
        "name": "AITS-10",
        "type": "Full Test",
        "physics": ["Full Syllabus * As per NTA"],
        "chemistry": ["Full Syllabus * As per NTA"],
        "botany": ["Full Syllabus * As per NTA"],
        "zoology": ["Full Syllabus * As per NTA"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-04-18",
        "name": "AITS-11",
        "type": "Full Test",
        "physics": ["Full Syllabus * As per NTA"],
        "chemistry": ["Full Syllabus * As per NTA"],
        "botany": ["Full Syllabus * As per NTA"],
        "zoology": ["Full Syllabus * As per NTA"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-04-21",
        "name": "AITS-12",
        "type": "Full Test",
        "physics": ["Full Syllabus * As per NTA"],
        "chemistry": ["Full Syllabus * As per NTA"],
        "botany": ["Full Syllabus * As per NTA"],
        "zoology": ["Full Syllabus * As per NTA"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-04-25",
        "name": "AITS-13",
        "type": "Full Test",
        "physics": ["Full Syllabus * As per NTA"],
        "chemistry": ["Full Syllabus * As per NTA"],
        "botany": ["Full Syllabus * As per NTA"],
        "zoology": ["Full Syllabus * As per NTA"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    {
        "date": "2027-04-28",
        "name": "AITS-14",
        "type": "Full Test",
        "physics": ["Full Syllabus * As per NTA"],
        "chemistry": ["Full Syllabus * As per NTA"],
        "botany": ["Full Syllabus * As per NTA"],
        "zoology": ["Full Syllabus * As per NTA"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
]

def _format_subject(title, chapters):
    lines = [f"{title}"]
    for chapter in chapters:
        lines.append(f"• {chapter}")
    return "\n".join(lines)



def get_effective_yakeen2_tests():
    """Return Yakeen 2.0 tests from DM-uploaded PDF if present, else built-in YAKEEN_TESTS."""
    try:
        from app.handlers import batch_test_planners as btp
        store = btp.load_uploaded_syllabi_store().get("batches") or {}
        ent = store.get("yakeen2")
        if isinstance(ent, dict) and ent.get("tests"):
            parsed_rows = []
            for t in ent.get("tests") or []:
                td = btp._parse_any_date(str(t.get("test_date") or t.get("date") or ""))
                if td is None:
                    continue
                secs = btp._reclassify_sections_if_needed(t.get("sections") or [])
                smap = {"PHYSICS": [], "CHEMISTRY": [], "BOTANY": [], "ZOOLOGY": []}
                for s in secs:
                    if len(s) >= 2 and str(s[0]).upper() in smap:
                        smap[str(s[0]).upper()] = list(s[1])
                if not any(smap.values()):
                    continue
                parsed_rows.append({
                    "date": td.isoformat(),
                    "name": str(t.get("test_name") or t.get("name") or "NEET Test"),
                    "type": str(t.get("type") or "Part Test"),
                    "physics": smap["PHYSICS"] or ["Check Planner"],
                    "chemistry": smap["CHEMISTRY"] or ["Check Planner"],
                    "botany": smap["BOTANY"] or ["Check Planner"],
                    "zoology": smap["ZOOLOGY"] or ["Check Planner"],
                })
            if parsed_rows:
                parsed_rows.sort(key=lambda r: r["date"])
                return parsed_rows
    except Exception:
        pass
    return YAKEEN_TESTS


def get_upcoming_yakeen_message():
    """Return (message, test_date) for the nearest upcoming Yakeen test."""
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    upcoming = []
    for test in get_effective_yakeen2_tests():
        test_date = date.fromisoformat(test["date"])
        if test_date >= today:
            upcoming.append((test_date, test))

    if not upcoming:
        return None, None

    test_date, test = min(upcoming, key=lambda item: item[0])
    days_left = (test_date - today).days

    if days_left == 0:
        countdown = "Today"
    elif days_left == 1:
        countdown = "1 day left"
    else:
        countdown = f"{days_left} days left"

    physics = "\n┊\n".join(f"┊ ◈ {x}" for x in test["physics"])
    chemistry = "\n┊\n".join(f"┊ ◈ {x}" for x in test["chemistry"])
    botany = "\n┊\n".join(f"┊ ◈ {x}" for x in test["botany"])
    zoology = "\n┊\n".join(f"┊ ◈ {x}" for x in test["zoology"])

    message = (
        ""
        f"◆ {test['name']}\n"
        "◇ YAKEEN NEET 2.0\n"
        f"◈ {test_date.strftime('%A, %d %B %Y')}\n"
        f"◷ {countdown}\n\n"
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        "     ✦ TEST SYLLABUS ✦\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
        "⚡ PHYSICS\n"
        "┊\n"
        f"{physics}\n\n"
        "🧪 CHEMISTRY\n"
        "┊\n"
        f"{chemistry}\n\n"
        "🌿 BOTANY\n"
        "┊\n"
        f"{botany}\n\n"
        "🫀 ZOOLOGY\n"
        "┊\n"
        f"{zoology}\n\n"
        "╭────────────────────╮\n"
        "  ✦ KEEP GOING, KEEP GROWING. ✦\n"
        "╰────────────────────╯\n\n"
        "💫 Every chapter mastered today is one step closer\n"
        "to the rank you dream of.\n\n"
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"

        "╰━━━━━━━━━━━━━━━━━━━━╯"
    )

    return message, test_date


async def yakeen_command(update, context):
    """Show interactive HD Test Series Studio Card for Yakeen 2.0 / 3.0 / 4.0 / Abhiyaan 700+ / RTS."""
    try:
        import asyncio as _yk_aio
        from app.services.yakeen_owner_alert import send_yakeen_owner_alert
        _yk_aio.create_task(send_yakeen_owner_alert(update, context, 'yakeen'))
    except Exception:
        pass
    from app.handlers.yakeen_rts_studio import send_yakeen_rts_studio_card
    await send_yakeen_rts_studio_card(update, context, batch_key="yakeen2")


OWNER_ID = 8949872235
OWNER_IDS = _elisha_get_owner_ids()


async def yakeen_announcement_command(update, context):
    """Toggle daily Yakeen announcements for the current Forum Topic."""

    message = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if not message or not user or not chat:
        return

    if (not _elisha_is_owner(user.id)):
        return

    if chat.type == "private":
        from app.handlers.yakeen_announcement_pro import open_yakeen_pro_panel_reply
        await open_yakeen_pro_panel_reply(update, context)
        return
    if chat.type not in {"group", "supergroup", "private"}:
        await message.reply_text(
            "🙂‍↔️ Use /yakeenannouncement inside a Forum Topic or in my DM."
        )
        return

    thread_id = message.message_thread_id

    if thread_id is None:
        await message.reply_text(
            "🙂‍↔️ Please use /yakeenannouncement inside a Forum Topic."
        )
        return

    from app.db.session import SessionLocal
    from app.services.group_service import GroupService

    async with SessionLocal() as session:
        service = GroupService(session)

        group = await service.register_group(
            group_id=chat.id,
            title=chat.title or "Telegram Group",
            chat_type=chat.type,
        )

        same_topic = group.yakeen_announcement_thread_id == thread_id

        if same_topic and group.yakeen_announcement_enabled:
            group.yakeen_announcement_enabled = False
            status = "🔴 <b>Yakeen Announcement OFF</b>"
            detail = "Daily announcements are disabled for this topic."
        else:
            group.yakeen_announcement_thread_id = thread_id
            group.yakeen_announcement_enabled = True
            group.yakeen_announcement_message_id = None
            status = "🟢 <b>Yakeen Announcement ON</b>"
            detail = "Daily announcement will be sent at <b>8:00 AM IST</b>."

        await session.commit()

    await message.reply_text(
        f"{status}\n\n"
        f"📚 Group: {chat.title}\n"
        f"🧵 Topic ID: {thread_id}\n\n"
        f"{detail}",
        parse_mode="HTML",
    )



async def _yakeen5_api_pause():
    # Telegram flood-control protection.
    # Keep the 5-cycle behavior, but avoid bursting delete/send/pin requests.
    await asyncio.sleep(1.5)


async def yakeen5_command(update, context):
    """Refresh the configured Yakeen + NRTS announcements five times."""
    import asyncio
    from sqlalchemy import select
    from app.db.session import SessionLocal
    from app.models.group import Group

    user = update.effective_user
    chat = update.effective_chat
    message = update.effective_message

    if not user or (not _elisha_is_owner(user.id)):
        return

    if not chat or chat.type not in ("group", "supergroup", "private"):
        await message.reply_text(
            "Use this command inside the configured Yakeen topic."
        )
        return

    thread_id = getattr(message, "message_thread_id", None)
    if not thread_id:
        await message.reply_text(
            "⛔ Run /yakeen5 inside the configured Yakeen Forum Topic."
        )
        return

    # Verify configured announcement topic and load BOTH old message IDs.
    async with SessionLocal() as session:
        result = await session.execute(
            select(Group).where(Group.id == chat.id)
        )
        group = result.scalar_one_or_none()

        if (
            not group
            or not group.yakeen_announcement_enabled
            or group.yakeen_announcement_thread_id != thread_id
        ):
            await message.reply_text(
                "⛔ This topic is not the enabled Yakeen announcement topic."
            )
            return

        old_id = group.yakeen_announcement_message_id
        old_nrts_id = group.yakeen_announcement_nrts_message_id

    yakeen_message, _ = get_upcoming_yakeen_message()
    nrts_message, _ = get_upcoming_nrts_message()

    if not yakeen_message and not nrts_message:
        await message.reply_text(
            "⚠️ No Yakeen/NRTS announcement content is available."
        )
        return

    async def save_message_ids(yakeen_id, nrts_id):
        async with SessionLocal() as session:
            result = await session.execute(
                select(Group).where(Group.id == chat.id)
            )
            db_group = result.scalar_one_or_none()

            if db_group is None:
                raise RuntimeError("Group record no longer exists.")

            db_group.yakeen_announcement_message_id = yakeen_id
            db_group.yakeen_announcement_nrts_message_id = nrts_id

            await session.commit()

    await message.reply_text(
        "🔄 Starting 5 sequential announcement cycles..."
    )

    for cycle in range(1, 6):

        # --------------------------------------------------------
        # Remove previous Yakeen text.
        # --------------------------------------------------------

        if old_id:
            try:
                await context.bot.unpin_chat_message(
                    chat_id=chat.id,
                    message_id=old_id,
                )
            except Exception:
                pass

            try:
                await context.bot.delete_message(
                    chat_id=chat.id,
                    message_id=old_id,
                )
            except Exception as exc:
                # An old Telegram message may already be deleted.
                # That stale DB ID must not stop /yakeen5.
                exc_text = str(exc).lower()

                if (
                    "message to delete not found" in exc_text
                    or "message not found" in exc_text
                    or "message_id_invalid" in exc_text
                ):
                    print(
                        f"ℹ️ Old Yakeen message already gone; "
                        f"ignoring stale message_id={old_id}"
                    )
                else:
                    await message.reply_text(
                        f"⚠️ Cycle {cycle}/5 stopped: old Yakeen "
                        f"announcement could not be deleted "
                        f"({type(exc).__name__})."
                    )
                    return

        # --------------------------------------------------------
        # Remove previous NRTS text.
        # --------------------------------------------------------

        if old_nrts_id:
            try:
                await context.bot.unpin_chat_message(
                    chat_id=chat.id,
                    message_id=old_nrts_id,
                )
            except Exception:
                pass

            try:
                await context.bot.delete_message(
                    chat_id=chat.id,
                    message_id=old_nrts_id,
                )
            except Exception as exc:
                # An old Telegram message may already be deleted.
                # That stale DB ID must not stop /yakeen5.
                exc_text = str(exc).lower()

                if (
                    "message to delete not found" in exc_text
                    or "message not found" in exc_text
                    or "message_id_invalid" in exc_text
                ):
                    print(
                        f"ℹ️ Old NRTS message already gone; "
                        f"ignoring stale message_id={old_nrts_id}"
                    )
                else:
                    await message.reply_text(
                        f"⚠️ Cycle {cycle}/5 stopped: old NRTS "
                        f"announcement could not be deleted "
                        f"({type(exc).__name__})."
                    )
                    return

        # --------------------------------------------------------
        # Clear both IDs before sending the new pair.
        # --------------------------------------------------------

        try:
            await save_message_ids(None, None)
        except Exception as exc:
            await message.reply_text(
                f"⚠️ Cycle {cycle}/5 stopped while updating "
                f"the database ({type(exc).__name__})."
            )
            return

        new_yakeen = None
        new_nrts = None

        # --------------------------------------------------------
        # Send Yakeen text FIRST.
        # --------------------------------------------------------

        from telegram import InlineKeyboardButton, InlineKeyboardMarkup

        yakeen_reply_markup = InlineKeyboardMarkup(
            [[
                InlineKeyboardButton(
                    "『 ✦ UPCOMING YAKEEN TEST ✦ 』",
                    callback_data="elisha_inert_yakeen",
                    style="danger",
                )
            ]]
        )

        nrts_reply_markup = InlineKeyboardMarkup(
            [[
                InlineKeyboardButton(
                    "『 ✦ UPCOMING NRTS TEST ✦ 』",
                    callback_data="elisha_inert_nrts",
                    style="danger",
                )
            ]]
        )

        try:
            if yakeen_message:
                new_yakeen = await context.bot.send_message(
                    chat_id=chat.id,
                    message_thread_id=thread_id,
                    text=yakeen_message,
                    parse_mode="HTML",
                    reply_markup=yakeen_reply_markup,
                )
        except Exception as exc:
            await message.reply_text(
                f"⚠️ Cycle {cycle}/5 stopped while sending "
                f"Yakeen ({type(exc).__name__})."
            )
            return

        # --------------------------------------------------------
        # Send NRTS text SECOND.
        # --------------------------------------------------------

        try:
            if nrts_message:
                new_nrts = await context.bot.send_message(
                    chat_id=chat.id,
                    message_thread_id=thread_id,
                    text=nrts_message,
                    parse_mode="HTML",
                    reply_markup=nrts_reply_markup,
                )
        except Exception as exc:
            # Keep track of Yakeen if it was successfully sent.
            try:
                await save_message_ids(
                    new_yakeen.message_id if new_yakeen else None,
                    None,
                )
            except Exception:
                pass

            await message.reply_text(
                f"⚠️ Cycle {cycle}/5 stopped while sending "
                f"NRTS ({type(exc).__name__})."
            )
            return

        # --------------------------------------------------------
        # Save BOTH IDs immediately.
        # --------------------------------------------------------

        yakeen_id = new_yakeen.message_id if new_yakeen else None
        nrts_id = new_nrts.message_id if new_nrts else None

        try:
            await save_message_ids(yakeen_id, nrts_id)
        except Exception as exc:
            await message.reply_text(
                f"⚠️ Cycle {cycle}/5: images were sent, but "
                f"their IDs could not be saved "
                f"({type(exc).__name__})."
            )
            return

        old_id = yakeen_id
        old_nrts_id = nrts_id

        print(
            f"📚 /yakeen5 cycle {cycle}/5 completed "
            f"for chat={chat.id} | "
            f"Yakeen={yakeen_id} | "
            f"NRTS={nrts_id}"
        )

        if cycle < 5:
            # Give Telegram a proper cooldown before the next full cycle.
            await asyncio.sleep(20)

    await message.reply_text(
        "✅ All 5 Yakeen + NRTS announcement cycles "
        "completed successfully."
    )


# ==================== NRTS / RTS PLANNER ====================

NRTS_TESTS = [
    {"date": "2026-07-26", "name": "Dropper NRTS 01 - 2027", "type": "Real Test"},
    {"date": "2026-08-16", "name": "Dropper NRTS 02 - 2027", "type": "Real Test"},
    {"date": "2026-09-06", "name": "Dropper NRTS 03 - 2027", "type": "Real Test"},
    {"date": "2026-09-20", "name": "Dropper NRTS 04 - 2027", "type": "Real Test"},
    {"date": "2026-09-27", "name": "Dropper NRTS 05 - 2027", "type": "Real Test"},
    {"date": "2026-10-11", "name": "Dropper NRTS 06 - 2027", "type": "Real Test"},
    {"date": "2026-11-01", "name": "Dropper NRTS 07 - 2027", "type": "Real Test"},
    {"date": "2026-11-22", "name": "Dropper NRTS 08 - 2027", "type": "Real Test"},
    {"date": "2026-11-29", "name": "Dropper NRTS 09 - 2027", "type": "Real Test"},
    {"date": "2026-12-13", "name": "Dropper NRTS 10 - 2027", "type": "Real Test"},
    {"date": "2026-12-27", "name": "Dropper NRTS 11 - 2027", "type": "Real Test"},
    {"date": "2027-01-10", "name": "Dropper NRTS 12 - 2027", "type": "Real Test"},
    {"date": "2027-01-31", "name": "Dropper NRTS 13 - 2027", "type": "Real Test"},
    {"date": "2027-02-14", "name": "Dropper NRTS 14 - 2027", "type": "Real Test"},
    {"date": "2027-02-21", "name": "Dropper NRTS 15 - 2027", "type": "Real Test"},
    {"date": "2027-02-28", "name": "Dropper NRTS 16 - 2027", "type": "Real Test"},
    {"date": "2027-03-07", "name": "Dropper NRTS 17 - 2027", "type": "Real Test"},
    {"date": "2027-03-14", "name": "Dropper NRTS 18 - 2027", "type": "Real Test"},
    {"date": "2027-03-28", "name": "Dropper NRTS 19 - 2027", "type": "Real Test"},
    {"date": "2027-04-04", "name": "Dropper NRTS 20 - 2027", "type": "Real Test"},
    {"date": "2027-04-11", "name": "Dropper NRTS 21 - 2027", "type": "Real Test"},
]


NRTS_SYLLABUS = {
    "2026-09-20": {
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
            "Ionic Equilibrium",
            "Electrochemistry",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    "2026-09-27": {
        "physics": [
            "Motion in a plane",
            "Laws of motion",
        ],
        "chemistry": [
            "Ionic Equilibrium",
            "Electrochemistry",
            "Chemical Kinetics",
        ],
        "botany": [
            "Biological Classification",
            "Plant Kingdom",
        ],
        "zoology": [
            "Body Fluids and Circulation",
            "Excretory Products & their Elimination",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    "2026-10-11": {
        "physics": [
            "Laws of motion",
            "Work, energy and power",
        ],
        "chemistry": [
            "Chemical Kinetics",
            "Structure of Atom",
        ],
        "botany": [
            "Plant Kingdom",
            "Morphology of Flowering Plants",
        ],
        "zoology": [
            "Excretory Products & their Elimination",
            "Locomotion & Movement",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
    "2026-11-01": {
        "physics": [
            "Work, energy and power",
            "Centre of mass and System of Particles",
            "Rotational Motion",
        ],
        "chemistry": [
            "Structure of Atom",
            "Classification of Elements and Periodicity in Properties",
        ],
        "botany": [
            "Morphology of Flowering Plants",
            "Anatomy of Flowering Plants",
        ],
        "zoology": [
            "Locomotion & Movement",
            "Neural Control & Coordination",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
}




# NRTS01_03_COMPLETE_MAPPING
NRTS_SYLLABUS.update({
    "2026-07-26": {
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
        ],
        "botany": [
            "Cell - The Unit of Life",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Animal Tissues",
            "Epithelium Tissue",
            "Cell Junctions",
            "Connective Tissue",
            "Muscular Tissue",
            "Nervous Tissue",
            "Frog",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2026-08-16": {
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2026-09-06": {
        "physics": [
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
        ],
        "chemistry": [
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
        ],
        "botany": [
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
        ],
        "zoology": [
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
})


# NRTS08_21_COMPLETE_MAPPING

NRTS_SYLLABUS.update({
    "2026-11-22": {
        "physics": [
            "Basic Maths & Calculus (Mathematical Tools)",
            "Vectors",
            "Units and Measurements",
            "Motion in a straight line",
            "Motion in a plane",
            "Laws of motion",
            "Work, energy and power",
            "Centre of mass and System of Particles",
            "Rotational Motion",
            "Gravitation",
            "Mechanical Properties of Solids",
        ],
        "chemistry": [
            "Some Basic Concept of Chemistry",
            "Redox Reaction",
            "Solutions",
            "Thermodynamics & Thermochemistry",
            "Chemical Equilibrium",
            "Ionic Equilibrium",
            "Electrochemistry",
            "Chemical Kinetics",
            "Structure of Atom",
            "Classification of Elements and Periodicity in Properties",
            "Chemical Bonding and Molecular Structure",
        ],
        "botany": [
            "Cell - The Unit of Life",
            "Cell Cycle and Cell Division",
            "The Living World",
            "Biological Classification",
            "Plant Kingdom",
            "Morphology of Flowering Plants",
            "Anatomy of Flowering Plants",
            "Respiration in Plants",
        ],
        "zoology": [
            "Structural Organization in Animals",
            "Breathing and Exchange of Gases",
            "Body Fluids and Circulation",
            "Excretory Products & their Elimination",
            "Locomotion & Movement",
            "Neural Control & Coordination",
            "Chemical Coordination & Integration",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2026-11-29": {
        "physics": [
            "Gravitation",
            "Mechanical Properties of Solids",
            "Mechanical Properties of Fluids",
        ],
        "chemistry": [
            "Chemical Bonding and Molecular Structure",
            "Organic Chemistry: Some Basic Principles and Techniques (IUPAC Naming)",
        ],
        "botany": [
            "Respiration in Plants",
            "Photosynthesis in Higher Plants",
        ],
        "zoology": [
            "Chemical Coordination & Integration",
            "Animal Kingdom",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2026-12-13": {
        "physics": [
            "Mechanical Properties of Fluids",
            "Thermal Properties of Matter",
            "Kinetic Theory",
            "Thermodynamics",
        ],
        "chemistry": [
            "Organic Chemistry: Some Basic Principles and Techniques (IUPAC Naming)",
            "Organic Chemistry: Some Basic Principles and Techniques (Isomerism)",
        ],
        "botany": [
            "Photosynthesis in Higher Plants",
            "Plant Growth and Development",
        ],
        "zoology": [
            "Animal Kingdom",
            "Biomolecules",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2026-12-27": {
        "physics": [
            "Thermal Properties of Matter",
            "Kinetic Theory",
            "Thermodynamics",
            "Oscillations",
            "Waves",
        ],
        "chemistry": [
            "Organic Chemistry: Some Basic Principles and Techniques (Isomerism)",
            "Organic Chemistry: Some Basic Principles and Techniques (GOC)",
        ],
        "botany": [
            "Plant Growth and Development",
            "Sexual Reproduction in Flowering Plants",
        ],
        "zoology": [
            "Biomolecules",
            "Human Reproduction",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-01-10": {
        "physics": ["11th Full Syllabus"],
        "chemistry": ["11th Full Syllabus"],
        "botany": ["11th Full Syllabus"],
        "zoology": ["11th Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-01-31": {
        "physics": [
            "Electric Charges and Fields",
            "Electrostatic Potential and Capacitance",
            "Current Electricity",
        ],
        "chemistry": [
            "Hydrocarbons",
            "Haloalkanes and Haloarenes",
            "Alcohols, Ethers and Phenols",
        ],
        "botany": [
            "Molecular Basis of Inheritance",
        ],
        "zoology": [
            "Human Reproduction",
            "Reproductive Health",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-02-14": {
        "physics": [
            "Electric Charges and Fields",
            "Electrostatic Potential and Capacitance",
            "Current Electricity",
            "Moving Charges and Magnetism",
            "Magnetism and Matter",
            "Electromagnetic Induction",
            "Alternating Current",
        ],
        "chemistry": [
            "Hydrocarbons",
            "Haloalkanes and Haloarenes",
            "Alcohols, Ethers and Phenols",
            "Aldehydes, Ketones and Carboxylic Acids",
            "Amines",
            "Biomolecules",
            "Purification",
            "Qualitative and Quantitative Analysis",
        ],
        "botany": [
            "Molecular Basis of Inheritance",
            "Principles of Inheritance and Variation",
        ],
        "zoology": [
            "Reproductive Health",
            "Human Health and Diseases",
        ],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-02-21": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-02-28": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-03-07": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-03-14": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-03-28": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-04-04": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },

    "2027-04-11": {
        "physics": ["Full Syllabus"],
        "chemistry": ["Full Syllabus"],
        "botany": ["Full Syllabus"],
        "zoology": ["Full Syllabus"],
        "mathematics": ["Sets", "Relations and Functions", "Linear Inequalities", "Complex Numbers", "Quadratic Equations", "Permutations and Combinations", "Binomial Theorem", "Sequence and Series", "Matrices", "Determinants", "Trigonometric Functions", "Inverse Trigonometric Functions", "Straight Lines", "Circles", "Parabola", "Ellipse", "Hyperbola", "Limits", "Continuity and Differentiability", "Applications of Derivatives", "Indefinite Integrals", "Definite Integrals", "Area Under Curves", "Differential Equations", "Vector Algebra", "Three Dimensional Geometry", "Statistics", "Probability"],
    },
})

def get_nrts_syllabus(test_date):
    """Return syllabus for the selected NRTS test date."""
    return NRTS_SYLLABUS.get(test_date.isoformat())


def format_nrts_syllabus(syllabus):
    """Format syllabus into Telegram HTML."""
    if not syllabus:
        return (
            "⚠️ <b>Syllabus</b>\n"
            "Syllabus for this test is not configured yet."
        )

    sections = [
        ("⚛️", "Physics", syllabus.get("physics", [])),
        ("🧪", "Chemistry", syllabus.get("chemistry", [])),
        ("🌿", "Botany", syllabus.get("botany", [])),
        ("🦎", "Zoology", syllabus.get("zoology", [])),
    ]

    parts = ["📚 <b>Syllabus</b>\n"]

    for emoji, name, chapters in sections:
        parts.append(f"{emoji} <b>{name}</b>")
        parts.extend(f"• {chapter}" for chapter in chapters)
        parts.append("")

    return "\n".join(parts)


def get_upcoming_nrts_message():
    """Return the nearest upcoming NRTS test in the premium Elisha text format."""
    now = datetime.now(ZoneInfo("Asia/Kolkata")).date()

    upcoming = [
        (datetime.strptime(item["date"], "%Y-%m-%d").date(), item)
        for item in NRTS_TESTS
        if datetime.strptime(item["date"], "%Y-%m-%d").date() >= now
    ]

    if not upcoming:
        return None, None

    test_date, test = min(upcoming, key=lambda x: x[0])
    days_left = (test_date - now).days

    if days_left == 0:
        countdown = "TEST TODAY"
    elif days_left == 1:
        countdown = "1 day left"
    else:
        countdown = f"{days_left} days left"

    syllabus = get_nrts_syllabus(test_date)

    lines = [
        "",
        f"◆ {test.get('name', 'NRTS')}",
        "◇ PW DROPPER NRTS • 2027",
        f"◈ {test_date.strftime('%A, %d %B %Y')}",
        f"◷ {countdown}",
        "",
        "╭━━━━━━━━━━━━━━━━━━━━╮",
        "    ✦ TEST SYLLABUS ✦",
        "╰━━━━━━━━━━━━━━━━━━━━╯",
        "",
    ]

    sections = [
        ("⚡", "PHYSICS", syllabus.get("physics", [])),
        ("🧪", "CHEMISTRY", syllabus.get("chemistry", [])),
        ("🌿", "BOTANY", syllabus.get("botany", [])),
        ("🫀", "ZOOLOGY", syllabus.get("zoology", [])),
    ]

    for emoji, subject, chapters in sections:
        lines.append(f"{emoji} {subject}")
        lines.append("┊")
        for chapter in chapters:
            lines.append(f"┊ ◈ {chapter}")
            lines.append("┊")
        lines.append("")

    lines.extend([
        "╭────────────────────╮",
        "  ✦ KEEP GOING, KEEP GROWING. ✦",
        "╰────────────────────╯",
        "",
        "💫 Every chapter mastered today is one step closer",
        "to the rank you dream of.",
        "",
        "╭━━━━━━━━━━━━━━━━━━━━╮",

        "╰━━━━━━━━━━━━━━━━━━━━╯",
    ])

    return "\n".join(lines), test_date

async def rts_command(update, context):
    """Show interactive HD Test Series Studio Card starting on RTS (NRTS)."""
    from app.handlers.yakeen_rts_studio import send_yakeen_rts_studio_card
    await send_yakeen_rts_studio_card(update, context, batch_key="rts")


# ==================== END NRTS / RTS PLANNER ====================

