from __future__ import annotations

import dataclasses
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
        "parts": "PARTS",
        "date": "ENDED_DATE",
        "total_length": "TOTALLENGTH_VALUE",
        "tail_length": "TAILLENGTH_VALUE",
        "hind_foot_with_claw": "HINDFOOTWITHCLAW_VALUE",
        "ear_from_notch": "EARFROMNOTCH_VALUE",
        "ear_from_crown": "EARFROMCROWN_VALUE",
        "tragus_length": "TRAGUSLENGTH_VALUE",
        "forearm_length": "FOREARMLENGTH_VALUE",
        "length_units": "TAILLENGTH_UNITS",
        "weight": "WEIGHT_VALUE",
        "weight_units": "WEIGHT_UNITS",
        "life_stage": "LIFESTAGE_VALUE",
        "reproductive_data": "REPRODUCTIVEDATA_VALUE",
        "unformatted_measurements": "UNFORMATTEDMEASUREMENTS_VALUE",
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
        "Coahuila",
        "Colima",
        "Durango",
        "Guanajuato",
        "Guerrero",
        "Hidalgo",
        "Jalisco",
        "México",
        "México City",
        "Mexico City",
        "Michoacán",
        "Michoacan",
        "Morelos",
        "Nayarit",
        "Nuevo León",
        "Nuevo Leon",
        "Oaxaca",
        "Puebla",
        "Querétaro",
        "Queretaro",
        "Quintana Roo",
        "Sinaloa",
        "Sonora",
        "San Luis Potosi",
        "Tamaulipas",
        "Tlaxcala",
        "Veracruz",
        "Yucatán",
        "Yucatan",
        "Yukon",
        "Zacatecas",
    }
)


@dataclasses.dataclass(frozen=True)
class GeneratedSheet:
    field_names: tuple[str, ...]
    in_ranges_rows: list[dict[str, str]]
    non_ranges_rows: list[dict[str, str]]


def get_field_names(is_bat: bool = False) -> tuple[str, ...]:
    if not is_bat:
        return BASE_FIELD_NAMES
    insertion_index = BASE_FIELD_NAMES.index("length_units")
    return (
        BASE_FIELD_NAMES[:insertion_index]
        + BAT_EXTRA_FIELDS
        + BASE_FIELD_NAMES[insertion_index:]
    )


def find_missing_fields(columns: Iterable[str]) -> list[str]:
    present = set(columns)
    return [value for value in MAPPING.values() if value not in present]


def normalize_sheet_name(file_name: str) -> str:
    return Path(file_name).stem.replace(" ", "_").lower()


def is_in_ranges_area(country: str, state_prov: str) -> bool:
    return country in RANGES_COUNTRIES and state_prov in STATE_PROV_RANGES


def generate_sheet(
    rows: Iterable[Mapping[str, str | None]],
    *,
    is_bat: bool = False,
) -> GeneratedSheet:
    field_names = get_field_names(is_bat=is_bat)
    in_ranges_rows: list[dict[str, str]] = []
    non_ranges_rows: list[dict[str, str]] = []

    for row in rows:
        output_row = {
            field: (row.get(MAPPING[field]) or "" if field in MAPPING else "")
            for field in field_names
        }

        if not output_row["scientific_name"] and "SPECIES" in row:
            output_row["scientific_name"] = row.get("SPECIES") or ""

        if is_in_ranges_area(output_row["country"], output_row["state_prov"]):
            in_ranges_rows.append(output_row)
        else:
            non_ranges_rows.append(output_row)

    return GeneratedSheet(
        field_names=field_names,
        in_ranges_rows=in_ranges_rows,
        non_ranges_rows=non_ranges_rows,
    )


def sort_rows(rows: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(rows, key=lambda row: tuple(row[field] for field in SORT_FIELDS))


def build_output_rows(
    generated: GeneratedSheet,
    *,
    include_non_ranges: bool = False,
) -> list[dict[str, str]]:
    combined = list(generated.in_ranges_rows)
    if include_non_ranges:
        combined.extend(generated.non_ranges_rows)
    return sort_rows(combined)
