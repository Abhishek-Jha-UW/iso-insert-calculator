"""Streamlit entry point for the ISO insert calculator."""

from io import BytesIO
from math import isfinite
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd
import streamlit as st
from openai import OpenAIError

from decoder import MODES, decode
from geometry import estimate
from interpretation import available, interpret

SAMPLE = Path(__file__).parent / "samples" / "sample_inserts.csv"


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


def calculate(source, mode, density):
    results = []
    for row_number, row in enumerate(source.to_dict("records"), start=2):
        part_number = row["part_number"]
        result = {"file_row": row_number, "part_number": part_number}
        try:
            decoded = decode(part_number, mode)
            decoded["warnings"] = " | ".join(decoded["warnings"])
            result.update(decoded)
            hole = row.get("hole_diameter_mm", "").strip()
            try:
                hole_diameter = float(hole) if hole else None
            except ValueError as exc:
                raise ValueError("hole_diameter_mm must be numeric.") from exc
            calculation = estimate(decoded, density, hole_diameter)
            result.update(calculation)
            result["status"] = (
                "Estimated" if calculation["estimated_volume_mm3"] is not None else "Dimensions only"
            )
        except ValueError as exc:
            result.update(status="Review input", error=str(exc))
        results.append(result)
    return results


def safe_csv(frame):
    export = frame.copy()
    export["part_number"] = export["part_number"].map(
        lambda value: "'" + value
        if value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
        else value
    )
    return export.to_csv(index=False).encode("utf-8-sig")


def render_assistant(results):
    with st.expander("Material density and result interpretation"):
        if not available():
            st.caption("AI assistance is unavailable on this deployment.")
            return
        st.caption("Request an indicative density range or an explanation of one calculated insert.")
        options = [None] + [i for i, row in enumerate(results) if "shape" in row]
        with st.form("interpretation"):
            material = st.text_input("Material or grade", max_chars=100, placeholder="e.g. WC–Co carbide")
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
    st.title("ISO Insert Calculator")
    st.caption("Decode turning insert designations and estimate volume and weight per insert.")

    with st.sidebar:
        st.header("Inputs")
        upload = st.file_uploader("Upload part numbers", type=["csv", "xlsx"])
        st.download_button("Download sample CSV", SAMPLE.read_bytes(), SAMPLE.name, mime="text/csv")
        mode = st.selectbox("Designation format", MODES)
        density = st.number_input(
            "Material density (g/cm³)", min_value=0.0, value=None,
            placeholder="Enter density", format="%.4f",
        )
        st.caption("Leave density blank to calculate dimensions and volume only.")

    if density is not None and (not isfinite(density) or density <= 0):
        st.error("Enter a positive, finite density.")
        return

    try:
        source = read_upload(upload)
    except (ValueError, OSError, ImportError, BadZipFile) as exc:
        st.error(f"Unable to read the upload. {exc}")
        return
    if upload is None:
        st.info("Showing the sample file. Upload a CSV or Excel file to analyze your inserts.")

    results = calculate(source, mode, density)
    frame = pd.DataFrame(results)
    columns = [
        "part_number", "normalized_designation", "status", "standard_mode", "shape",
        "ic_mm", "thickness_mm",
        "radius_mm", "gross_volume_mm3", "estimated_volume_mm3", "estimated_weight_g",
        "geometry_notes", "warnings", "error",
    ]
    st.subheader("Results")
    st.caption("Volume uses idealized nominal geometry. See each row’s geometry notes for excluded features.")
    st.dataframe(
        frame.reindex(columns=columns), hide_index=True,
        column_config={
            "ic_mm": st.column_config.NumberColumn("Inscribed circle (mm)", format="%.3f"),
            "thickness_mm": st.column_config.NumberColumn("Thickness (mm)", format="%.3f"),
            "radius_mm": st.column_config.NumberColumn("Nose radius (mm)", format="%.3f"),
            "gross_volume_mm3": st.column_config.NumberColumn("Gross volume (mm³)", format="%.2f"),
            "estimated_volume_mm3": st.column_config.NumberColumn("Estimated volume (mm³)", format="%.2f"),
            "estimated_weight_g": st.column_config.NumberColumn("Estimated weight (g)", format="%.3f"),
        },
    )
    st.download_button("Download full results", safe_csv(frame), "insert_results.csv", mime="text/csv")
    render_assistant(results)


if __name__ == "__main__":
    main()
