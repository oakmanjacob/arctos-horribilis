import dataclasses

import pandas as pd
import streamlit as st

from arctos_horribilis.upload import export, sheet_generator

st.set_page_config(page_title="Ranges Tools for Arctos", layout="wide")

st.title("Sheet Generator")
st.write("Upload a downloaded Arctos sheet CSV, then generate the sorted output sheet.")
arctos_sheet = st.file_uploader("Input CSV", type=["csv"])
if arctos_sheet is None:
    st.stop()

try:
    arctos_data = pd.read_csv(
        arctos_sheet,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as exc:
    st.error(f"Could not read CSV file {arctos_sheet.name}: {exc}")
    st.stop()

if not sheet_generator.has_guid_column(arctos_data.columns):
    st.error(f"GUID missing in input file {arctos_sheet.name}, invalid sheet.")
    st.stop()

upload_id = getattr(arctos_sheet, "file_id", None) or (
    f"{arctos_sheet.name}_{len(arctos_data)}"
)
sheet_name = sheet_generator.normalize_sheet_name(arctos_sheet.name)

is_bat = st.checkbox(
    "This is for a bat, include tragus_length and forearm_length.",
    key=f"is_bat_{upload_id}",
)

missing_fields = sheet_generator.find_missing_fields(
    arctos_data.columns,
    is_bat=is_bat,
)
if missing_fields:
    st.warning(
        f"Missing fields {missing_fields} in input file: {arctos_sheet.name}, Assuming no data!"
    )

in_ranges_rows, non_ranges_rows = sheet_generator.filter_ranges_area(
    arctos_data.to_dict(orient="records")
)

selected_rows = in_ranges_rows
include_non_ranges = False
if non_ranges_rows:
    st.write("## The following records are outside the Ranges area")
    st.dataframe(
        sheet_generator.generate_sheet(non_ranges_rows, is_bat=is_bat, sort=False),
        hide_index=True,
    )

    result = st.radio(
        "How should we address this issue?",
        [
            "I will fix the sheet and reupload",
            "Include these rows",
            "Ignore these rows",
        ],
        key=f"non_ranges_action_{upload_id}",
    )
    if result == "I will fix the sheet and reupload":
        st.stop()
    elif result == "Include these rows":
        include_non_ranges = True
        selected_rows = [*in_ranges_rows, *non_ranges_rows]

clean_rows, multi_value_issues = sheet_generator.filter_multi_value_rows(
    selected_rows,
    is_bat=is_bat,
)
if multi_value_issues:
    st.write("## The following records have multiple values or mixed units in Arctos")
    issue_rows = [dataclasses.asdict(issue) for issue in multi_value_issues]
    st.dataframe(issue_rows, hide_index=True)

    issues_csv = export.rows_to_csv(
        issue_rows,
        fieldnames=("guid", "field", "value", "reason"),
    )
    st.download_button(
        label="Download Flagged Records CSV",
        data=issues_csv.encode("utf-8-sig"),
        file_name=f"{sheet_name}_multi_value_issues.csv",
        mime="text/csv",
        on_click="ignore",
        icon=":material/download:",
    )

    multi_value_action = st.radio(
        "How should we address these multi-value / multi-unit records?",
        [
            "I will fix the sheet and reupload",
            "Ignore these rows",
        ],
        key=f"multi_value_action_{upload_id}_{is_bat}_{include_non_ranges}",
    )
    if multi_value_action == "I will fix the sheet and reupload":
        st.stop()

if not clean_rows:
    st.warning("No records remaining to export.")
    st.stop()

output_rows = sheet_generator.generate_sheet(clean_rows, is_bat=is_bat)
output_csv = export.rows_to_csv(
    output_rows,
    fieldnames=sheet_generator.get_field_names(is_bat=is_bat),
)

st.download_button(
    label="Download Generated Sheet",
    data=output_csv.encode("utf-8-sig"),
    file_name=f"{sheet_name}_ranges.csv",
    mime="text/csv",
    on_click="ignore",
    icon=":material/download:",
)
st.dataframe(output_rows, hide_index=True)
