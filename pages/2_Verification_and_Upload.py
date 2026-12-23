import pint
import plotly.express as px

ureg = pint.UnitRegistry()

import pandas as pd
import streamlit as st

from src.ranges import export, verification

st.set_page_config(page_title="Verification and Upload", layout="wide")
st.title("Prepare Ranges Sheets for Upload to Arctos")

st.write("Add the file you want to prepare to upload to Arctos")
upload_sheet = st.file_uploader("Sheet to prepare for upload", type=["csv"])
if upload_sheet is None:
    st.stop()


accession_data = pd.read_csv(upload_sheet, dtype=str)
accession_data = accession_data.fillna("")
accession_data = accession_data.to_dict(orient="records")

parsed = verification.parse_upload_sheet(accession_data)
warnings = parsed.warnings

if warnings:
    st.write("## Warnings")
    for warning in warnings:
        st.write(warning)

    ignore_warnings = st.checkbox(
        "I have read these warnings and they are not relevant"
    )
    if not ignore_warnings:
        st.stop()


review_needed = parsed.review_needed
specimens = parsed.specimens

if review_needed:
    st.write(
        "## Please address these issues or remove these records and reupload the sheet!"
    )
    df = pd.DataFrame(
        review_needed,
        columns=["guid", "Issue"],
    )
    st.dataframe(df, hide_index=True)

    ignore_review = st.checkbox("Ignore these records and proceed.")
    if not ignore_review:
        st.stop()


if not specimens:
    st.warning("No signed-off specimens found to upload.")
    st.stop()

st.write("## Outlier Analysis")

species_data = pd.DataFrame([specimen.to_dict() for specimen in specimens])


def convert_to_metric(value, unit):
    if value is None:
        return value

    preferred_units = [
        ureg.mm,
        ureg.g,
    ]

    return (value * ureg.parse_units(unit)).to_preferred(preferred_units).magnitude


for attribute in [
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "ear_from_notch",
    "ear_from_crown",
]:
    species_data[attribute] = species_data.apply(
        lambda x: convert_to_metric(x[attribute], x["distance_unit"]), axis=1
    )

species_data["weight"] = species_data.apply(
    lambda x: convert_to_metric(x["weight"], x["weight_unit"]),
    axis=1,
)

fig = px.scatter(
    species_data,
    x="total_length",
    y="tail_length",
    hover_data=["guid"],
    title="Total Length vs Tail Length Outliers",
    height=800,
)

fig.update_traces(
    marker=dict(size=15, line=dict(width=1, color="DarkSlateGrey")),
    selector=dict(mode="markers"),
)

st.plotly_chart(fig)

fig = px.scatter(
    species_data,
    x="total_length",
    y="weight",
    hover_data=["guid"],
    title="Total Length vs Weight Outliers",
    height=800,
)

fig.update_traces(
    marker=dict(size=15, line=dict(width=1, color="DarkSlateGrey")),
    selector=dict(mode="markers"),
)

st.plotly_chart(fig)

fig = px.scatter(
    species_data,
    x="total_length",
    y="ear_from_notch",
    hover_data=["guid"],
    title="Total Length vs Ear From Notch Outliers",
    height=800,
)

fig.update_traces(
    marker=dict(size=15, line=dict(width=1, color="DarkSlateGrey")),
    selector=dict(mode="markers"),
)
st.plotly_chart(fig)

fig = px.scatter(
    species_data,
    x="hind_foot_with_claw",
    y="ear_from_notch",
    hover_data=["guid"],
    title="Hind Foor With Claw vs Ear From Notch Outliers",
    height=800,
)

fig.update_traces(
    marker=dict(size=15, line=dict(width=1, color="DarkSlateGrey")),
    selector=dict(mode="markers"),
)
st.plotly_chart(fig)

accept_outliers = st.checkbox(
    "I have reviewed possible outliers and the data is fit for upload."
)
if not accept_outliers:
    st.stop()

st.write("## Upload a Recent Arctos Attributes Download")
st.write("This is needed so we can avoid double uploading existing attributes.")
arctos_sheet = st.file_uploader("Recent attributes download from Arctos", type=["csv"])
if arctos_sheet is None:
    st.stop()

arctos_df = pd.read_csv(arctos_sheet, dtype=str).fillna("")
missing_arctos_columns = verification.find_missing_arctos_columns(arctos_df.columns)
if missing_arctos_columns:
    st.error(
        "Uploaded sheet doesn't contain all expected fields. "
        f"Missing: {', '.join(missing_arctos_columns)}"
    )
    st.stop()

arctos_data = arctos_df.to_dict(orient="records")

comparison = verification.compare_with_arctos(specimens, arctos_data)
attributes = comparison.attributes
unitless_attributes = comparison.unitless_attributes
failures = comparison.failures
skips = comparison.skips

for ex, specimen_dict in comparison.errors:
    st.write(ex, specimen_dict)

st.write("## Comparison with existing Arctos Records")
if skips:
    st.write(f"Skipped {skips} attributes which are already uploaded to Arctos.")

if failures:
    st.error(
        "The following values in the upload sheet don't match what has been already uploaded to arctos!"
    )
    st.dataframe(failures)

    accept_failures = st.checkbox(
        "I understand that these records will not be included in the Arctos upload."
    )
    if not accept_failures:
        st.stop()


if not skips and not failures:
    st.info(
        "No values in the Arctos sheet matched with the upload sheet. Double check that this is expected."
    )


def _render_download_section(
    heading: str,
    download_label: str,
    rows: list[dict],
    base_name: str,
) -> None:
    upload_files = export.build_upload_files(
        rows,
        base_name=base_name,
        chunk_size=export.DEFAULT_UPLOAD_CHUNK_SIZE,
    )
    if not upload_files:
        return

    st.write(f"### {heading}")
    if len(upload_files) == 1:
        upload_file = upload_files[0]
        st.download_button(
            label=download_label,
            data=upload_file.content,
            file_name=upload_file.file_name,
            mime="text/csv",
            key=f"download_{upload_file.file_name}",
            on_click="ignore",
            icon=":material/download:",
        )
    else:
        st.info(
            f"{len(rows):,} rows split into {len(upload_files)} files of up to "
            f"{export.DEFAULT_UPLOAD_CHUNK_SIZE:,} rows each to avoid Arctos "
            "bulkloader timeouts."
        )
        st.download_button(
            label=f"{download_label} (All {len(upload_files)} Parts as ZIP)",
            data=export.build_zip_archive(upload_files),
            file_name=f"{base_name}_chunks.zip",
            mime="application/zip",
            key=f"download_{base_name}_chunks_zip",
            on_click="ignore",
            icon=":material/folder_zip:",
        )
        for idx, upload_file in enumerate(upload_files, start=1):
            st.download_button(
                label=(
                    f"{download_label} — Part {idx} of {len(upload_files)} "
                    f"({upload_file.row_count:,} rows)"
                ),
                data=upload_file.content,
                file_name=upload_file.file_name,
                mime="text/csv",
                key=f"download_{upload_file.file_name}",
                on_click="ignore",
                icon=":material/download:",
            )
    st.dataframe(pd.DataFrame(rows))


st.write("## The Following Sheets are Formatted for Arctos Upload")
sheet_name = upload_sheet.name.split(".")[0].replace(" ", "_").lower()

if attributes:
    _render_download_section(
        heading="Attributes with Units",
        download_label="Download Attributes with Units",
        rows=attributes,
        base_name=f"{sheet_name}_unit_attributes",
    )

if unitless_attributes:
    _render_download_section(
        heading="Attributes without Units",
        download_label="Download Attributes without Units",
        rows=unitless_attributes,
        base_name=f"{sheet_name}_unitless_attributes",
    )

if not attributes and not unitless_attributes:
    st.warning("No attributes generated!")
