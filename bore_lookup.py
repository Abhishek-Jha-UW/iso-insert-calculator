"""Resolve documented or estimated cylindrical bores for weight calculations."""

import json
from math import isclose, radians, tan
from pathlib import Path

from mounting import NO_HOLE

RULES_DIR = Path(__file__).parent / "rules"
DATA = json.loads((RULES_DIR / "bore_diameters.json").read_text(encoding="utf-8"))
ISO6987 = json.loads((RULES_DIR / "iso6987_bore_lookup.json").read_text(encoding="utf-8"))
ISO_BORES = {
    designation: entry for entry in DATA["standards"] for designation in entry["designations"]
}
MANUFACTURERS = sorted({entry["manufacturer"] for entry in DATA["catalog"]})
ISO6987_IC_BORES = {float(ic): bore for ic, bore in ISO6987["bore_by_ic_mm"].items()}
ISO6987_ROUND_BORES = {float(diameter): bore for diameter, bore in ISO6987["round_bore_by_diameter_mm"].items()}
IC_BORE_RATIO = 0.44


def bore_basis(source, net_status):
    if not source:
        return "No fixing hole" if net_status == "No fixing hole" else "Unavailable"
    if source.startswith("ISO 6987:"):
        return "Verified ISO 6987 match"
    if source.startswith("ISO 6987-based"):
        return "Table size estimate"
    if source.startswith("Interpolated"):
        return "Interpolated estimate"
    if source.startswith("IC-based"):
        return "44% fallback estimate"
    if source == "User-entered":
        return "User-entered bore"
    return "Catalog estimate" if source.startswith("Estimate") else "Other documented bore"


def iso6987_bore(decoded):
    """Return a Table 1 bore only for a verified family and dimensional row."""
    if decoded["tolerance_class"] != "M" or decoded["configuration_code"] not in {"T", "W"}:
        return None
    design, dimensions = decoded["normalized_designation"].split()
    nominal_ic = ISO6987["verified_sizes"].get(design[:2], {}).get(dimensions)
    ic = decoded["ic_mm"]
    if nominal_ic is None or ic is None or decoded["thickness_mm"] is None:
        return None
    if not isclose(ic, nominal_ic, rel_tol=0, abs_tol=0.01):
        return None
    return {
        "diameter": ISO6987["bore_by_ic_mm"][f"{nominal_ic:.3f}"],
        "source": ISO6987["source"],
        "url": ISO6987["url"],
    }


def resolve_bore(decoded, measured, manufacturer=None, allow_catalog=False):
    if measured is not None:
        return measured, "User-entered", None, None
    if decoded["configuration_code"] in NO_HOLE:
        return None, None, None, None
    if decoded["configuration_code"] == "X" or decoded["standard_mode"] != "ISO metric":
        return estimate_bore_from_table(decoded) or estimate_bore_from_ic(decoded)

    base = decoded["normalized_designation"]
    suffix = decoded["suffixes"]
    has_modifier = bool(suffix and suffix != "-M0")
    exact_designation = f"{base} {suffix}" if has_modifier else base
    standard = (ISO_BORES.get(base) or iso6987_bore(decoded)) if not has_modifier else None
    exact = next(
        (entry for entry in DATA["catalog"] if entry["manufacturer"] == manufacturer
         and exact_designation in entry["designations"]),
        None,
    )
    if exact and standard and exact["diameter"] != standard["diameter"]:
        warning = f'Manufacturer bore differs from {standard["source"]} ({standard["diameter"]:g} mm).'
        return exact["diameter"], exact["source"], exact["url"], warning
    if standard or exact:
        entry = standard or exact
        return entry["diameter"], entry["source"], entry["url"], None
    table_estimate = estimate_bore_from_table(decoded)
    if table_estimate is not None:
        return table_estimate
    if allow_catalog:
        references = [entry for entry in DATA["catalog"] if exact_designation in entry["designations"]]
        if not references:
            references = [entry for entry in DATA["catalog"] if base in entry["designations"]]
        if len({entry["diameter"] for entry in references}) == 1:
            entry = references[0]
            return entry["diameter"], f'Estimate · {entry["source"]}', entry["url"], None
    return estimate_bore_from_ic(decoded)


def estimate_bore_from_table(decoded):
    bore = nominal_table_bore(decoded)
    if bore is None:
        return None
    if not bore_fits_blank(decoded, bore):
        return None, None, None, "The Table 1 bore would not fit the modeled blank. Enter a measured bore."
    special = decoded["configuration_code"] == "X"
    assumption = "Special configuration X: a cylindrical hole is assumed. " if special else ""
    return (
        bore, "ISO 6987-based bore estimate (X)" if special else "ISO 6987-based bore estimate",
        ISO6987["url"],
        assumption + "Table 1 diameter used as a nominal size reference for rough weight. Insert conformity is unverified.",
    )


def estimate_bore_from_ic(decoded):
    """Interpolate between nominal sizes, with a ratio outside the table."""
    ic = decoded["ic_mm"]
    thickness = decoded["thickness_mm"]
    clearance = decoded["clearance_deg"]
    if ic is None or thickness is None or clearance is None:
        return None, None, None, None
    bore = interpolate_bore(ic, bore_table(decoded))
    if bore is None:
        bore = IC_BORE_RATIO * ic
        source, url = "IC-based bore estimate", None
        detail = "Size outside the table; bore assumed to be 44% of nominal size."
    else:
        source, url = "Interpolated bore estimate", ISO6987["url"]
        detail = "Bore interpolated between adjacent ISO 6987 Table 1 sizes for rough weight."
    if not bore_fits_blank(decoded, bore):
        return (
            None, None, None,
            "The estimated bore would not fit the modeled blank. Enter a measured bore.",
        )
    special = decoded["configuration_code"] == "X"
    assumption = "Special configuration X: a cylindrical hole is assumed for rough weight. " if special else ""
    return (
        bore, f"{source} (X)" if special else source, url, assumption + detail,
    )


def interpolate_bore(ic, table):
    points = sorted(table.items())
    for (low_ic, low_bore), (high_ic, high_bore) in zip(points, points[1:]):
        if low_ic < ic < high_ic:
            fraction = (ic - low_ic) / (high_ic - low_ic)
            return low_bore + fraction * (high_bore - low_bore)
    return None


def bore_fits_blank(decoded, bore):
    ic, thickness, clearance = decoded["ic_mm"], decoded["thickness_mm"], decoded["clearance_deg"]
    if ic is None or thickness is None or clearance is None:
        return False
    return 0 < bore < ic - 2 * thickness * tan(radians(clearance))


def nominal_table_bore(decoded):
    ic = decoded["ic_mm"]
    if ic is None:
        return None
    return next(
        (bore for nominal, bore in bore_table(decoded).items()
         if isclose(nominal, ic, rel_tol=0, abs_tol=0.01)),
        None,
    )


def bore_table(decoded):
    # Round Table 1 uses nominal metric diameters, distinct from non-round IC groups.
    return ISO6987_ROUND_BORES if decoded["shape_code"] == "R" else ISO6987_IC_BORES
