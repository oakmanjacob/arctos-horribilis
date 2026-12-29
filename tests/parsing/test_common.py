import logging
import subprocess
import sys
from decimal import Decimal

import pytest

from arctos_horribilis.domain import DistanceUnit, LifeStage, Measurement
from arctos_horribilis.parsing import (
    COMMON_COLUMN_ALIASES,
    UNIT_REGISTRY,
    clean_raw_value,
    is_recorded,
    normalize_column_name,
    parse_measurement,
    sheets,
)


def test_normalize_column_name_covers_shared_and_horribilis_aliases():
    assert normalize_column_name("  MVZ # ") == "mvz_num"
    assert normalize_column_name("COLLECTORS") == "collectors"
    assert normalize_column_name("Tragus Length") == "tragus_length"
    assert normalize_column_name("FOREARM_LENGTH") == "forearm_length"
    assert normalize_column_name("Ear from Notch") == "ear_from_notch"
    assert (
        normalize_column_name("Ear from Notch", aliases=COMMON_COLUMN_ALIASES)
        == "ear from notch"
    )


def test_null_sentinels_shared_across_helpers():
    for sentinel in ("", "  ", "Not Recorded", "select", "NA", "null."):
        assert not is_recorded(sentinel)
        assert clean_raw_value(sentinel) is None

    assert is_recorded("42")
    assert clean_raw_value(" 42 ") == "42"


def test_parse_measurement_fractions_and_invalid_suffix():
    q = parse_measurement("1 1/2 in", UNIT_REGISTRY.millimeters)
    assert q.to(UNIT_REGISTRY.millimeters).magnitude == Decimal("38.1")

    with pytest.raises(ValueError):
        parse_measurement("not-a-number", UNIT_REGISTRY.millimeters)


def test_sheets_unit_mismatch_logs_warning_instead_of_printing(caplog, capsys):
    with caplog.at_level(logging.WARNING):
        result = sheets.parse_numerical_attribute(
            "12 cm", DistanceUnit.MILLIMETERS, DistanceUnit.MILLIMETERS
        )

    assert result == Measurement(Decimal(12), DistanceUnit.CENTIMETERS, None)
    assert capsys.readouterr().out == ""
    assert any("Unit mismatch" in rec.message for rec in caplog.records)


def test_sheets_extract_record_flags_ear_and_notch_mismatch():
    row = {
        "guid": "MVZ:Mamm:1",
        "scientific_name": "Peromyscus boylii",
        "total_length": "180",
        "tail_length": "90",
        "hind_foot_with_claw": "22",
        "ear": "18",
        "Notch": "20",
        "length_units": "mm",
        "weight": "20",
        "weight_units": "g",
        "reproductive_data": "",
        "initials": "JO",
    }

    with pytest.raises(ValueError, match="Ear and Notch column mismatched"):
        sheets.extract_record(row)


def test_sheets_verify_and_extract_edge_cases():
    assert sheets.verify_columns_exist(
        [
            "SUBSPECIES",
            "TOTAL",
            "Tail",
            "HF",
            "Length_Units",
            "WT",
            "Weight_Units",
            "Repro Comments",
            "Initials",
        ]
    ) == []
    assert sheets.verify_columns_exist(["guid"]) == list(sheets.UPLOAD_REQUIRED_COLUMNS)

    base = {
        "guid": "MVZ:Mamm:1",
        "scientific_name": "Peromyscus boylii",
        "total_length": "180",
        "tail_length": "90",
        "hind_foot_with_claw": "22",
        "length_units": "mm",
        "weight": "20",
        "weight_units": "g",
        "reproductive_data": "",
        "initials": "JO",
    }
    with pytest.raises(ValueError, match="Could not find any column for ear"):
        sheets.extract_record(base)

    conflicting_alias = {**base, "ear": "18", "tragus": "7", "tragus length": "9"}
    with pytest.raises(ValueError, match="Conflicting values for tragus_length"):
        sheets.extract_record(conflicting_alias)

    assert sheets.parse_life_stage("adult") == (LifeStage.ADULT, "")
    assert sheets.parse_life_stage("immature") == (
        LifeStage.SUBADULT,
        'Originally reported as "immature" - TTA',
    )


@pytest.mark.parametrize(
    "module_name",
    [
        "arctos_horribilis.parsing.sheets",
        "arctos_horribilis.domain.specimen",
        "src.ranges.sheets",
        "src.ranges.specimen",
        "src.ranges.verification",
        "src.horribilis.extract",
        "src.horribilis.transform",
    ],
)
def test_modules_import_cleanly_in_isolation(module_name):
    result = subprocess.run(
        [sys.executable, "-c", f"import {module_name}"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
