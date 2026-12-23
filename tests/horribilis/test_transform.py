import datetime
from decimal import Decimal

import pytest

from src.horribilis import models, transform
from src.horribilis.extract import EXPORT_COLUMNS


def _base_record(**overrides: str | None) -> dict[str, str | None]:
    record: dict[str, str | None] = {col: None for col in EXPORT_COLUMNS}
    record.update(
        {
            "mvz_num": "12345",
            "scientific_name": "Peromyscus boylii",
            "collectors": "J. Patton",
            "collected_date": "1982-06-28",
            "total_length": "190",
            "tail_length": "95",
            "hind_foot_with_claw": "22",
            "ear_from_notch": "18",
            "distance_unit": "mm",
            "weight": "24.5",
            "weight_unit": "g",
            "life_stage": "young adult",
            "initials": "JO",
            "year": "2025",
            "month": "May",
            "day": "10",
        }
    )
    record.update(overrides)
    return record


def test_parse_guid():
    assert transform.parse_guid("MVZ:Mamm:12345") == ("MVZ:Mamm", "12345")
    with pytest.raises(ValueError):
        transform.parse_guid("12345")


def test_parse_measurement_fractions_and_units():
    mm = transform.UNIT_REGISTRY.millimeters
    inches = transform.UNIT_REGISTRY.inches
    assert transform.parse_measurement_or_none("100", mm, mm) == Decimal(100)
    result = transform.parse_measurement_or_none("1 1/2 in", inches, mm)
    assert result == Decimal("38.1")


def test_parse_weight_pounds_and_ounces():
    g = transform.UNIT_REGISTRY.grams
    result = transform.parse_weight_or_none("1 lb 8 oz", g, g)
    assert result is not None
    assert round(float(result), 2) == 680.39


def test_parse_resource_checked_picks_latest_date():
    initials, date = transform.parse_resource_checked_or_none(
        "AB 2023-01-10, CD 2024-06-15"
    )
    assert initials == "CD"
    assert date == datetime.date(2024, 6, 15)


def test_transform_horribilis_valid_record():
    records, invalid = transform.transform_horribilis(
        [_base_record(latitude="37.87", longitude="-122.27", uncertainty="50.5")]
    )

    assert invalid == []
    assert len(records) == 1
    spec = records[0]
    assert spec.guid == "MVZ:Mamm:12345"
    assert spec.dec_lat == 37.87
    assert spec.dec_long == -122.27
    assert spec.coordinate_uncertainty == 50.5
    assert spec.total_length == Decimal(190)
    assert spec.weight == Decimal("24.5")
    assert spec.life_stage == models.LifeStage.ADULT
    assert spec.source == models.DataSource.RANGES
    assert spec.ranges_date == datetime.date(2025, 5, 10)
    assert spec.scars is None


def test_transform_horribilis_captures_review_needed_as_invalid():
    records, invalid = transform.transform_horribilis(
        [_base_record(review_needed="check tail length")]
    )

    assert records == []
    assert len(invalid) == 1
    assert isinstance(invalid[0][1], ValueError)


def test_transform_arctos_data_handles_none_and_decimal_uncertainty():
    raw: list[dict[str, str | None]] = [
        {
            "guid": "MVZ:Mamm:12345",
            "species": "Peromyscus boylii",
            "subspecies": "Peromyscus boylii rowleyi",
            "country": "United States",
            "state_prov": "California",
            "county": "Alameda",
            "spec_locality": "Berkeley",
            "ended_date": "1982-06-28",
            "collectors": "J. Patton",
            "dec_lat": "37.87",
            "dec_long": "-122.27",
            "coordinateuncertaintyinmeters": "150.5",
            "sex": "male?",
        },
        {
            "guid": "MVZ:Mamm:12346",
            "species": "Peromyscus boylii",
            "subspecies": None,
            "country": None,
            "state_prov": None,
            "county": None,
            "spec_locality": None,
            "ended_date": None,
            "collectors": None,
            "dec_lat": None,
            "dec_long": None,
            "coordinateuncertaintyinmeters": None,
            "sex": None,
        },
    ]

    partials = transform.transform_arctos_data(raw)

    assert len(partials) == 2
    first = partials[0]
    assert first.guid == "MVZ:Mamm:12345"
    assert first.scientific_name == "Peromyscus boylii rowleyi"
    assert first.dec_lat == 37.87
    assert first.dec_long == -122.27
    assert first.coordinate_uncertainty == 150.5
    assert first.sex == models.Sex.UNKNOWN

    second = partials[1]
    assert second.guid == "MVZ:Mamm:12346"
    assert second.scientific_name == "Peromyscus boylii"
    assert second.dec_lat is None
    assert second.coordinate_uncertainty is None
    assert second.sex is None


def test_parse_helpers_handle_whitespace_and_sex_variants():
    assert transform.parse_int_or_none("   ") is None
    assert transform.parse_float_or_none("   ") is None
    assert transform.parse_sex_or_none("   ") is None
    assert transform.parse_sex_or_none("Hermaphrodite") == models.Sex.UNKNOWN
    assert transform.parse_sex_or_none("male? ") == models.Sex.UNKNOWN
    assert transform.parse_sex_or_none(" Female ") == models.Sex.FEMALE


def test_transform_horribilis_skin_checked_fallback_and_invalid_measurement():
    valid_fallback = _base_record(
        initials="no skin",
        year=None,
        month=None,
        day=None,
        skin_checked="AB 2024-03-15",
    )
    bad_measurement = _base_record(mvz_num="99999", total_length="not_a_number")

    records, invalid = transform.transform_horribilis([valid_fallback, bad_measurement])

    assert len(records) == 1
    assert records[0].initials == "AB"
    assert records[0].ranges_date == datetime.date(2024, 3, 15)
    assert records[0].source == models.DataSource.RANGES

    assert len(invalid) == 1
    assert invalid[0][0]["mvz_num"] == "99999"
    assert isinstance(invalid[0][1], ValueError)
