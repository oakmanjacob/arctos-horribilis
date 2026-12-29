import logging
import re
from collections.abc import Iterable, Mapping
from decimal import Decimal, InvalidOperation

from arctos_horribilis.domain.models import (
    DistanceUnit,
    LifeStage,
    Measurement,
    WeightUnit,
)
from arctos_horribilis.parsing.common import (
    COMMON_COLUMN_ALIASES,
    is_recorded,
    normalize_column_name,
    parse_guid,
)

logger = logging.getLogger(__name__)

UPLOAD_REQUIRED_COLUMNS: tuple[str, ...] = (
    "scientific_name",
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "distance_unit",
    "weight",
    "weight_unit",
    "reproductive_data",
    "initials",
)

UPLOAD_RECORD_COLUMNS: tuple[str, ...] = (
    "guid",
    "mvz_num",
    "collectors",
    "scientific_name",
    "collected_date",
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "ear",
    "ear_from_notch",
    "ear_from_crown",
    "tragus_length",
    "forearm_length",
    "distance_unit",
    "weight",
    "weight_unit",
    "life_stage",
    "reproductive_data",
    "testes_length",
    "testes_width",
    "embryo_count",
    "embryo_count_left",
    "embryo_count_right",
    "crown_rump_length",
    "scars",
    "unformatted_measurements",
    "initials",
    "review_needed",
)


def verify_columns_exist(columns: Iterable[str]) -> list[str]:
    present = {
        normalize_column_name(col, aliases=COMMON_COLUMN_ALIASES) for col in columns
    }
    return [col for col in UPLOAD_REQUIRED_COLUMNS if col not in present]


def extract_record(raw_record: Mapping[str, object]) -> dict[str, str | None]:
    record: dict[str, str | None] = {col: None for col in UPLOAD_RECORD_COLUMNS}
    found_columns: set[str] = set()

    for raw_key, raw_value in raw_record.items():
        if raw_key is None:
            continue
        canonical = normalize_column_name(raw_key, aliases=COMMON_COLUMN_ALIASES)
        if canonical not in record:
            continue

        cleaned = raw_value.strip() if isinstance(raw_value, str) else raw_value
        parsed_value = str(cleaned) if is_recorded(cleaned) else None

        if (
            canonical in found_columns
            and record[canonical] is not None
            and parsed_value is not None
            and record[canonical] != parsed_value
        ):
            raise ValueError(
                f"Conflicting values for {canonical}",
                record[canonical],
                parsed_value,
                raw_record,
            )

        if canonical not in found_columns or record[canonical] is None:
            record[canonical] = parsed_value
        found_columns.add(canonical)

    for required in UPLOAD_REQUIRED_COLUMNS:
        if required not in found_columns:
            raise ValueError("Could not find field", required, raw_record)

    if record["ear_from_notch"] is None:
        record["ear_from_notch"] = record["ear"]

    if record["ear"] is not None and record["ear_from_notch"] != record["ear"]:
        raise ValueError(
            "Ear and Notch column mismatched",
            record["ear"],
            record["ear_from_notch"],
            raw_record,
        )

    if (
        "ear" not in found_columns
        and "ear_from_notch" not in found_columns
        and "ear_from_crown" not in found_columns
    ):
        raise ValueError("Could not find any column for ear measurements", raw_record)

    return record


def parse_numerical_attribute(
    raw_value: str | None,
    unit: DistanceUnit | WeightUnit | None,
    default: DistanceUnit | WeightUnit,
) -> Measurement:
    if raw_value is None:
        return Measurement()

    if isinstance(default, DistanceUnit):
        value_cleaned, extracted_unit = DistanceUnit.split_value(raw_value)
    elif isinstance(default, WeightUnit):
        value_cleaned, extracted_unit = WeightUnit.split_value(raw_value)
    else:
        raise TypeError("Invalid default value type")

    matched = re.match(r"(?:([0-9]+) )?([0-9]+)/([1-9][0-9]*)", value_cleaned)

    value: Decimal | None = None
    remark: str | None = None
    try:
        if matched:
            remark = value_cleaned
            value = Decimal(matched.group(1) or 0) + (
                Decimal(matched.group(2)) / Decimal(matched.group(3))
            ).quantize(Decimal("0.01"), rounding="ROUND_HALF_EVEN")
        else:
            value = Decimal(value_cleaned)
    except InvalidOperation:
        remark = raw_value

    if extracted_unit is not None and unit is not None and extracted_unit != unit:
        logger.warning(
            "Unit mismatch for %r: parsed %s vs sheet unit %s (default %s)",
            value_cleaned,
            extracted_unit,
            unit,
            default,
        )

    if extracted_unit is None:
        extracted_unit = unit or default

    return Measurement(value=value, unit=extracted_unit, remark=remark)


def parse_integer_attribute(raw_value: str | None) -> tuple[int | None, str | None]:
    if raw_value is None:
        return None, None

    value = None
    remarks = None
    try:
        value = int(raw_value.strip())
    except ValueError:
        remarks = raw_value

    return value, remarks


def parse_life_stage(raw_value: str | None) -> tuple[LifeStage | None, str | None]:
    if raw_value is None:
        return None, None

    life_stage = LifeStage.parse(raw_value)
    remarks = ""

    if life_stage.value != raw_value:
        remarks = f'Originally reported as "{raw_value}" - TTA'

    return life_stage, remarks


__all__ = [
    "LifeStage",
    "UPLOAD_RECORD_COLUMNS",
    "UPLOAD_REQUIRED_COLUMNS",
    "extract_record",
    "is_recorded",
    "parse_guid",
    "parse_integer_attribute",
    "parse_life_stage",
    "parse_numerical_attribute",
    "verify_columns_exist",
]
