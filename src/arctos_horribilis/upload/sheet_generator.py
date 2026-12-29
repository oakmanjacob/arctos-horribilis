from __future__ import annotations

import dataclasses
import unicodedata
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import MappingProxyType

MAPPING: Mapping[str, str] = MappingProxyType(
    {
        "guid": "GUID",
        "scientific_name": "SUBSPECIES",
        "collectors": "COLLECTORS",
        "country": "COUNTRY",
        "state_prov": "STATE_PROV",
        "county": "COUNTY",
        "spec_locality": "SPEC_LOCALITY",
        "sex": "SEX",
        "parts": "PARTS",
        "date": "ENDED_DATE",
        "total_length": "TOTALLENGTH_VALUE",
        "tail_length": "TAILLENGTH_VALUE",
        "hind_foot_with_claw": "HINDFOOTWITHCLAW_VALUE",
        "ear_from_notch": "EARFROMNOTCH_VALUE",
        "ear_from_crown": "EARFROMCROWN_VALUE",
        "tragus_length": "TRAGUSLENGTH_VALUE",
        "forearm_length": "FOREARMLENGTH_VALUE",
        "weight": "WEIGHT_VALUE",
        "weight_units": "WEIGHT_UNITS",
        "life_stage": "LIFESTAGE_VALUE",
        "reproductive_data": "REPRODUCTIVEDATA_VALUE",
        "crown_rump_length": "CROWNRUMPLENGTH_VALUE",
        "unformatted_measurements": "UNFORMATTEDMEASUREMENTS_VALUE",
    }
)

FIELD_FALLBACKS: Mapping[str, str] = MappingProxyType(
    {
        "scientific_name": "SPECIES",
        "sex": "SEX_VALUE",
    }
)

LENGTH_UNIT_COLUMNS: Mapping[str, str] = MappingProxyType(
    {
        "tail_length": "TAILLENGTH_UNITS",
        "total_length": "TOTALLENGTH_UNITS",
        "hind_foot_with_claw": "HINDFOOTWITHCLAW_UNITS",
        "ear_from_notch": "EARFROMNOTCH_UNITS",
        "ear_from_crown": "EARFROMCROWN_UNITS",
        "crown_rump_length": "CROWNRUMPLENGTH_UNITS",
        "tragus_length": "TRAGUSLENGTH_UNITS",
        "forearm_length": "FOREARMLENGTH_UNITS",
    }
)

# NOTE: Update SORT_FIELDS if any sorting key columns are renamed.
BASE_FIELD_NAMES: tuple[str, ...] = (
    "guid",
    "scientific_name",
    "collectors",
    "country",
    "state_prov",
    "county",
    "spec_locality",
    "date",
    "sex",
    "parts",
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "ear_from_notch",
    "ear_from_crown",
    "length_units",
    "weight",
    "weight_units",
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
    "month",
    "year",
    "review_needed",
)

BAT_EXTRA_FIELDS: tuple[str, ...] = ("tragus_length", "forearm_length")

# Non-free-text fields where a comma indicates multiple Arctos attribute values.
MULTI_VALUE_FIELDS: frozenset[str] = frozenset(
    {
        "total_length",
        "tail_length",
        "hind_foot_with_claw",
        "ear_from_notch",
        "ear_from_crown",
        "tragus_length",
        "forearm_length",
        "weight",
        "weight_units",
        "crown_rump_length",
        "life_stage",
    }
)

SORT_FIELDS: tuple[str, ...] = (
    "scientific_name",
    "country",
    "state_prov",
    "county",
    "spec_locality",
    "guid",
)

RANGES_COUNTRIES: frozenset[str] = frozenset({"United States", "Mexico", "Canada"})

STATE_PROV_RANGES: frozenset[str] = frozenset(
    {
        "Alaska",
        "Alberta",
        "Arizona",
        "Arkansas",
        "British Columbia",
        "California",
        "Colorado",
        "Idaho",
        "Illinois",
        "Kansas",
        "Mexico",
        "Michigan",
        "Montana",
        "Nebraska",
        "New Mexico",
        "North Dakota",
        "Nevada",
        "Oklahoma",
        "Oregon",
        "Saskatchewan",
        "South Dakota",
        "Texas",
        "Utah",
        "Washington",
        "Wyoming",
        "Aguascalientes",
        "Baja California",
        "Baja California Sur",
        "Campeche",
        "Chiapas",
        "Chihuahua",
        "Ciudad de Mexico",
        "Coahuila",
        "Colima",
        "Distrito Federal",
        "Durango",
        "Guanajuato",
        "Guerrero",
        "Hidalgo",
        "Jalisco",
        "Mexico City",
        "Michoacan",
        "Morelos",
        "Nayarit",
        "Nuevo Leon",
        "Oaxaca",
        "Puebla",
        "Queretaro",
        "Quintana Roo",
        "San Luis Potosi",
        "Sinaloa",
        "Sonora",
        "Tabasco",
        "Tamaulipas",
        "Tlaxcala",
        "Veracruz",
        "Yucatan",
        "Yukon",
        "Zacatecas",
    }
)


@dataclasses.dataclass(frozen=True)
class MultiValueIssue:
    guid: str
    field: str
    value: str
    reason: str


def _normalize_header(column_name: str) -> str:
    return column_name.strip().upper()


def _normalize_row(row: Mapping[str, str | None]) -> dict[str, str]:
    normalized: dict[str, str] = {}
    for raw_key, raw_value in row.items():
        if raw_key is None:
            continue
        key = _normalize_header(str(raw_key))
        value = "" if raw_value is None else str(raw_value)
        if key not in normalized or not normalized[key]:
            normalized[key] = value
    return normalized


def _strip_accents(value: str) -> str:
    return "".join(
        ch
        for ch in unicodedata.normalize("NFKD", value.strip())
        if not unicodedata.combining(ch)
    )


def _get_field_value(normalized_row: Mapping[str, str], field: str) -> str:
    value = normalized_row.get(MAPPING[field], "")
    if not value.strip() and field in FIELD_FALLBACKS:
        return normalized_row.get(FIELD_FALLBACKS[field], "")
    return value


def _collect_row_multi_value_issues(
    normalized_row: Mapping[str, str],
    field_names: tuple[str, ...],
    length_unit_columns: Mapping[str, str],
) -> list[MultiValueIssue]:
    guid = normalized_row.get("GUID", "").strip()
    issues: list[MultiValueIssue] = []
    flagged_fields: set[str] = set()

    for field in field_names:
        if field not in MULTI_VALUE_FIELDS:
            continue
        raw_val = _get_field_value(normalized_row, field)
        if "," in raw_val:
            flagged_fields.add(field)
            issues.append(
                MultiValueIssue(
                    guid=guid,
                    field=field,
                    value=raw_val,
                    reason=(
                        "Multiple comma-separated units"
                        if field == "weight_units"
                        else "Multiple comma-separated values"
                    ),
                )
            )

    distinct_length_units: dict[str, str] = {}
    for field, unit_col in length_unit_columns.items():
        raw_unit = normalized_row.get(unit_col, "").strip()
        if not raw_unit:
            continue
        if "," in raw_unit and field not in flagged_fields:
            issues.append(
                MultiValueIssue(
                    guid=guid,
                    field=unit_col.lower(),
                    value=raw_unit,
                    reason="Multiple comma-separated units",
                )
            )
        for token in raw_unit.split(","):
            cleaned = token.strip()
            if cleaned:
                distinct_length_units.setdefault(cleaned.lower(), cleaned)

    if len(distinct_length_units) > 1:
        issues.append(
            MultiValueIssue(
                guid=guid,
                field="length_units",
                value=", ".join(distinct_length_units.values()),
                reason="Multiple differing length units",
            )
        )

    return issues


def get_field_names(is_bat: bool = False) -> tuple[str, ...]:
    if not is_bat:
        return BASE_FIELD_NAMES
    insertion_index = BASE_FIELD_NAMES.index("length_units")
    return (
        BASE_FIELD_NAMES[:insertion_index]
        + BAT_EXTRA_FIELDS
        + BASE_FIELD_NAMES[insertion_index:]
    )


def has_guid_column(columns: Iterable[str]) -> bool:
    return "GUID" in {_normalize_header(col) for col in columns}


def find_missing_fields(
    columns: Iterable[str],
    *,
    is_bat: bool = False,
) -> list[str]:
    present = {_normalize_header(col) for col in columns}
    active_fields = set(get_field_names(is_bat=is_bat))
    missing = [
        source_col
        for field, source_col in MAPPING.items()
        if field in active_fields
        and source_col not in present
        and FIELD_FALLBACKS.get(field) not in present
    ]
    length_unit_cols = {
        unit_col
        for field, unit_col in LENGTH_UNIT_COLUMNS.items()
        if field in active_fields
    }
    if not (length_unit_cols & present):
        missing.append("length units (*_UNITS)")
    return missing


def normalize_sheet_name(file_name: str) -> str:
    return Path(file_name).stem.replace(" ", "_").lower()


def is_in_ranges_area(country: str, state_prov: str) -> bool:
    return (
        _strip_accents(country) in RANGES_COUNTRIES
        and _strip_accents(state_prov) in STATE_PROV_RANGES
    )


def filter_ranges_area(
    rows: Iterable[Mapping[str, str | None]],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    in_ranges_rows: list[dict[str, str]] = []
    non_ranges_rows: list[dict[str, str]] = []

    for raw_row in rows:
        normalized_row = _normalize_row(raw_row)
        if is_in_ranges_area(
            normalized_row.get("COUNTRY", ""),
            normalized_row.get("STATE_PROV", ""),
        ):
            in_ranges_rows.append(normalized_row)
        else:
            non_ranges_rows.append(normalized_row)

    return in_ranges_rows, non_ranges_rows


def filter_multi_value_rows(
    rows: Iterable[Mapping[str, str | None]],
    *,
    is_bat: bool = False,
) -> tuple[list[dict[str, str]], list[MultiValueIssue]]:
    field_names = get_field_names(is_bat=is_bat)
    length_unit_columns = {
        field: unit_col
        for field, unit_col in LENGTH_UNIT_COLUMNS.items()
        if field in field_names
    }
    clean_rows: list[dict[str, str]] = []
    issues: list[MultiValueIssue] = []

    for raw_row in rows:
        normalized_row = _normalize_row(raw_row)
        row_issues = _collect_row_multi_value_issues(
            normalized_row,
            field_names,
            length_unit_columns,
        )
        if row_issues:
            issues.extend(row_issues)
        else:
            clean_rows.append(normalized_row)

    return clean_rows, issues


def generate_sheet(
    rows: Iterable[Mapping[str, str | None]],
    *,
    is_bat: bool = False,
    sort: bool = True,
) -> list[dict[str, str]]:
    field_names = get_field_names(is_bat=is_bat)
    length_unit_cols = [
        unit_col
        for field, unit_col in LENGTH_UNIT_COLUMNS.items()
        if field in field_names
    ]
    output_rows: list[dict[str, str]] = []

    for raw_row in rows:
        normalized_row = _normalize_row(raw_row)
        output_row = {
            field: (
                _get_field_value(normalized_row, field) if field in MAPPING else ""
            )
            for field in field_names
        }
        output_row["length_units"] = next(
            (
                val
                for col in length_unit_cols
                if (val := normalized_row.get(col, "").strip())
            ),
            "",
        )

        output_rows.append(output_row)

    if sort:
        output_rows.sort(key=lambda row: tuple(row[field] for field in SORT_FIELDS))
    return output_rows
