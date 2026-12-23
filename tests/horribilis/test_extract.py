from pathlib import Path

import pytest

from src.horribilis.extract import extract_arctos_csv, extract_ranges_csv


def _write_csv(path: Path, header: list[str], rows: list[list[str]]) -> Path:
    lines = [",".join(header)] + [",".join(r) for r in rows]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_extract_ranges_csv_normalizes_mixed_case_headers_and_fills_missing(tmp_path):
    csv_path = _write_csv(
        tmp_path / "ranges.csv",
        [
            "MVZ #",
            "Scientific Name",
            "COLLECTORS",
            "Total",
            "Tail",
            "HF",
            "Ear from Notch",
            "Ear from Crown",
            "Length_Units",
            "Wt",
            "Weight_Units",
            "Repro Comments",
            "Initials",
        ],
        [
            [
                "12345",
                "Peromyscus boylii",
                "J. Patton",
                "190",
                "95",
                "22",
                "18",
                "",
                "mm",
                "24",
                "g",
                "T 5x3",
                "JO",
            ]
        ],
    )

    rows = extract_ranges_csv(csv_path)

    assert len(rows) == 1
    row = rows[0]
    assert row["mvz_num"] == "12345"
    assert row["scientific_name"] == "Peromyscus boylii"
    assert row["collectors"] == "J. Patton"
    assert row["initials"] == "JO"
    assert row["distance_unit"] == "mm"
    assert row["weight_unit"] == "g"
    # Optional export columns not in input CSV should default to None (including scars)
    assert row["scars"] is None
    assert row["guid"] is None
    assert row["review_needed"] is None


def test_extract_ranges_csv_raises_on_missing_required_columns(tmp_path):
    csv_path = _write_csv(
        tmp_path / "bad.csv",
        ["guid", "scientific_name"],
        [["MVZ:Mamm:1", "Peromyscus boylii"]],
    )

    with pytest.raises(ValueError, match="Missing required columns"):
        extract_ranges_csv(csv_path)


@pytest.mark.parametrize(
    "headers",
    [
        [
            "guid",
            "species",
            "subspecies",
            "country",
            "state_prov",
            "county",
            "spec_locality",
            "ended_date",
            "collectors",
            "dec_lat",
            "dec_long",
            "coordinateuncertaintyinmeters",
            "sex",
        ],
        [
            "GUID",
            "SPECIES",
            "SUBSPECIES",
            "COUNTRY",
            "STATE_PROV",
            "COUNTY",
            "SPEC_LOCALITY",
            "ENDED_DATE",
            "COLLECTORS",
            "DEC_LAT",
            "DEC_LONG",
            "COORDINATEUNCERTAINTYINMETERS",
            "SEX",
        ],
    ],
)
def test_extract_arctos_csv_handles_upper_and_lower_headers(tmp_path, headers):
    csv_path = _write_csv(
        tmp_path / "arctos.csv",
        headers,
        [
            [
                "MVZ:Mamm:12345",
                "Peromyscus boylii",
                "",
                "United States",
                "California",
                "Alameda",
                "Berkeley",
                "1990-05-01",
                "J. Patton",
                "37.87",
                "-122.27",
                "100",
                "male",
            ]
        ],
    )

    rows = extract_arctos_csv(csv_path)

    assert len(rows) == 1
    assert rows[0]["guid"] == "MVZ:Mamm:12345"
    assert rows[0]["dec_lat"] == "37.87"
    assert rows[0]["sex"] == "male"


def test_extract_arctos_csv_raises_on_missing_columns(tmp_path):
    csv_path = _write_csv(
        tmp_path / "bad_arctos.csv",
        ["GUID", "SPECIES"],
        [["MVZ:Mamm:1", "Peromyscus boylii"]],
    )

    with pytest.raises(ValueError, match="Missing required columns"):
        extract_arctos_csv(csv_path)


def test_extract_handles_bom_padded_headers_and_extra_trailing_columns(tmp_path):
    csv_path = tmp_path / "bom_ranges.csv"
    csv_path.write_text(
        "\ufeff MVZ # , Scientific Name , Total , Tail , HF , Ear from Notch , "
        "Ear from Crown , Length_Units , Wt , Weight_Units , Repro Comments , Initials \n"
        "12345,Peromyscus boylii,190,95,22,18,,mm,24,g,,JO,extra_unnamed_col\n",
        encoding="utf-8",
    )

    rows = extract_ranges_csv(csv_path)

    assert len(rows) == 1
    assert rows[0]["mvz_num"] == "12345"
    assert rows[0]["initials"] == "JO"
    assert None not in rows[0]
