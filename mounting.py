"""Mounting configurations and schematic cross-sections."""

from urllib.parse import quote

from shape_icons import shape_outline

HOLE_COLUMNS = (
    "hole_diameter_mm", "top_countersink_diameter_mm", "top_countersink_depth_mm",
    "bottom_countersink_diameter_mm", "bottom_countersink_depth_mm",
)
COUNTERSINKS = {
    "T": (1, "40–60°"), "W": (1, "40–60°"),
    "U": (2, "40–60°"), "Q": (2, "40–60°"),
    "H": (1, "70–90°"), "B": (1, "70–90°"),
    "J": (2, "70–90°"), "C": (2, "70–90°"),
}
NO_HOLE = {"F", "R", "N"}


def mounting_thumbnail(code, clearance, shape_code, nose_angle_deg):
    if code is None:
        return None
    body = "3,6 57,6 52,24 8,24" if clearance else "3,6 57,6 57,24 3,24"
    fill = f'<polygon points="{body}" fill="#f3c75b" stroke="#604512"/>'
    faces, angle = COUNTERSINKS.get(code, (0, ""))
    opening = ""
    if code == "X":
        cut = '<text x="30" y="20" text-anchor="middle" font-size="15" fill="#402b0e">?</text>'
    elif code in NO_HOLE:
        cut = ""
    else:
        spread = 7 if angle == "70–90°" else 4
        top = f"{26-spread},6 {34+spread},6 34,12" if faces else "26,6 34,6"
        bottom = f"34,18 {34+spread},24 {26-spread},24 26,18" if faces == 2 else "34,24 26,24"
        close = " 26,12" if faces else ""
        cut = f'<polygon points="{top} {bottom}{close}" fill="#fff" stroke="#604512"/>'
        if faces:
            opening = '<circle cx="20" cy="20" r="5.5" fill="#fff3ca" stroke="#604512"/>'
        opening += '<circle cx="20" cy="20" r="3.5" fill="#fff" stroke="#604512"/>'
    outline = shape_outline(shape_code, nose_angle_deg)
    plan = (
        f'<g transform="translate(1 0) scale(.75)" fill="#f3c75b" stroke="#604512" stroke-width="1.4">'
        f'{outline}{opening}</g>' if outline is not None else ""
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30">'
        f'{plan}<g transform="translate(38 0)">{fill}{cut}</g></svg>'
    )
    return "data:image/svg+xml;utf8," + quote(svg)
