"""Decode the primary ISO/ANSI fields using the versioned rule tables."""

import json
import re
from collections import defaultdict
from itertools import product
from pathlib import Path

RULES = json.loads(
    (Path(__file__).parent / "rules" / "iso_insert_tables.json").read_text(encoding="utf-8")
)
MODES = ("Auto", "ISO metric", "ANSI inch")
THICKNESS = {row["iso"]: row["mm"] for row in RULES["thickness"]}
ANSI_SIZES = {row["ansi"]: row["inch"] * 25.4 for row in RULES["sizes"]}
ANSI_THICKNESS = {row["ansi"]: row["mm"] for row in RULES["thickness"]}
ANSI_RADII = {row["ansi"]: row["mm"] for row in RULES["radius"]}
ANSI_DESIGNATIONS = defaultdict(list)
for size, thickness, radius in product(ANSI_SIZES, ANSI_THICKNESS, ANSI_RADII):
    candidate = (size, thickness, radius, ANSI_SIZES[size],
                 ANSI_THICKNESS[thickness], ANSI_RADII[radius])
    ANSI_DESIGNATIONS[(size, thickness, radius)].append(candidate)
    ANSI_DESIGNATIONS[(size + thickness + radius,)].append(candidate)


def metric_candidates(shape, digits, round_m0):
    pattern = r"(\d{2}|L3)(\d{2}|T[13])(\d{2})?"
    match = re.fullmatch(pattern, digits)
    if not match:
        return []
    size, thickness, radius = match.groups()
    if (radius is None and shape != "R") or thickness not in THICKNESS:
        return []
    if round_m0:
        ic = RULES["round_m0"].get(size)
        if ic is None:
            return []
    else:
        ic = next(
            (row["mm"] for row in RULES["sizes"] if row["iso"].get(shape) == size),
            None,
        )
    return [(size, thickness, radius, ic, THICKNESS[thickness],
             int(radius) / 10 if radius is not None else None)]


def tolerances(grade, shape, ic):
    d, m, s = RULES["tolerances"][grade]
    if grade == "M":
        for group, bounds, table_d, table_m in RULES["m_tolerances"]:
            applicable = group == shape or (group == "All other shapes" and shape not in "DV")
            if applicable and (not bounds or (ic is not None and bounds[0] <= ic <= bounds[-1])):
                d, m = table_d, table_m
                break
    return d, m, s


def decode(part_number, mode="Auto"):
    if mode not in MODES:
        raise ValueError("Select a valid designation mode.")
    if len(part_number) > 120:
        raise ValueError("Part number exceeds 120 characters.")
    match = re.fullmatch(r"([A-Z]{4})\s*([A-Z0-9. ]+?)(?:\s*(-[A-Z0-9][A-Z0-9 ./-]*))?",
                         part_number.strip().upper())
    if not match:
        raise ValueError("Expected four design letters followed by dimension symbols.")
    design, dimensions, suffix = match.groups()
    shape, clearance, grade, configuration = design
    for code, table in zip(design, ("shapes", "clearance", "tolerances", "configuration")):
        if code not in RULES[table]:
            raise ValueError(f"Unsupported {table} code {code}.")
    tokens = dimensions.split()
    round_m0 = shape == "R" and suffix == "-M0"
    if suffix == "-M0" and shape != "R":
        raise ValueError("The -M0 size rule applies to round inserts.")
    candidates = []
    if mode != "ANSI inch":
        candidates.extend(("ISO metric", row) for row in metric_candidates(
            shape, "".join(tokens), round_m0
        ))
    if mode != "ISO metric" and not round_m0:
        candidates.extend(("ANSI inch", row) for row in ANSI_DESIGNATIONS.get(tuple(tokens), ()))
    if not candidates:
        raise ValueError("Dimension symbols do not match the selected mode or rule tables.")
    if len(candidates) > 1:
        raise ValueError("Ambiguous designation. Choose ISO or ANSI, or separate ANSI tokens with spaces.")
    standard, (size, thickness, radius, ic, thickness_mm, radius_mm) = candidates[0]
    d, m, s = tolerances(grade, shape, ic)
    fixing, chipbreakers = RULES["configuration"][configuration]
    warnings = []
    if ic is None:
        warnings.append("No matching size lookup in the supplied rules.")
    if suffix and not round_m0:
        warnings.append("Manufacturer suffix retained without interpreting its geometry.")
    if grade == "M" and d is None:
        warnings.append("No matching M-class size tolerance in the supplied rules.")
    angle = RULES["clearance"][clearance]
    return {
        "standard_mode": standard, "shape_code": shape, **RULES["shapes"][shape],
        "clearance_code": clearance, "clearance_deg": angle,
        "positive_negative": "Special" if angle is None else ("Negative" if angle == 0 else "Positive"),
        "tolerance_class": grade, "tol_d_mm": d, "tol_m_mm": m, "tol_s_mm": s,
        "configuration_code": configuration, "fixing_hole": fixing,
        "chipbreaker_faces": chipbreakers, "size_code": size, "ic_mm": ic,
        "ic_in": ic / 25.4 if ic is not None else None,
        "thickness_code": thickness, "thickness_mm": thickness_mm,
        "thickness_in": thickness_mm / 25.4, "radius_code": radius, "radius_mm": radius_mm,
        "radius_in": radius_mm / 25.4 if radius_mm is not None else None,
        "suffixes": suffix, "source_rule_version": RULES["version"], "warnings": warnings,
    }
