import pandas as pd
import streamlit as st

from arctos_horribilis.upload import export, sheet_generator

st.set_page_config(page_title="Ranges Tools for Arctos", layout="wide")

st.title("Sheet Generator")
st.write("Upload a downloaded Arctos sheet CSV, then generate the sorted output sheet.")
arctos_sheet = st.file_uploader("Input CSV", type=["csv"])
if arctos_sheet is None:
    st.stop()

arctos_data = pd.read_csv(arctos_sheet, dtype=str).fillna("")

missing_fields = sheet_generator.find_missing_fields(arctos_data.columns)

if "GUID" in missing_fields:
    st.error(f"GUID missing in input file {arctos_sheet.name}, invalid sheet.")
    st.stop()
elif missing_fields:
    st.warning(
        f"Missing fields {missing_fields} in input file: {arctos_sheet.name}, Assuming no data!"
    )

is_bat = st.checkbox("This is for a bat, include tragus_length and forearm_length.")

generated = sheet_generator.generate_sheet(
    arctos_data.to_dict(orient="records"),
    is_bat=is_bat,
)

include_non_ranges = False
if generated.non_ranges_rows:
    st.write("## The following records are outside the Ranges area")
    st.dataframe(generated.non_ranges_rows)

    result = st.radio(
        "How should we address this issue?",
        [
            "I will fix the sheet and reupload",
            "Include these rows",
            "Ignore these rows",
        ],
    )
    if result == "I will fix the sheet and reupload":
        st.stop()
    elif result == "Include these rows":
        include_non_ranges = True

output_rows = sheet_generator.build_output_rows(
    generated,
    include_non_ranges=include_non_ranges,
)
output_csv = export.rows_to_csv(output_rows, fieldnames=generated.field_names)
sheet_name = sheet_generator.normalize_sheet_name(arctos_sheet.name)

st.download_button(
    label="Download Generated Sheet",
    data=output_csv,
    file_name=f"{sheet_name}_ranges.csv",
    mime="text/csv",
    key=f"download_{sheet_name}_ranges",
    on_click="ignore",
    icon=":material/download:",
)
st.dataframe(pd.DataFrame(output_rows), hide_index=True)
