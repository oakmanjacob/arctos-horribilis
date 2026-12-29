import csv
from pathlib import Path

from arctos_horribilis.parsing import COLUMN_RENAME_MAP, normalize_column_name

REQUIRED_COLUMNS = [
    "scientific_name",
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "ear_from_notch",
    "ear_from_crown",
    "distance_unit",
    "weight",
    "weight_unit",
    "reproductive_data",
]

EXPORT_COLUMNS = [
    "guid",
    "mvz_num",
    "scientific_name",
    "collectors",
    "collected_date",
    "country",
    "state_prov",
    "county",
    "locality",
    "latitude",
    "longitude",
    "uncertainty",
    "sex",
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "ear_from_notch",
    "ear_from_crown",
    "tragus_length",
    "forearm_length",
    "distance_unit",
    "weight",
    "weight_unit",
    "life_stage",
    "reproductive_data",
    "crown_rump_length",
    "testes_length",
    "testes_width",
    "embryo_count",
    "embryo_count_left",
    "embryo_count_right",
    "scars",
    "unformatted_measurements",
    "day",
    "month",
    "year",
    "initials",
    "skin_checked",
    "catalog_checked",
    "review_needed",
]


def extract_ranges_csv(file_path: str | Path) -> list[dict[str, str | None]]:
    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        raw_fieldnames = reader.fieldnames or []
        renamed_fieldnames = [normalize_column_name(col) for col in raw_fieldnames]

        missing_columns = []

        if "guid" not in renamed_fieldnames and "mvz_num" not in renamed_fieldnames:
            missing_columns.extend(["guid", "mvz_num"])

        if (
            "skin_checked" not in renamed_fieldnames
            and "catalog_checked" not in renamed_fieldnames
            and "initials" not in renamed_fieldnames
        ):
            missing_columns.extend(["skin_checked", "catalog_checked"])

        missing_columns.extend(
            column for column in REQUIRED_COLUMNS if column not in renamed_fieldnames
        )

        if missing_columns:
            raise ValueError(
                f"Missing required columns: {missing_columns} in {file_path}"
            )

        export_only_columns = [
            col for col in EXPORT_COLUMNS if col not in renamed_fieldnames
        ]

        rows = []
        for raw_row in reader:
            row: dict[str, str | None] = {
                normalize_column_name(k): v
                for k, v in raw_row.items()
                if k is not None
            }
            for column in export_only_columns:
                row[column] = None
            rows.append(row)

        return rows


ARCTOS_REQUIRED_COLUMNS = frozenset(
    {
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
    }
)


def extract_arctos_csv(file_path: str | Path) -> list[dict[str, str | None]]:
    with open(file_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        raw_fieldnames = [col.strip().lower() for col in (reader.fieldnames or [])]

        missing_columns = [
            column for column in ARCTOS_REQUIRED_COLUMNS if column not in raw_fieldnames
        ]

        if missing_columns:
            raise ValueError(f"Missing required columns: {sorted(missing_columns)}")

        return [
            {k.strip().lower(): v for k, v in raw_row.items() if k is not None}
            for raw_row in reader
        ]


__all__ = [
    "ARCTOS_REQUIRED_COLUMNS",
    "COLUMN_RENAME_MAP",
    "EXPORT_COLUMNS",
    "REQUIRED_COLUMNS",
    "extract_arctos_csv",
    "extract_ranges_csv",
]
