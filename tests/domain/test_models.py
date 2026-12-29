from decimal import Decimal

import pytest

from arctos_horribilis.domain import (
    DistanceUnit,
    LifeStage,
    Measurement,
    Sex,
    WeightUnit,
)


def test_life_stage_aliases():
    assert LifeStage.from_string("young adult") == LifeStage.ADULT
    assert LifeStage.from_string("YNG.") == LifeStage.SUBADULT
    assert LifeStage.parse("immature") == LifeStage.SUBADULT
    assert LifeStage.from_string("juv") == LifeStage.JUVENILE
    assert LifeStage.from_string("emb") == LifeStage.EMBRYO
    assert LifeStage.from_string("* View Documentation") == LifeStage.VIEW_DOCUMENTATION

    with pytest.raises(ValueError):
        LifeStage.from_string("unknown-stage")


def test_sex_from_string():
    assert Sex.from_string("Male") == Sex.MALE
    assert Sex.from_string("female ") == Sex.FEMALE
    assert Sex.from_string("male?") == Sex.UNKNOWN
    assert Sex.from_string("Hermaphrodite") == Sex.UNKNOWN

    with pytest.raises(ValueError):
        Sex.from_string("invalid")


def test_unit_enums_case_insensitive_and_cm_split():
    assert DistanceUnit.from_string(" MM ") == DistanceUnit.MILLIMETERS
    assert DistanceUnit.from_string("CM") == DistanceUnit.CENTIMETERS
    assert DistanceUnit.from_string("IN.") == DistanceUnit.INCHES
    assert DistanceUnit.from_string(None) is None

    assert DistanceUnit.split_value("5mm") == ("5", DistanceUnit.MILLIMETERS)
    assert DistanceUnit.split_value("5cm") == ("5", DistanceUnit.CENTIMETERS)
    assert DistanceUnit.split_value("12.5 cm") == ("12.5", DistanceUnit.CENTIMETERS)
    assert DistanceUnit.split_value("14.5 CM") == ("14.5", DistanceUnit.CENTIMETERS)
    assert DistanceUnit.split_value("10 IN.") == ("10", DistanceUnit.INCHES)
    assert DistanceUnit.split_value("12|mm") == ("12|mm", None)

    assert WeightUnit.from_string(" GM ") == WeightUnit.GRAMS
    assert WeightUnit.from_string("LBS") == WeightUnit.POUNDS
    assert WeightUnit.split_value("5g") == ("5", WeightUnit.GRAMS)
    assert WeightUnit.split_value("42.5 G") == ("42.5", WeightUnit.GRAMS)
    assert WeightUnit.split_value("12 OZ") == ("12", WeightUnit.OUNCES)
    assert WeightUnit.split_value("12|g") == ("12|g", None)


def test_measurement_defaults_and_immutability():
    empty = Measurement()
    assert empty.value is None
    assert empty.unit is None
    assert empty.remark is None

    measured = Measurement(Decimal("12.5"), DistanceUnit.CENTIMETERS, "approx")
    assert measured.value == Decimal("12.5")
    assert measured.unit == DistanceUnit.CENTIMETERS
    assert measured.remark == "approx"
    with pytest.raises(AttributeError):
        measured.value = Decimal("10")  # type: ignore[misc]
