"""Compute explicitly scoped geometric estimates in millimetres and grams."""

from math import isfinite, pi, radians, sin, tan

from mounting import COUNTERSINKS, NO_HOLE


def area_factor(shape, nose_angle):
    """Area divided by squared inradius for supported idealized outlines."""
    if shape == "R":
        return pi
    if shape == "W":
        # Idealized tangential hexagon with alternating 80° and 160° corners.
        return 3 * (tan(radians(50)) + tan(radians(10)))
    if shape in {"C", "D", "V", "E", "M"}:
        return 4 / sin(radians(nose_angle))
    sides = {"S": 4, "T": 3, "P": 5, "H": 6, "O": 8}.get(shape)
    return sides * tan(pi / sides) if sides else None


def estimate(decoded, density, hole_diameter=None, top_sink=(None, None), bottom_sink=(None, None)):
    if density is not None and (not isfinite(density) or density <= 0):
        raise ValueError("Density must be a positive, finite number.")
    if hole_diameter is not None and (not isfinite(hole_diameter) or hole_diameter <= 0):
        raise ValueError("Hole diameter must be a positive, finite number.")
    result = dict.fromkeys((
        "gross_volume_mm3", "gross_weight_g", "bore_only_volume_mm3",
        "net_volume_mm3", "net_weight_g", "mounting_deduction_mm3",
    ))
    result["density_g_cm3"] = density
    factor = area_factor(decoded["shape_code"], decoded["nose_angle_deg"])
    ic, height = decoded["ic_mm"], decoded["thickness_mm"]
    clearance = decoded["clearance_deg"]
    issues = [
        label for missing, label in (
            (ic is None, "Missing size lookup"),
            (height is None, "Missing thickness lookup"),
            (clearance is None, "Unknown clearance angle"),
            (factor is None, "Unsupported shape geometry"),
        ) if missing
    ]
    if issues:
        result["net_status"] = "Gross volume unavailable"
        result["geometry_issue"] = issues[0]
        result["geometry_notes"] = "Volume unavailable. " + ". ".join(issues) + "."
        return result

    top = ic / 2
    bottom = top - height * tan(radians(clearance))
    if bottom <= 0:
        result["net_status"] = "Gross volume unavailable"
        result["geometry_issue"] = "Invalid clearance taper"
        result["geometry_notes"] = "The idealized clearance taper leaves no valid bottom face."
        return result

    gross = factor * height * (top**2 + top * bottom + bottom**2) / 3
    notes = ["Idealized tapered body" if clearance else "Idealized straight-sided body"]
    if decoded["shape_code"] == "W":
        notes.append("trigon modeled as a six-sided tangential outline")
    if decoded["shape_code"] != "R" and decoded["radius_mm"] != 0:
        notes.append("corner rounding excluded")
    configuration = decoded["configuration_code"]
    result["gross_volume_mm3"] = gross
    result["gross_weight_g"] = gross / 1000 * density if density is not None else None
    deduction, bore, status = mounting_deduction(
        configuration, hole_diameter, top_sink, bottom_sink, top, bottom, height
    )
    result["net_status"] = status
    if bore is not None:
        result["bore_only_volume_mm3"] = gross - bore
    if deduction is not None:
        net = gross - deduction
        result.update(
            mounting_deduction_mm3=deduction, net_volume_mm3=net,
            net_weight_g=net / 1000 * density if density is not None else None,
        )
    if decoded["chipbreaker_faces"] in {"One face", "Both faces"}:
        notes.append("chipbreaker deductions excluded")
    if configuration == "X":
        notes.append("special configuration features excluded")
    if decoded["suffixes"] and decoded["suffixes"] != "-M0":
        notes.append("manufacturer-specific features excluded")

    result["geometry_notes"] = "; ".join(notes)
    return result


def mounting_deduction(code, bore_diameter, top_sink, bottom_sink, top, bottom, height):
    faces, _ = COUNTERSINKS.get(code, (0, ""))
    supplied = (top_sink, bottom_sink)
    if code in NO_HOLE:
        if bore_diameter is not None or any(value is not None for pair in supplied for value in pair):
            raise ValueError("Mounting dimensions require a standard fixing-hole configuration.")
        return 0.0, None, "No fixing hole"
    if any(value is not None for pair in supplied[faces:] for value in pair):
        raise ValueError("Countersink measurements do not match the coded number of faces.")
    if bore_diameter is None:
        return None, None, "Special configuration" if code == "X" else "Missing bore diameter"
    if bore_diameter >= 2 * bottom:
        raise ValueError("Hole diameter must be smaller than the modeled bottom inscribed circle.")
    bore_radius = bore_diameter / 2
    bore = pi * bore_radius**2 * height
    if code == "X":
        return bore, bore, "Bore only · special configuration"
    if not faces:
        return bore, bore, "Bore deducted"
    extra = 0.0
    depth_total = 0.0
    incomplete = False
    for (diameter, depth), face_radius in zip(supplied[:faces], (top, bottom)):
        mouth = diameter / 2 if diameter is not None else None
        if mouth is not None and not (isfinite(mouth) and bore_radius < mouth < face_radius):
            raise ValueError("Countersink mouth must be larger than the bore and fit inside its face.")
        if depth is not None and not (isfinite(depth) and depth > 0):
            raise ValueError("Countersink depth must be positive and finite.")
        if depth is None or mouth is None:
            incomplete = True
            continue
        depth_total += depth
        extra += pi * depth * (mouth - bore_radius) * (mouth + 2 * bore_radius) / 3
    if depth_total > height:
        raise ValueError("Combined countersink depth cannot exceed the insert thickness.")
    if incomplete:
        return bore, bore, "Bore only · countersink omitted"
    return bore + extra, bore, "Bore and countersink deducted"
