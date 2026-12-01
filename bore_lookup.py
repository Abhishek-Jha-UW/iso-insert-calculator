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
ISO6987_ESTIMATE_FAMILIES = frozenset(ISO6987["estimate_families"])
ISO6987_IC_BORES = {float(ic): bore for ic, bore in ISO6987["bore_by_ic_mm"].items()}
ISO6987_ROUND_BORES = {float(diameter): bore for diameter, bore in ISO6987["round_bore_by_diameter_mm"].items()}
IC_BORE_RATIO = 0.44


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
    if decoded["configuration_code"] in NO_HOLE | {"X"}:
        return None, None, None, None
    if decoded["standard_mode"] != "ISO metric":
        return estimate_bore_from_ic(decoded)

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
    rough_bore = estimate_iso6987_bore(decoded)
    if rough_bore is not None:
        return (
            rough_bore, "ISO 6987-based bore estimate", ISO6987["url"],
            "Table 1 bore estimated from nominal size and mounting style. "
            "Tolerance class and extra suffixes are ignored for this deduction.",
        )
    if allow_catalog:
        references = [entry for entry in DATA["catalog"] if exact_designation in entry["designations"]]
        if not references:
            references = [entry for entry in DATA["catalog"] if base in entry["designations"]]
        if len({entry["diameter"] for entry in references}) == 1:
            entry = references[0]
            return entry["diameter"], f'Estimate · {entry["source"]}', entry["url"], None
    return estimate_bore_from_ic(decoded)


def estimate_bore_from_ic(decoded):
    """Use a fixed IC ratio when the modeled blank can contain the bore."""
    ic = decoded["ic_mm"]
    thickness = decoded["thickness_mm"]
    clearance = decoded["clearance_deg"]
    if ic is None or thickness is None or clearance is None:
        return None, None, None, None
    bore = IC_BORE_RATIO * ic
    bottom_ic = ic - 2 * thickness * tan(radians(clearance))
    if not 0 < bore < bottom_ic:
        return (
            None, None, None,
            "The IC-based bore would not fit the modeled blank. Enter a measured bore.",
        )
    return (
        bore, "IC-based bore estimate", None,
        "Bore assumed to be 44% of the nominal inscribed-circle diameter for rough weight.",
    )


def estimate_iso6987_bore(decoded):
    """Use a discrete Table 1 size for compatible rough estimates."""
    family = decoded["shape_code"] + decoded["clearance_code"]
    ic = decoded["ic_mm"]
    if (
        family not in ISO6987_ESTIMATE_FAMILIES or decoded["configuration_code"] not in {"T", "W"}
        or ic is None or decoded["thickness_mm"] is None
    ):
        return None
    if decoded["shape_code"] == "R":
        # Round Table 1 uses nominal metric diameters, distinct from non-round IC groups.
        return ISO6987_ROUND_BORES.get(ic)
    return next(
        (bore for nominal, bore in ISO6987_IC_BORES.items()
         if isclose(nominal, ic, rel_tol=0, abs_tol=0.01)),
        None,
    )
