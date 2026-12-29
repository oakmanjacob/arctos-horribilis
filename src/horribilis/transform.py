import datetime
from collections.abc import Iterable

import pint
from dateutil import parser

from arctos_horribilis.domain import models
from arctos_horribilis.parsing import (
    GUID_PATTERN,
    NULL_SENTINELS,
    NUMERICAL_ATTRIBUTE_PATTERN,
    POUNDS_OUNCE_PATTERN,
    RESOURCE_CHECKED_PATTERN,
    UNIT_REGISTRY,
    clean_raw_value,
    parse_float_or_none,
    parse_guid,
    parse_int_or_none,
    parse_lifestage_or_none,
    parse_measurement,
    parse_measurement_or_none,
    parse_resource_checked_or_none,
    parse_sex_or_none,
    parse_weight_or_none,
    try_parse_date_or_none,
)


def transform_horribilis(
    ranges_sheet: Iterable[dict[str, str | None]],
) -> tuple[list[models.MetricSpecimen], list[tuple[dict[str, str | None], Exception]]]:
    records = []
    invalid_records = []
    for record in ranges_sheet:
        try:
            record = {key: clean_raw_value(value) for key, value in record.items()}

            if not record["guid"] and not record["mvz_num"]:
                raise ValueError("Could not find guid or mvz_num field")

            distance_unit = UNIT_REGISTRY.Unit(
                record["distance_unit"] or UNIT_REGISTRY.millimeters
            )
            weight_unit = UNIT_REGISTRY.Unit(
                record["weight_unit"] or UNIT_REGISTRY.grams
            )

            if record["review_needed"] is not None:
                raise ValueError(
                    "Record has been marked with Review Needed:",
                    record["review_needed"],
                )

            if record["year"] and record["month"]:
                try:
                    month = int(record["month"])
                except ValueError:
                    month = parser.parse(record["month"]).month
                ranges_date = datetime.date(
                    year=int(record["year"]),
                    month=month,
                    day=int(record["day"]) if record["day"] else 1,
                )
            else:
                ranges_date = None

            if record["initials"] == "no skin":
                record["initials"] = None

            if record["skin_checked"] == "no skin":
                record["skin_checked"] = None

            if record["initials"] is None and (
                record["skin_checked"] or record["catalog_checked"]
            ):
                record["initials"], ranges_date = parse_resource_checked_or_none(
                    record["skin_checked"] or record["catalog_checked"]
                )

                record["initials"] = (
                    record["initials"]
                    or record["skin_checked"]
                    or record["catalog_checked"]
                )

            records.append(
                models.MetricSpecimen(
                    guid=(
                        ":".join(parse_guid(record["guid"]))
                        if record["guid"]
                        else f"MVZ:Mamm:{int(record['mvz_num'])}"
                    ),
                    scientific_name=record["scientific_name"],
                    collectors=record["collectors"],
                    collected_date=try_parse_date_or_none(record["collected_date"]),
                    country=record["country"],
                    state_prov=record["state_prov"],
                    county=record["county"],
                    spec_locality=record["locality"],
                    dec_lat=parse_float_or_none(record["latitude"]),
                    dec_long=parse_float_or_none(record["longitude"]),
                    coordinate_uncertainty=parse_float_or_none(record["uncertainty"]),
                    sex=parse_sex_or_none(record["sex"]),
                    total_length=parse_measurement_or_none(
                        record["total_length"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    tail_length=parse_measurement_or_none(
                        record["tail_length"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    hind_foot_with_claw=parse_measurement_or_none(
                        record["hind_foot_with_claw"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    ear_from_notch=parse_measurement_or_none(
                        record["ear_from_notch"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    ear_from_crown=parse_measurement_or_none(
                        record["ear_from_crown"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    tragus_length=parse_measurement_or_none(
                        record["tragus_length"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    forearm_length=parse_measurement_or_none(
                        record["forearm_length"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    weight=parse_weight_or_none(
                        record["weight"], weight_unit, UNIT_REGISTRY.grams
                    ),
                    unformatted_measurements=record["unformatted_measurements"],
                    life_stage=parse_lifestage_or_none(record["life_stage"]),
                    testes_length=parse_measurement_or_none(
                        record["testes_length"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    testes_width=parse_measurement_or_none(
                        record["testes_width"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    embryo_count=parse_int_or_none(record["embryo_count"]),
                    embryo_count_left=parse_int_or_none(record["embryo_count_left"]),
                    embryo_count_right=parse_int_or_none(record["embryo_count_right"]),
                    crown_rump_length=parse_measurement_or_none(
                        record["crown_rump_length"],
                        distance_unit,
                        UNIT_REGISTRY.millimeters,
                    ),
                    scars=record["scars"],
                    reproductive_data=record["reproductive_data"],
                    source=(
                        models.DataSource.RANGES
                        if record["initials"]
                        else models.DataSource.ARCTOS
                    ),
                    ranges_date=ranges_date,
                    initials=record["initials"],
                )
            )
        except (
            ValueError,
            pint.UndefinedUnitError,
            pint.DimensionalityError,
            AssertionError,
        ) as e:
            invalid_records.append((record, e))

    return records, invalid_records


def transform_arctos_data(
    arctos_sheet: Iterable[dict[str, str | None]],
) -> list[models.PartialSpecimen]:
    results = []
    for raw_record in arctos_sheet:
        record = {
            key: (value.strip() or None) if value is not None else None
            for key, value in raw_record.items()
        }

        results.append(
            models.PartialSpecimen(
                guid=record["guid"],
                scientific_name=record["subspecies"] or record["species"],
                collectors=record["collectors"],
                collected_date=try_parse_date_or_none(record["ended_date"]),
                country=record["country"],
                state_prov=record["state_prov"],
                county=record["county"],
                spec_locality=record["spec_locality"],
                dec_lat=parse_float_or_none(record["dec_lat"]),
                dec_long=parse_float_or_none(record["dec_long"]),
                coordinate_uncertainty=parse_float_or_none(
                    record["coordinateuncertaintyinmeters"]
                ),
                sex=parse_sex_or_none(record["sex"]),
            )
        )
    return results


__all__ = [
    "GUID_PATTERN",
    "NULL_SENTINELS",
    "NUMERICAL_ATTRIBUTE_PATTERN",
    "POUNDS_OUNCE_PATTERN",
    "RESOURCE_CHECKED_PATTERN",
    "UNIT_REGISTRY",
    "clean_raw_value",
    "parse_float_or_none",
    "parse_guid",
    "parse_int_or_none",
    "parse_lifestage_or_none",
    "parse_measurement",
    "parse_measurement_or_none",
    "parse_resource_checked_or_none",
    "parse_sex_or_none",
    "parse_weight_or_none",
    "transform_arctos_data",
    "transform_horribilis",
    "try_parse_date_or_none",
]
