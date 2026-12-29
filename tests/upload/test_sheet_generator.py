import csv
import io
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from arctos_horribilis.upload import export, sheet_generator

GOLDEN_DIR = Path(__file__).resolve().parents[1] / "test_data" / "sheet_generator"


def _load_download_rows(path: Path) -> list[dict[str, str]]:
    return pd.read_csv(
        path, dtype=str, keep_default_na=False, encoding="utf-8-sig"
    ).to_dict(orient="records")


def _load_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def test_get_field_names_places_sex_before_parts_and_does_not_mutate_base():
    base_snapshot = tuple(sheet_generator.BASE_FIELD_NAMES)

    non_bat = sheet_generator.get_field_names(is_bat=False)
    bat_first = sheet_generator.get_field_names(is_bat=True)
    bat_second = sheet_generator.get_field_names(is_bat=True)

    assert non_bat == base_snapshot
    assert bat_first == bat_second
    assert sheet_generator.BASE_FIELD_NAMES == base_snapshot
    assert non_bat.index("sex") + 1 == non_bat.index("parts")
    assert bat_first.index("sex") + 1 == bat_first.index("parts")
    assert "tragus_length" not in non_bat
    assert "forearm_length" not in non_bat
    idx = bat_first.index("length_units")
    assert bat_first[idx - 2 : idx] == ("tragus_length", "forearm_length")


def test_find_missing_fields_scopes_bat_columns_and_normalizes_headers():
    base_cols = [
        col
        for field, col in sheet_generator.MAPPING.items()
        if field not in sheet_generator.BAT_EXTRA_FIELDS
    ] + ["TOTALLENGTH_UNITS"]

    assert sheet_generator.find_missing_fields(base_cols, is_bat=False) == []

    assert not sheet_generator.has_guid_column([])
    assert not sheet_generator.has_guid_column(["SUBSPECIES", "COUNTRY"])
    messy_cols = [" guid "] + [f" {c.lower()} " for c in base_cols[1:]]
    assert sheet_generator.has_guid_column(messy_cols)
    assert sheet_generator.find_missing_fields(messy_cols, is_bat=False) == []

    bat_missing = sheet_generator.find_missing_fields(base_cols, is_bat=True)
    assert bat_missing == ["TRAGUSLENGTH_VALUE", "FOREARMLENGTH_VALUE"]

    no_units_missing = sheet_generator.find_missing_fields(
        ["GUID", "COUNTRY"], is_bat=False
    )
    assert "GUID" not in no_units_missing
    assert "SUBSPECIES" in no_units_missing
    assert "SEX" in no_units_missing
    assert "CROWNRUMPLENGTH_VALUE" in no_units_missing
    assert "length units (*_UNITS)" in no_units_missing

    fallback_cols = [
        "SPECIES" if c == "SUBSPECIES" else ("SEX_VALUE" if c == "SEX" else c)
        for c in base_cols
    ]
    assert sheet_generator.find_missing_fields(fallback_cols, is_bat=False) == []


def test_normalize_sheet_name_preserves_dots_before_extension():
    assert sheet_generator.normalize_sheet_name("Mustela.csv") == "mustela"
    assert (
        sheet_generator.normalize_sheet_name("P. maniculatus.csv") == "p._maniculatus"
    )
    assert (
        sheet_generator.normalize_sheet_name("Myotis Download (1).CSV")
        == "myotis_download_(1)"
    )


def test_species_fallback_partition_and_sorting():
    rows = [
        {
            "GUID": "MVZ:Mamm:20",
            "SUBSPECIES": "   ",
            "SPECIES": "Peromyscus boylii",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "COUNTY": "Alameda County",
            "SPEC_LOCALITY": "Berkeley",
            "SEX": "female",
            "CROWNRUMPLENGTH_VALUE": "12",
        },
        {
            "GUID": "MVZ:Mamm:10",
            "SUBSPECIES": "Peromyscus boylii rowleyi",
            "SPECIES": "Peromyscus boylii",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "COUNTY": "Alameda County",
            "SPEC_LOCALITY": "Berkeley",
            "SEX_VALUE": "male",
        },
        {
            "GUID": "MVZ:Mamm:99",
            "SUBSPECIES": "Peromyscus boylii",
            "COUNTRY": "Peru",
            "STATE_PROV": "Cusco",
            "COUNTY": "",
            "SPEC_LOCALITY": "Andes",
        },
    ]

    in_ranges_rows, non_ranges_rows = sheet_generator.filter_ranges_area(rows)
    assert len(in_ranges_rows) == 2
    assert len(non_ranges_rows) == 1
    assert non_ranges_rows[0]["GUID"] == "MVZ:Mamm:99"

    clean_rows, issues = sheet_generator.filter_multi_value_rows(rows, is_bat=False)
    assert issues == []
    assert len(clean_rows) == 3

    in_ranges_only = sheet_generator.generate_sheet(in_ranges_rows, is_bat=False)
    assert [
        (r["scientific_name"], r["guid"], r["sex"], r["crown_rump_length"])
        for r in in_ranges_only
    ] == [
        ("Peromyscus boylii", "MVZ:Mamm:20", "female", "12"),
        ("Peromyscus boylii rowleyi", "MVZ:Mamm:10", "male", ""),
    ]

    with_non_ranges = sheet_generator.generate_sheet(
        [*in_ranges_rows, *non_ranges_rows], is_bat=False
    )
    assert len(with_non_ranges) == 3
    assert [r["guid"] for r in with_non_ranges] == [
        "MVZ:Mamm:99",
        "MVZ:Mamm:20",
        "MVZ:Mamm:10",
    ]


def test_mexican_states_and_country_variants_are_in_ranges():
    cases = [
        ("Mexico", "Distrito Federal"),
        ("México", "Ciudad de México"),
        ("Mexico", "Ciudad de Mexico"),
        ("Mexico", "Tabasco"),
        ("México", "San Luis Potosí"),
        (" United States ", " California "),
    ]
    for country, state_prov in cases:
        assert sheet_generator.is_in_ranges_area(country, state_prov), (
            country,
            state_prov,
        )


def test_length_units_fallback_and_multi_value_multi_unit_flagging():
    rows = [
        # Clean row: missing TAILLENGTH_UNITS -> falls back to TOTALLENGTH_UNITS, ignores free-text commas
        {
            "GUID": "MVZ:Mamm:1",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TOTALLENGTH_VALUE": "120",
            "TOTALLENGTH_UNITS": "mm",
            "TAILLENGTH_UNITS": "",
            "PARTS": "skin, study; skull",
            "REPRODUCTIVEDATA_VALUE": "emb 1R, 2L",
            "COLLECTORS": "Doe, Jane",
            "SEX_VALUE": "female, unknown",
        },
        # Multi-value attribute & weight units
        {
            "GUID": "MVZ:Mamm:2",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TRAGUSLENGTH_VALUE": "7,7",
            "TRAGUSLENGTH_UNITS": "mm,mm",
            "WEIGHT_VALUE": "10",
            "WEIGHT_UNITS": "g,oz",
        },
        # Mixed length units across columns
        {
            "GUID": "MVZ:Mamm:3",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TOTALLENGTH_VALUE": "3.5",
            "TOTALLENGTH_UNITS": "in",
            "HINDFOOTWITHCLAW_VALUE": "12",
            "HINDFOOTWITHCLAW_UNITS": "mm",
        },
        # Comma-separated length units without comma value
        {
            "GUID": "MVZ:Mamm:4",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TOTALLENGTH_VALUE": "100",
            "TOTALLENGTH_UNITS": "mm,mm",
        },
    ]

    clean_rows, issues = sheet_generator.filter_multi_value_rows(rows, is_bat=True)
    assert [(i.guid, i.field, i.reason) for i in issues] == [
        ("MVZ:Mamm:2", "tragus_length", "Multiple comma-separated values"),
        ("MVZ:Mamm:2", "weight_units", "Multiple comma-separated units"),
        ("MVZ:Mamm:3", "length_units", "Multiple differing length units"),
        ("MVZ:Mamm:4", "totallength_units", "Multiple comma-separated units"),
    ]
    assert [r["GUID"] for r in clean_rows] == ["MVZ:Mamm:1"]

    output_rows = sheet_generator.generate_sheet(clean_rows, is_bat=True)
    assert len(output_rows) == 1
    assert output_rows[0]["guid"] == "MVZ:Mamm:1"
    assert output_rows[0]["length_units"] == "mm"


def test_non_bat_ignores_bat_only_multi_value_and_units_and_filters_by_row_identity():
    rows = [
        # Bat-only comma value & differing bat unit should be ignored when is_bat=False
        {
            "GUID": "MVZ:Mamm:1",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TOTALLENGTH_VALUE": "100",
            "TOTALLENGTH_UNITS": "mm",
            "TRAGUSLENGTH_VALUE": "7,7",
            "FOREARMLENGTH_UNITS": "in",
        },
        # Blank GUID clean row alongside blank GUID flagged row -> only flagged row dropped
        {
            "GUID": "",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TOTALLENGTH_VALUE": "80",
            "TOTALLENGTH_UNITS": "mm",
        },
        {
            "GUID": "",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "TOTALLENGTH_VALUE": "90,95",
            "TOTALLENGTH_UNITS": "mm,mm",
        },
    ]

    non_bat_clean, non_bat_issues = sheet_generator.filter_multi_value_rows(
        rows, is_bat=False
    )
    assert [(i.guid, i.field) for i in non_bat_issues] == [("", "total_length")]
    non_bat_out = sheet_generator.generate_sheet(non_bat_clean, is_bat=False)
    assert [(r["guid"], r["total_length"]) for r in non_bat_out] == [
        ("", "80"),
        ("MVZ:Mamm:1", "100"),
    ]

    _, bat_issues = sheet_generator.filter_multi_value_rows(rows, is_bat=True)
    assert any(
        i.guid == "MVZ:Mamm:1" and i.field == "tragus_length" for i in bat_issues
    )
    assert any(
        i.guid == "MVZ:Mamm:1" and i.field == "length_units" for i in bat_issues
    )


def test_generate_sheet_normalizes_headers_and_handles_none_values():
    rows = [
        {
            " guid ": "MVZ:Mamm:2",
            "subspecies": None,
            "species": None,
            "country": "United States",
            "state_prov": "California",
            "county": None,
            "spec_locality": None,
        },
        {
            "GUID": "MVZ:Mamm:1",
            "SUBSPECIES": "Mustela frenata",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "COUNTY": "Alameda",
            "SPEC_LOCALITY": "Berkeley",
        },
    ]

    output_rows = sheet_generator.generate_sheet(rows, is_bat=False)
    assert [r["guid"] for r in output_rows] == ["MVZ:Mamm:2", "MVZ:Mamm:1"]
    assert output_rows[0]["scientific_name"] == ""
    assert output_rows[0]["county"] == ""


@pytest.mark.parametrize(
    ("dataset", "is_bat", "expected_issue_count", "expected_flagged_guids"),
    [
        ("mustela", False, 0, 0),
        ("myotis", True, 244, 123),
    ],
)
def test_golden_datasets_match_expected_outputs(
    dataset: str,
    is_bat: bool,
    expected_issue_count: int,
    expected_flagged_guids: int,
):
    download_rows = _load_download_rows(GOLDEN_DIR / f"{dataset}_download.csv")
    in_ranges_rows, non_ranges_rows = sheet_generator.filter_ranges_area(
        download_rows
    )
    clean_rows, issues = sheet_generator.filter_multi_value_rows(
        in_ranges_rows, is_bat=is_bat
    )
    assert len(issues) == expected_issue_count
    assert len({i.guid for i in issues}) == expected_flagged_guids

    field_names = sheet_generator.get_field_names(is_bat=is_bat)
    output_rows = sheet_generator.generate_sheet(clean_rows, is_bat=is_bat)

    actual_csv = export.rows_to_csv(output_rows, fieldnames=field_names)
    actual_reader = csv.DictReader(io.StringIO(actual_csv, newline=""))
    actual_fieldnames = list(actual_reader.fieldnames or [])
    actual_rows = list(actual_reader)

    expected_fieldnames, expected_rows = _load_csv(
        GOLDEN_DIR / f"{dataset}_generated.csv"
    )
    assert actual_fieldnames == expected_fieldnames
    assert actual_rows == expected_rows

    expected_exc_fieldnames, expected_excluded = _load_csv(
        GOLDEN_DIR / f"{dataset}_exclude.csv"
    )
    assert list(field_names) == expected_exc_fieldnames
    assert (
        sheet_generator.generate_sheet(non_ranges_rows, is_bat=is_bat, sort=False)
        == expected_excluded
    )
    assert len(actual_rows) == len(in_ranges_rows) - expected_flagged_guids


def test_sheet_generator_page_apptest_flows():
    class _FakeUpload(io.BytesIO):
        def __init__(self, data: bytes, name: str, file_id: str | None = None):
            super().__init__(data)
            self.name = name
            if file_id is not None:
                self.file_id = file_id

    # 1. Empty CSV shows friendly error (no uncaught traceback)
    with patch(
        "streamlit.file_uploader",
        side_effect=lambda *a, **kw: _FakeUpload(b"", "empty.csv", "id-empty"),
    ):
        at_empty = AppTest.from_file("Sheet_Generator.py").run()
        assert not at_empty.exception
        assert len(at_empty.error) == 1
        assert "Could not read CSV file" in at_empty.error[0].value

    # 2. Missing GUID stops with st.error
    missing_guid_payload = (
        b"SUBSPECIES,COUNTRY,STATE_PROV\nMyotis,United States,California\n"
    )
    with patch(
        "streamlit.file_uploader",
        side_effect=lambda *a, **kw: _FakeUpload(
            missing_guid_payload, "bad.csv", "id-bad"
        ),
    ):
        at_bad = AppTest.from_file("Sheet_Generator.py").run()
        assert not at_bad.exception
        assert len(at_bad.error) == 1
        assert "GUID missing" in at_bad.error[0].value
        assert len(at_bad.dataframe) == 0

    # 3. Checkbox & radio state reset across file uploads; keep_default_na=False & 0-row guard
    csv_a = (
        "GUID,SUBSPECIES,COUNTRY,STATE_PROV,COUNTY,SPEC_LOCALITY,SEX,REPRODUCTIVEDATA_VALUE\n"
        "MVZ:Mamm:1,Myotis lucifugus,United States,California,Alameda,Berkeley,male,NA\n"
        "MVZ:Mamm:2,Myotis oxyotus,Peru,Cusco,,Paucartambo,female,\n"
    ).encode("utf-8-sig")
    csv_b = (
        "GUID,SUBSPECIES,COUNTRY,STATE_PROV,COUNTY,SPEC_LOCALITY\n"
        "MVZ:Mamm:3,Myotis oxyotus,Peru,Cusco,,Paucartambo\n"
    ).encode("utf-8")

    current = [_FakeUpload(csv_a, "Myotis.test.csv", "id-a")]

    def dynamic_uploader(*args, **kwargs):
        upload = current[0]
        upload.seek(0)
        return upload

    with patch("streamlit.file_uploader", side_effect=dynamic_uploader):
        at = AppTest.from_file("Sheet_Generator.py").run()
        assert not at.exception
        assert len(at.radio) == 1
        assert len(at.dataframe) == 1

        at.checkbox[0].check().run()
        at.radio[0].set_value("Include these rows").run()
        assert not at.exception
        assert len(at.dataframe) == 2
        included_df = at.dataframe[1].value
        assert list(included_df["guid"]) == ["MVZ:Mamm:1", "MVZ:Mamm:2"]
        assert list(included_df["sex"]) == ["male", "female"]
        assert (
            included_df.loc[
                included_df["guid"] == "MVZ:Mamm:1", "reproductive_data"
            ].iloc[0]
            == "NA"
        )
        assert "tragus_length" in included_df.columns
        assert "forearm_length" in included_df.columns

        current[0] = _FakeUpload(csv_b, "OnlyPeru.csv", "id-b")
        at.run()
        assert not at.exception
        assert at.checkbox[0].value is False
        assert at.radio[0].value == "I will fix the sheet and reupload"
        assert len(at.dataframe) == 1

        at.radio[0].set_value("Ignore these rows").run()
        assert not at.exception
        assert any("No records remaining to export." in w.value for w in at.warning)
        assert len(at.dataframe) == 1

    # 4. Multi-value check runs AFTER non-ranges decision:
    #    - Excluding non-ranges skips multi-value prompt on excluded Peru row
    #    - Including non-ranges surfaces the Peru multi-value prompt (Fix or Ignore only)
    csv_mv = (
        "GUID,COUNTRY,STATE_PROV,TOTALLENGTH_VALUE,TOTALLENGTH_UNITS\n"
        "MVZ:Mamm:1,México,Michoacán,100,mm\n"
        'MVZ:Mamm:2,Peru,Cusco,"100,100","mm,mm"\n'
        "MVZ:Mamm:3,Peru,Cusco,90,mm\n"
    ).encode("utf-8-sig")
    with patch(
        "streamlit.file_uploader",
        side_effect=lambda *a, **kw: _FakeUpload(csv_mv, "mv.csv", "id-mv"),
    ):
        # First stops on non-ranges radio
        at_mv = AppTest.from_file("Sheet_Generator.py").run()
        assert not at_mv.exception
        assert len(at_mv.radio) == 1
        assert at_mv.radio[0].value == "I will fix the sheet and reupload"

        # Ignore non-ranges -> no multi-value prompt at all; directly exports MVZ:Mamm:1
        at_mv.radio[0].set_value("Ignore these rows").run()
        assert not at_mv.exception
        assert len(at_mv.radio) == 1
        assert len(at_mv.dataframe) == 2
        assert list(at_mv.dataframe[1].value["guid"]) == ["MVZ:Mamm:1"]

        # Include non-ranges -> now multi-value prompt appears for MVZ:Mamm:2 and stops by default
        at_mv.radio[0].set_value("Include these rows").run()
        assert not at_mv.exception
        assert len(at_mv.radio) == 2
        assert at_mv.radio[1].options == [
            "I will fix the sheet and reupload",
            "Ignore these rows",
        ]
        assert at_mv.radio[1].value == "I will fix the sheet and reupload"
        assert len(at_mv.dataframe) == 2
        assert list(at_mv.dataframe[1].value["guid"]) == ["MVZ:Mamm:2"]

        # Ignore flagged multi-value rows -> exports MVZ:Mamm:1 + clean Peru MVZ:Mamm:3
        at_mv.radio[1].set_value("Ignore these rows").run()
        assert not at_mv.exception
        assert len(at_mv.dataframe) == 3
        assert sorted(at_mv.dataframe[2].value["guid"]) == [
            "MVZ:Mamm:1",
            "MVZ:Mamm:3",
        ]

        # Toggling is_bat resets multi_value_action back to the safe default
        at_mv.checkbox[0].check().run()
        assert not at_mv.exception
        assert at_mv.radio[1].value == "I will fix the sheet and reupload"
        assert len(at_mv.dataframe) == 2
