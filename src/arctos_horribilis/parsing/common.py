import datetime
import math
import re
from collections.abc import Mapping
from decimal import Decimal

import pint
from dateutil import parser

from arctos_horribilis.domain import models

UNIT_REGISTRY = pint.UnitRegistry(non_int_type=Decimal)

GUID_PATTERN = re.compile(r"(?=.{3,20}:[^:]+$)([A-Za-z]+:[A-Za-z]+):([^:]+)")

RESOURCE_CHECKED_PATTERN = re.compile(
    r"(?P<initials>[A-Z]{2,3}) (?P<date>(?:[0-9]{4}-[0-9]{2}-[0-9]{2}|[^,]*?[0-9]{4}))"
)

NUMERICAL_ATTRIBUTE_PATTERN = re.compile(
    r"(?:(?:(?:(?P<whole>[1-9][0-9]*) )?(?P<numerator>[1-9][0-9]*)/(?P<denominator>[1-9][0-9]*))|(?P<decimal>[0-9]+(?:\.[0-9]+)?))(?P<suffix>[^0-9\+\-\?]*)"
)

# e.g. "5 lbs 10 oz"
POUNDS_OUNCE_PATTERN = re.compile(r"(?P<pounds>[0-9]+) ?lbs? (?P<ounces>[0-9]+) ?oz")

NULL_SENTINELS = frozenset(
    {
        "",
        "not recorded",
        "?",
        "no recorded",
        "already in arctos",
        "no measurements",
        "not recoded",
        "no data",
        "null.",
        "select",
        "na",
    }
)

# Canonical column aliases shared across both the upload and horribilis workflows.
COMMON_COLUMN_ALIASES: dict[str, str] = {
    "mvz #": "mvz_num",
    "mvz#": "mvz_num",
    "mvz": "mvz_num",
    "collector": "collectors",
    "collectors": "collectors",
    "date": "collected_date",
    "sci name": "scientific_name",
    "scientific name": "scientific_name",
    "subspecies": "scientific_name",
    "total": "total_length",
    "total length": "total_length",
    "tail": "tail_length",
    "tail length": "tail_length",
    "hf": "hind_foot_with_claw",
    "hind foot with claw": "hind_foot_with_claw",
    "notch": "ear_from_notch",
    "crown": "ear_from_crown",
    "tragus": "tragus_length",
    "tragus length": "tragus_length",
    "forearm": "forearm_length",
    "forearm length": "forearm_length",
    "unit": "distance_unit",
    "distance_units": "distance_unit",
    "length_units": "distance_unit",
    "wt": "weight",
    "units": "weight_unit",
    "weight_units": "weight_unit",
    "life stage": "life_stage",
    "lifestage": "life_stage",
    "repro comments": "reproductive_data",
    "reproductive data": "reproductive_data",
    "testes l": "testes_length",
    "testis l": "testes_length",
    "testes w": "testes_width",
    "testes r": "testes_width",
    "testis w": "testes_width",
    "testis r": "testes_width",
    "emb count": "embryo_count",
    "embs l": "embryo_count_left",
    "embs r": "embryo_count_right",
    "emb cr": "crown_rump_length",
    "unformatted measurements": "unformatted_measurements",
    "initials": "initials",
    "tag checked? (or no tag available), initial here": "initials",
    "review needed": "review_needed",
}

# Full Horribilis SQLite CSV rename map (adds Arctos/legacy sheet metadata columns).
COLUMN_RENAME_MAP: dict[str, str] = {
    **COMMON_COLUMN_ALIASES,
    "catalognumberint": "mvz_num",
    "verbatim_date": "collected_date",
    "verbatim date": "collected_date",
    "collected date": "collected_date",
    "spec_locality": "locality",
    "specific locality": "locality",
    "ear": "ear_from_notch",
    "ear from notch": "ear_from_notch",
    "ear from crown": "ear_from_crown",
    "skin tag checked? (or no skin tag available)": "skin_checked",
    "catalog checked? (or no catalog available)": "catalog_checked",
}


def normalize_column_name(
    col: str,
    aliases: Mapping[str, str] = COLUMN_RENAME_MAP,
) -> str:
    lowered = col.strip().lower()
    return aliases.get(lowered, lowered)


def is_recorded(raw_value: object) -> bool:
    if raw_value is None:
        return False

    if isinstance(raw_value, float) and math.isnan(raw_value):
        return False

    return not (
        isinstance(raw_value, str) and raw_value.strip().lower() in NULL_SENTINELS
    )


def clean_raw_value(raw_value: str | None) -> str | None:
    if raw_value is None:
        return None

    value = raw_value.strip()
    if value.lower() in NULL_SENTINELS:
        return None
    return value


def parse_guid(raw_value: str) -> tuple[str, str]:
    matched = GUID_PATTERN.fullmatch(raw_value)
    if not matched:
        raise ValueError("Guid does not match valid Arctos format", raw_value)

    return matched.group(1), matched.group(2)


def try_parse_date_or_none(raw_value: str | None) -> datetime.date | None:
    if not raw_value:
        return None

    try:
        return parser.parse(raw_value).date()
    except (ValueError, OverflowError, TypeError):
        return None


def parse_resource_checked_or_none(
    raw_value: str | None,
) -> tuple[str | None, datetime.date | None]:
    if not raw_value:
        return None, None

    matched_iter = RESOURCE_CHECKED_PATTERN.finditer(raw_value)

    result: tuple[str | None, datetime.date | None] = (None, None)
    for matched in matched_iter:
        date = parser.parse(matched.group("date")).date()
        if not result[1] or result[1] < date:
            result = (matched.group("initials"), date)

    return result


def parse_measurement(
    raw_value: str,
    default_unit: pint.Unit,
    unit_registry: pint.UnitRegistry = UNIT_REGISTRY,
) -> pint.Quantity:
    matched = NUMERICAL_ATTRIBUTE_PATTERN.fullmatch(raw_value)
    if not matched:
        raise ValueError("Could not parse magnitude from raw_value", raw_value)

    if matched.group("decimal"):
        magnitude = Decimal(matched.group("decimal"))
    else:
        magnitude = Decimal(matched.group("whole") or 0) + (
            Decimal(matched.group("numerator")) / Decimal(matched.group("denominator"))
        )

    suffix = matched.group("suffix")
    try:
        unit = unit_registry.Unit(suffix) if suffix else default_unit
    except AssertionError as e:
        raise ValueError(
            f"Failed to parse unit suffix {suffix!r} from {raw_value!r}"
        ) from e
    return unit_registry.Quantity(magnitude, unit)


def parse_measurement_or_none(
    raw_value: str | None,
    default_unit: pint.Unit,
    to_unit: pint.Unit,
    unit_registry: pint.UnitRegistry = UNIT_REGISTRY,
) -> Decimal | None:
    if not raw_value:
        return None

    return (
        parse_measurement(raw_value, default_unit, unit_registry).to(to_unit).magnitude
    )


def parse_weight_or_none(
    raw_value: str | None,
    default_unit: pint.Unit,
    to_unit: pint.Unit,
    unit_registry: pint.UnitRegistry = UNIT_REGISTRY,
) -> Decimal | None:
    if not raw_value:
        return None

    matched = POUNDS_OUNCE_PATTERN.fullmatch(raw_value)
    if matched:
        return (
            (
                unit_registry.Quantity(
                    int(matched.group("pounds")), unit_registry.pounds
                )
                + unit_registry.Quantity(
                    int(matched.group("ounces")), unit_registry.ounces
                )
            )
            .to(to_unit)
            .magnitude
        )

    return (
        parse_measurement(raw_value, default_unit, unit_registry).to(to_unit).magnitude
    )


def parse_lifestage_or_none(raw_value: str | None) -> models.LifeStage | None:
    if not raw_value:
        return None

    return models.LifeStage.from_string(raw_value)


def parse_int_or_none(raw_value: str | None) -> int | None:
    if not raw_value:
        return None
    cleaned = raw_value.strip()
    return int(cleaned) if cleaned else None


def parse_float_or_none(raw_value: str | None) -> float | None:
    if not raw_value:
        return None
    cleaned = raw_value.strip()
    return float(cleaned) if cleaned else None


def parse_sex_or_none(raw_value: str | None) -> models.Sex | None:
    if not raw_value:
        return None
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    return models.Sex.from_string(cleaned)
