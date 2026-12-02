"""Streamlit entry point for the ISO insert calculator."""

from csv import DictReader
from io import BytesIO
from math import isfinite
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
import streamlit as st
from openai import OpenAIError

from branding import render_header
from bore_lookup import MANUFACTURERS, bore_basis, resolve_bore
from decoder import MODES, RULES, decode
from excel_output import MIME_XLSX, results_workbook, upload_template
from geometry import estimate
from interpretation import available, interpret
from mounting import HOLE_COLUMNS, mounting_thumbnail
from shape_icons import shape_thumbnail

SAMPLE = Path(__file__).parent / "samples" / "sample_inserts.csv"
GRADE_TABLE = Path(__file__).parent / "rules" / "grade_densities.csv"
TOLERANCE_COLUMNS = {
    "tol_d_mm": "Inscribed circle d (mm)",
    "tol_m_mm": "Cutting-edge position m (mm)",
    "tol_s_mm": "Thickness s (mm)",
}
BORE_BASIS_STYLES = {
    "Verified ISO 6987 match": "background-color: #d9f2e4; color: #174d34; font-weight: bold",
    "Table size estimate": "background-color: #deedff; color: #163c69; font-weight: bold",
    "Interpolated estimate": "background-color: #fff0c9; color: #624400; font-weight: bold",
    "44% fallback estimate": "background-color: #fbe2d5; color: #682d17; font-weight: bold",
}


def material_input():
    with GRADE_TABLE.open(encoding="utf-8", newline="") as file:
        densities = {row["grade"]: row["density_g_cm3"] for row in DictReader(file)}
    grade = st.selectbox(
        "Density preset", [None, *densities],
        format_func=lambda value: "Custom density" if value is None else value,
    )
    preset = densities.get(grade)
    if preset:
        st.caption(f"Grade density · {preset} g/cm³")
        if grade == "Demo grade":
            st.caption("Illustrative density for testing. Use Custom density for actual parts.")
        return grade, float(preset)
    if grade is not None:
        st.caption("Density unavailable in the grade table. Enter a known value if available.")
    density = st.number_input(
        "Material density (g/cm³)", min_value=0.0, value=None,
        placeholder="Enter density", format="%.4f",
        key=f"manual_density:{grade or 'custom'}",
    )
    st.caption("Leave density blank to calculate dimensions and volume only.")
    return grade, density


def read_upload(upload):
    if upload is None:
        source = pd.read_csv(SAMPLE, dtype=str, keep_default_na=False)
    elif upload.name.lower().endswith(".csv"):
        source = pd.read_csv(BytesIO(upload.getvalue()), dtype=str, keep_default_na=False)
    else:
        source = pd.read_excel(BytesIO(upload.getvalue()), dtype=str, keep_default_na=False)
    source.columns = source.columns.str.strip().str.lower()
    if source.columns.duplicated().any():
        raise ValueError("Column names must be unique.")
    if "part_number" not in source and "name" in source:
        source = source.rename(columns={"name": "part_number"})
    if "part_number" not in source:
        raise ValueError("Include a part_number or Name column in your file.")
    if source.empty:
        raise ValueError("Add at least one insert to the file.")
    return source


def read_manual(text):
    columns = ("part_number", *HOLE_COLUMNS)
    records = []
    for line in text.splitlines():
        if not line.strip():
            continue
        values = line.split("\t")
        if len(values) > len(columns):
            raise ValueError("A pasted row has too many columns. Use the Excel template's column order.")
        values.extend([""] * (len(columns) - len(values)))
        records.append([value.strip() for value in values])
    return pd.DataFrame(records, columns=columns)


def manual_input():
    measure = st.toggle("Enter hole dimensions directly")
    with st.form("manual_entry"):
        if measure:
            labels = (
                "Hole diameter (mm)", "Top countersink opening (mm)", "Top countersink depth (mm)",
                "Bottom countersink opening (mm)", "Bottom countersink depth (mm)",
            )
            st.caption("Enter the hole diameter for a bore-only estimate. Add the opening and depth to include a countersink. Use the top fields for a one-sided countersink.")
            blank = pd.DataFrame({
                "part_number": pd.Series([""], dtype="string"),
                **{field: pd.Series([None], dtype="Float64") for field in HOLE_COLUMNS},
            })
            edited = st.data_editor(
                blank, key="manual_mounting_dimensions", num_rows="dynamic", hide_index=True,
                column_config={
                    "part_number": st.column_config.TextColumn("Part number", width="medium"),
                    **{
                        field: st.column_config.NumberColumn(label, min_value=0.0)
                        for field, label in zip(HOLE_COLUMNS, labels)
                    },
                },
            )
        else:
            entries = st.text_area(
                "Part numbers", placeholder="CCGT 060202\nWCGW 020102",
                help="Enter one part number per line, or paste Excel template rows without the headers.",
            )
        st.form_submit_button("Calculate parts", type="primary")

    if not measure:
        return read_manual(entries)
    source = edited.astype("string").fillna("")
    source["part_number"] = source["part_number"].str.strip()
    return source.loc[source.ne("").any(axis=1)]


def calculate(source, mode, density, grade=None, first_row=2, manufacturer=None, allow_catalog=False):
    results = []
    for row_number, row in enumerate(source.to_dict("records"), start=first_row):
        part_number = row["part_number"]
        result = {
            "file_row": row_number, "part_number": part_number,
            "material_grade": grade, "density_g_cm3": density,
        }
        try:
            decoded = decode(part_number, mode)
            decoded["warnings"] = " | ".join(decoded["warnings"])
            result.update(decoded)
            inputs = {}
            for field in HOLE_COLUMNS:
                value = row.get(field, "").strip()
                try:
                    inputs[field] = float(value) if value else None
                except ValueError as exc:
                    raise ValueError(f"{field} must be numeric.") from exc
            result.update(inputs)
            bore, bore_source, bore_url, bore_warning = resolve_bore(
                decoded, inputs[HOLE_COLUMNS[0]], manufacturer, allow_catalog
            )
            result.update(bore_used_mm=bore, bore_source=bore_source, bore_source_url=bore_url)
            if bore_warning:
                result["warnings"] = " | ".join(filter(None, (result["warnings"], bore_warning)))
            calculation = estimate(
                decoded, density, bore,
                tuple(inputs[field] for field in HOLE_COLUMNS[1:3]),
                tuple(inputs[field] for field in HOLE_COLUMNS[3:5]),
            )
            result.update(calculation)
            result["bore_basis"] = (
                bore_basis(bore_source, calculation["net_status"])
                if calculation["net_volume_mm3"] is not None else "Unavailable"
            )
            result["status"] = (
                "Estimated" if calculation["gross_volume_mm3"] is not None else "Dimensions only"
            )
        except ValueError as exc:
            result.update(status="Review input", error=str(exc))
        results.append(result)
    return results


def render_results(frame, results):
    columns = [
        "part_number", "normalized_designation", "status", "shape", "clearance_deg",
        "tolerance_class", "ic_mm", "thickness_mm", "radius_mm", "mounting_icon",
        "gross_volume_mm3", "net_volume_mm3", "gross_weight_g", "net_weight_g", "bore_basis", "net_status",
        "bore_used_mm", "bore_source",
    ]
    st.subheader("Results")
    total, estimates, net, review = st.columns(4)
    estimated = sum(row["status"] == "Estimated" for row in results)
    total.metric("Parts loaded", len(results))
    estimates.metric("Gross estimates", estimated)
    net.metric(
        "Bore deductions",
        sum((row.get("mounting_deduction_mm3") or 0) > 0 for row in results),
        help="Counts inserts for which a bore was subtracted. Inserts without fixing holes are excluded.",
    )
    review.metric("Exceptions", len(results) - estimated)
    st.caption("Net deducts the cylindrical bore. Countersinks are included when all applicable measurements are supplied. Weights require density.")
    st.caption("Estimates exclude corner rounding, chipbreakers, and other manufacturer-specific features.")
    if st.toggle("Show per-insert tolerances"):
        index = columns.index("tolerance_class") + 1
        columns[index:index] = TOLERANCE_COLUMNS
    display = frame.reindex(columns=columns)
    display["status"] = [row.get("geometry_issue", row["status"]) for row in results]
    display["mounting_icon"] = [
        mounting_thumbnail(
            row.get("configuration_code"), row.get("clearance_deg"),
            row.get("shape_code"), row.get("nose_angle_deg"),
        )
        for row in results
    ]
    display.insert(display.columns.get_loc("shape"), "shape_icon", [
        shape_thumbnail(row.get("shape_code"), row.get("nose_angle_deg")) for row in results
    ])
    display["shape"] = [
        f'{row["nose_angle_deg"]}° {row["shape"]}' if row.get("shape") in {"Rhombic", "Parallelogram"}
        else row.get("shape")
        for row in results
    ]
    display["net_status"] = display["net_status"].replace({
        "Missing bore diameter": "Bore needed",
        "Bore only · countersink omitted": "Bore only",
    })
    if display.size <= pd.get_option("styler.render.max_elements"):
        display = display.style.map(
            lambda value: "color: #708094" if value in ("Bore needed", "Bore only") else "",
            subset=["net_status"],
        )
        display = display.map(lambda value: BORE_BASIS_STYLES.get(value, ""), subset=["bore_basis"])
    st.dataframe(
        display, hide_index=True,
        column_config={
            "part_number": "Part number",
            "normalized_designation": "Designation",
            "status": "Status",
            "shape_icon": st.column_config.ImageColumn(
                "Outline", width="small", help="Schematic plan view of the coded shape."
            ),
            "shape": "Shape",
            "clearance_deg": st.column_config.NumberColumn("Clearance", format="%d°"),
            "tolerance_class": "Tolerance class",
            **{
                key: st.column_config.NumberColumn(label, format="±%.3f")
                for key, label in TOLERANCE_COLUMNS.items()
            },
            "ic_mm": st.column_config.NumberColumn("Inscribed circle (mm)", format="%.3f"),
            "thickness_mm": st.column_config.NumberColumn("Thickness (mm)", format="%.3f"),
            "radius_mm": st.column_config.NumberColumn("Nose radius (mm)", format="%.3f"),
            "mounting_icon": st.column_config.ImageColumn(
                "Mounting hole", width=116,
                help="Left: insert viewed from above. Right: cross-section of the coded mounting hole. Sketches are schematic.",
            ),
            "gross_volume_mm3": st.column_config.NumberColumn("Gross volume (mm³)", format="%.2f"),
            "net_volume_mm3": st.column_config.NumberColumn("Net volume (mm³)", format="%.2f"),
            "gross_weight_g": st.column_config.NumberColumn("Gross weight (g)", format="%.3f"),
            "net_weight_g": st.column_config.NumberColumn("Net weight (g)", format="%.3f"),
            "bore_basis": st.column_config.TextColumn(
                "Bore basis",
                help="Verified: documented ISO designation match. Table size: nominal size match only. "
                     "Interpolated: between listed sizes. Fallback: 44% of nominal size.",
            ),
            "net_status": st.column_config.TextColumn(
                "Net basis", help="Bore only means the cylinder was deducted and countersinks were omitted."
            ),
            "bore_used_mm": st.column_config.NumberColumn("Bore used (mm)", format="%.2f"),
            "bore_source": st.column_config.TextColumn(
                "Bore source",
                help="Uses the matching ISO 6987 table size or interpolates between listed sizes. Outside the table, the fallback is 44% of nominal size. For X, a hole is assumed.",
            ),
        },
    )
    st.download_button(
        "Download Excel results", results_workbook(frame), "insert_results.xlsx",
        mime=MIME_XLSX, type="primary",
    )


def format_tolerance(value):
    return f"±{value:.3f}" if value is not None else "—"


def render_tolerance_reference():
    with st.expander("Tolerance reference"):
        class_rows = []
        for grade, values in RULES["tolerances"].items():
            limits = [format_tolerance(value) for value in values]
            if grade == "M":
                limits[:2] = ["See class M table"] * 2
            class_rows.append([grade, *limits])
        st.caption("Limits are in millimetres. A dash indicates that the rules provide no value.")
        st.dataframe(pd.DataFrame(class_rows, columns=["Class", *TOLERANCE_COLUMNS.values()]), hide_index=True)

        st.markdown("**Class M by shape and inscribed-circle size**")
        size_rows = [
            [shape, " to ".join(f"{value:g}" for value in bounds) if bounds else "Any size",
             format_tolerance(d), format_tolerance(m)]
            for shape, bounds, d, m in RULES["m_tolerances"]
        ]
        st.dataframe(
            pd.DataFrame(size_rows, columns=["Shape code", "Inscribed circle (mm)",
                                             TOLERANCE_COLUMNS["tol_d_mm"], TOLERANCE_COLUMNS["tol_m_mm"]]),
            hide_index=True,
        )


def render_exceptions(results, manual=False):
    exceptions = [
        {"Input row" if manual else "File row": row["file_row"], "Part number": row["part_number"],
         "Reason": row.get("error") or row.get("geometry_notes")}
        for row in results if row["status"] != "Estimated"
    ]
    with st.expander(f"Exceptions ({len(exceptions)})"):
        if exceptions:
            st.dataframe(pd.DataFrame(exceptions), hide_index=True)
        else:
            st.caption("All rows produced volume estimates.")


def render_assistant(results):
    if not available():
        return
    with st.expander("Optional AI guidance"):
        st.caption("Ask for a rough density range or an explanation of an insert. To use a density, enter it under Custom density.")
        options = [None] + [i for i, row in enumerate(results) if "shape" in row]
        with st.form("interpretation"):
            material = st.text_input(
                "Material for a rough density range (optional)", max_chars=100,
                placeholder="e.g. WC–Co carbide",
            )
            index = st.selectbox(
                "Insert to explain", options,
                format_func=lambda i: "Density guidance only" if i is None else
                f'{results[i]["part_number"]} · row {results[i]["file_row"]}',
            )
            submit = st.form_submit_button("Get AI guidance")
        if submit:
            if not material.strip() and index is None:
                st.info("Enter a material or choose an insert.")
                return
            with st.spinner("Getting guidance…"):
                try:
                    answer = interpret(material.strip(), None if index is None else results[index])
                except (OpenAIError, RuntimeError):
                    st.error("AI guidance is temporarily unavailable. Calculation results are still available.")
                else:
                    st.text(answer)


def main():
    st.set_page_config(page_title="ISO Insert Calculator", layout="wide")
    render_header(
        "ISO Insert Calculator",
        "Decode turning insert designations and estimate dimensions, volume, and weight.",
    )

    with st.sidebar:
        st.header("Inputs")
        manual = st.radio("Input method", ["Upload file", "Manual entry"]) == "Manual entry"
        upload = None if manual else st.file_uploader("Upload part numbers", type=["csv", "xlsx"])
        st.download_button(
            "Download Excel template", upload_template(), "insert_upload_template.xlsx", mime=MIME_XLSX,
        )
        mode = st.selectbox("Designation format", MODES)
        grade, density = material_input()
        with st.expander("Bore lookup options"):
            manufacturer = st.selectbox(
                "Manufacturer", [None, *MANUFACTURERS],
                format_func=lambda value: value or "Unknown",
                help="Select only if you know the manufacturer of the parts in this batch.",
            )
            allow_catalog = st.checkbox(
                "Allow catalog estimates",
                help="Use a published bore as a reference when the manufacturer is unconfirmed. Exact designations are preferred.",
            )

    if density is not None and (not isfinite(density) or density <= 0):
        st.error("Enter a positive, finite density.")
        return

    try:
        if manual:
            source = manual_input()
            if source.empty:
                st.caption("Enter or paste your part numbers to calculate results.")
                st.caption("Made by AB")
                return
        else:
            source = read_upload(upload)
    except (ValueError, OSError, ImportError, BadZipFile) as exc:
        st.error(f"Unable to read the input. {exc}")
        return
    if not manual and upload is None:
        st.info("Showing the sample file. Upload a CSV or Excel file to analyze your inserts.")

    results = calculate(
        source, mode, density, grade, first_row=1 if manual else 2,
        manufacturer=manufacturer, allow_catalog=allow_catalog,
    )
    render_results(pd.DataFrame(results), results)
    render_tolerance_reference()
    render_exceptions(results, manual)
    render_assistant(results)
    st.caption("Made by AB")


if __name__ == "__main__":
    main()
