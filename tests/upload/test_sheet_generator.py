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
    return pd.read_csv(path, dtype=str).fillna("").to_dict(orient="records")


def _load_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return list(reader.fieldnames or []), list(reader)


def test_get_field_names_does_not_mutate_base_fields():
    base_snapshot = tuple(sheet_generator.BASE_FIELD_NAMES)

    non_bat = sheet_generator.get_field_names(is_bat=False)
    bat_first = sheet_generator.get_field_names(is_bat=True)
    bat_second = sheet_generator.get_field_names(is_bat=True)

    assert non_bat == base_snapshot
    assert bat_first == bat_second
    assert sheet_generator.BASE_FIELD_NAMES == base_snapshot
    assert "tragus_length" not in non_bat
    assert "forearm_length" not in non_bat
    idx = bat_first.index("length_units")
    assert bat_first[idx - 2 : idx] == ("tragus_length", "forearm_length")


def test_find_missing_fields_reports_unmapped_columns():
    all_columns = list(sheet_generator.MAPPING.values())
    assert sheet_generator.find_missing_fields(all_columns) == []

    missing = sheet_generator.find_missing_fields(["GUID", "COUNTRY"])
    assert "GUID" not in missing
    assert "COUNTRY" not in missing
    assert "SUBSPECIES" in missing
    assert "TAILLENGTH_UNITS" in missing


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
            "SUBSPECIES": "",
            "SPECIES": "Peromyscus boylii",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "COUNTY": "Alameda County",
            "SPEC_LOCALITY": "Berkeley",
        },
        {
            "GUID": "MVZ:Mamm:10",
            "SUBSPECIES": "Peromyscus boylii rowleyi",
            "SPECIES": "Peromyscus boylii",
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "COUNTY": "Alameda County",
            "SPEC_LOCALITY": "Berkeley",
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

    generated = sheet_generator.generate_sheet(rows, is_bat=False)

    assert len(generated.in_ranges_rows) == 2
    assert len(generated.non_ranges_rows) == 1
    assert generated.non_ranges_rows[0]["guid"] == "MVZ:Mamm:99"

    in_ranges_only = sheet_generator.build_output_rows(
        generated, include_non_ranges=False
    )
    assert [(r["scientific_name"], r["guid"]) for r in in_ranges_only] == [
        ("Peromyscus boylii", "MVZ:Mamm:20"),
        ("Peromyscus boylii rowleyi", "MVZ:Mamm:10"),
    ]

    with_non_ranges = sheet_generator.build_output_rows(
        generated, include_non_ranges=True
    )
    assert len(with_non_ranges) == 3
    assert [r["guid"] for r in with_non_ranges] == [
        "MVZ:Mamm:99",
        "MVZ:Mamm:20",
        "MVZ:Mamm:10",
    ]


def test_generate_sheet_handles_none_values_from_dictreader():
    rows = [
        {
            "GUID": "MVZ:Mamm:2",
            "SUBSPECIES": None,
            "SPECIES": None,
            "COUNTRY": "United States",
            "STATE_PROV": "California",
            "COUNTY": None,
            "SPEC_LOCALITY": None,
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

    generated = sheet_generator.generate_sheet(rows, is_bat=False)
    output_rows = sheet_generator.build_output_rows(generated)
    assert [r["guid"] for r in output_rows] == ["MVZ:Mamm:2", "MVZ:Mamm:1"]
    assert output_rows[0]["scientific_name"] == ""
    assert output_rows[0]["county"] == ""


@pytest.mark.parametrize(
    ("dataset", "is_bat"),
    [
        ("mustela", False),
        ("myotis", True),
    ],
)
def test_golden_datasets_match_expected_outputs(dataset: str, is_bat: bool):
    download_rows = _load_download_rows(GOLDEN_DIR / f"{dataset}_download.csv")
    generated = sheet_generator.generate_sheet(download_rows, is_bat=is_bat)
    output_rows = sheet_generator.build_output_rows(generated, include_non_ranges=False)

    actual_csv = export.rows_to_csv(output_rows, fieldnames=generated.field_names)
    actual_reader = csv.DictReader(io.StringIO(actual_csv, newline=""))
    actual_fieldnames = list(actual_reader.fieldnames or [])
    actual_rows = list(actual_reader)

    expected_fieldnames, expected_rows = _load_csv(
        GOLDEN_DIR / f"{dataset}_generated.csv"
    )
    assert actual_fieldnames == expected_fieldnames
    assert actual_rows == expected_rows

    _, expected_excluded = _load_csv(GOLDEN_DIR / f"{dataset}_exclude.csv")
    normalized_expected_excluded = [
        {
            ("life_stage" if key == "lifestage" else key): val
            for key, val in row.items()
        }
        for row in expected_excluded
    ]
    assert generated.non_ranges_rows == normalized_expected_excluded


def test_sheet_generator_page_apptest_flows():
    class _FakeUpload(io.BytesIO):
        def __init__(self, data: bytes, name: str):
            super().__init__(data)
            self.name = name

    missing_guid_payload = b"SUBSPECIES,COUNTRY,STATE_PROV\nMyotis,United States,California\n"
    with patch(
        "streamlit.file_uploader",
        side_effect=lambda *a, **kw: _FakeUpload(missing_guid_payload, "bad.csv"),
    ):
        at_bad = AppTest.from_file("Sheet_Generator.py").run()
        assert not at_bad.exception
        assert len(at_bad.error) == 1
        assert "GUID missing" in at_bad.error[0].value
        assert len(at_bad.dataframe) == 0

    csv_payload = (
        "GUID,SUBSPECIES,COUNTRY,STATE_PROV,COUNTY,SPEC_LOCALITY\n"
        "MVZ:Mamm:1,Myotis lucifugus,United States,California,Alameda,Berkeley\n"
        "MVZ:Mamm:2,Myotis oxyotus,Peru,Cusco,,Paucartambo\n"
    ).encode("utf-8")

    def fake_uploader(*args, **kwargs):
        return _FakeUpload(csv_payload, "Myotis.test.csv")

    with patch("streamlit.file_uploader", side_effect=fake_uploader):
        # Default radio choice stops before emitting output dataframe
        at = AppTest.from_file("Sheet_Generator.py").run()
        assert not at.exception
        assert len(at.radio) == 1
        assert len(at.dataframe) == 1

        # Include non-ranges rows + bat fields
        at.checkbox[0].check().run()
        at.radio[0].set_value("Include these rows").run()
        assert not at.exception
        assert len(at.dataframe) == 2
        included_df = at.dataframe[1].value
        assert list(included_df["guid"]) == ["MVZ:Mamm:1", "MVZ:Mamm:2"]
        assert "tragus_length" in included_df.columns
        assert "forearm_length" in included_df.columns

        # Ignore non-ranges rows
        at.radio[0].set_value("Ignore these rows").run()
        assert not at.exception
        assert len(at.dataframe) == 2
        ignored_df = at.dataframe[1].value
        assert list(ignored_df["guid"]) == ["MVZ:Mamm:1"]
