"""Resolve documented cylindrical bore diameters for weight estimates."""

import json
from pathlib import Path

from mounting import NO_HOLE

DATA = json.loads(
    (Path(__file__).parent / "rules" / "bore_diameters.json").read_text(encoding="utf-8")
)
ISO_BORES = {
    designation: entry for entry in DATA["standards"] for designation in entry["designations"]
}
MANUFACTURERS = sorted({entry["manufacturer"] for entry in DATA["catalog"]})


def resolve_bore(decoded, measured, manufacturer=None, allow_catalog=False):
    if measured is not None:
        return measured, "User-entered", None, None
    if decoded["standard_mode"] != "ISO metric" or decoded["configuration_code"] in NO_HOLE | {"X"}:
        return None, None, None, None

    base = decoded["normalized_designation"]
    suffix = decoded["suffixes"]
    has_modifier = bool(suffix and suffix != "-M0")
    exact_designation = f"{base} {suffix}" if has_modifier else base
    standard = ISO_BORES.get(base) if not has_modifier else None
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
    if allow_catalog:
        references = [entry for entry in DATA["catalog"] if base in entry["designations"]]
        if len({entry["diameter"] for entry in references}) == 1:
            entry = references[0]
            return entry["diameter"], f'Estimate · {entry["source"]}', entry["url"], None
    return None, None, None, None
