from __future__ import annotations

import dataclasses
from collections import Counter, defaultdict
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

from src.ranges import sheets
from src.ranges.specimen import ReviewNeededException, Specimen
from src.ranges.units import DistanceUnit, WeightUnit

REQUIRED_ARCTOS_COLUMNS = ("GUID", "ATTRIBUTE_TYPE", "ATTRIBUTE_VALUE")
IDENTIFIER_FALLBACK_KEYS = ("guid", "GUID", "mvz_num", "MVZ #", "MVZ#", "mvz")

AttributeKey = tuple[str, str]


@dataclasses.dataclass
class ParsedUploadResult:
    specimens: list[Specimen]
    review_needed: list[list[str]]
    warnings: list[str]


@dataclasses.dataclass
class ComparisonResult:
    attributes: list[dict]
    unitless_attributes: list[dict]
    failures: list[dict]
    skips: int
    errors: list[tuple[Exception, dict]]


@dataclasses.dataclass(frozen=True)
class AttributeValue:
    raw: str
    unit: str = ""

    @classmethod
    def from_attribute(cls, attribute: dict) -> AttributeValue:
        return cls(
            raw=str(attribute["attribute_value"]),
            unit=str(attribute.get("attribute_units") or "").strip(),
        )

    @classmethod
    def from_arctos_record(cls, record: dict) -> AttributeValue:
        return cls(
            raw=str(record.get("ATTRIBUTE_VALUE") or "").strip(),
            unit=str(record.get("ATTRIBUTE_UNITS") or "").strip(),
        )

    @property
    def text(self) -> str:
        return self.raw.strip()

    @property
    def normalized_unit(self) -> str:
        return _normalize_unit(self.unit)

    def format(self, *, include_unit: bool) -> str:
        if include_unit and self.text and self.unit:
            return f"{self.raw} {self.unit}".strip()
        return self.raw

    def matches(self, other: AttributeValue, *, has_units: bool) -> bool:
        if not has_units:
            return self.text == other.text

        if (
            self.normalized_unit
            and other.normalized_unit
            and self.normalized_unit != other.normalized_unit
        ):
            return False

        if not self.text or not other.text:
            return False

        try:
            return Decimal(self.text) == Decimal(other.text)
        except InvalidOperation:
            return self.text == other.text


def _normalize_key(guid: str, attribute_type: str) -> AttributeKey:
    return (guid.strip(), attribute_type.strip().lower())


def _normalize_unit(unit: str) -> str:
    cleaned = unit.strip().lower()
    if not cleaned:
        return ""
    for unit_cls in (DistanceUnit, WeightUnit):
        try:
            if (parsed := unit_cls.from_string(cleaned)) is not None:
                return parsed.value
        except ValueError:
            continue
    return cleaned


def _format_conflict(
    existing: list[AttributeValue],
    incoming: AttributeValue,
    *,
    has_units: bool,
) -> tuple[str, str]:
    show_units = (
        has_units
        and bool(incoming.normalized_unit)
        and any(
            val.normalized_unit not in ("", incoming.normalized_unit)
            for val in existing
        )
    )
    existing_parts = [val.format(include_unit=show_units) for val in existing]
    existing_display = ", ".join(part for part in existing_parts if part)
    return existing_display, incoming.format(include_unit=show_units)


def _extract_record_identifier(raw_record: dict) -> str:
    for key in IDENTIFIER_FALLBACK_KEYS:
        val = raw_record.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return ""


def _find_duplicate_guids(specimens: Iterable[Specimen]) -> dict[str, int]:
    counts = Counter(specimen.guid.strip() for specimen in specimens)
    return {guid: count for guid, count in counts.items() if count > 1}


def find_missing_arctos_columns(columns: Iterable[str]) -> list[str]:
    present = set(columns)
    return [col for col in REQUIRED_ARCTOS_COLUMNS if col not in present]


def parse_upload_sheet(accession_data: list[dict]) -> ParsedUploadResult:
    warnings: list[str] = []

    if not accession_data:
        warnings.append("The uploaded sheet is empty")
        return ParsedUploadResult(specimens=[], review_needed=[], warnings=warnings)

    missing_columns = sheets.verify_columns_exist(accession_data[0].keys())
    if missing_columns:
        warnings.append(f"Missing columns in Uploaded File: {missing_columns}")

    review_needed: list[list[str]] = []
    parsed_specimens: list[Specimen] = []
    for raw_record in accession_data:
        try:
            parsed_specimens.append(Specimen.from_raw_record(raw_record))
        except (ValueError, TypeError, KeyError, ReviewNeededException) as ex:
            review_needed.append([_extract_record_identifier(raw_record), str(ex)])

    duplicate_guids = _find_duplicate_guids(parsed_specimens)
    for guid, count in duplicate_guids.items():
        review_needed.append(
            [guid, f"Duplicate record in uploaded sheet ({count} rows)"]
        )

    specimens = [
        specimen
        for specimen in parsed_specimens
        if specimen.initials and specimen.guid.strip() not in duplicate_guids
    ]

    return ParsedUploadResult(
        specimens=specimens,
        review_needed=review_needed,
        warnings=warnings,
    )


def _build_arctos_lookup(
    arctos_data: Iterable[dict],
) -> dict[AttributeKey, list[AttributeValue]]:
    lookup: dict[AttributeKey, list[AttributeValue]] = defaultdict(list)
    for record in arctos_data:
        key = _normalize_key(
            str(record.get("GUID") or ""),
            str(record.get("ATTRIBUTE_TYPE") or ""),
        )
        lookup[key].append(AttributeValue.from_arctos_record(record))
    return lookup


def _find_conflict(
    attribute: dict,
    arctos_values: list[AttributeValue],
    *,
    has_units: bool,
) -> dict | None:
    """Return a conflict dict if attribute disagrees with Arctos, else None."""
    sheet_value = AttributeValue.from_attribute(attribute)
    if any(
        existing.matches(sheet_value, has_units=has_units)
        for existing in arctos_values
    ):
        return None

    arctos_display, sheet_display = _format_conflict(
        arctos_values, sheet_value, has_units=has_units
    )
    return {
        "guid": attribute["guid"],
        "type": attribute["attribute_type"],
        "arctos_value": arctos_display,
        "sheet_value": sheet_display,
    }


def compare_with_arctos(
    specimens: list[Specimen],
    arctos_data: list[dict],
) -> ComparisonResult:
    arctos_lookup = _build_arctos_lookup(arctos_data)
    duplicate_guids = _find_duplicate_guids(specimens)

    unit_to_upload: list[dict] = []
    unitless_to_upload: list[dict] = []
    failures: list[dict] = [
        {
            "guid": guid,
            "type": "record",
            "arctos_value": f"duplicate in sheet ({count} rows)",
            "sheet_value": "",
        }
        for guid, count in duplicate_guids.items()
    ]
    errors: list[tuple[Exception, dict]] = []
    skips = 0

    for specimen in specimens:
        if specimen.guid.strip() in duplicate_guids:
            continue

        try:
            specimen_unit, specimen_unitless = specimen.export_attributes()

            for attr in specimen_unit:
                existing = arctos_lookup.get(
                    _normalize_key(attr["guid"], attr["attribute_type"])
                )
                if not existing:
                    unit_to_upload.append(attr)
                    continue
                conflict = _find_conflict(attr, existing, has_units=True)
                if conflict:
                    failures.append(conflict)
                else:
                    skips += 1

            for attr in specimen_unitless:
                existing = arctos_lookup.get(
                    _normalize_key(attr["guid"], attr["attribute_type"])
                )
                if not existing:
                    unitless_to_upload.append(attr)
                    continue
                conflict = _find_conflict(attr, existing, has_units=False)
                if conflict:
                    failures.append(conflict)
                else:
                    skips += 1
        except (ValueError, TypeError, KeyError) as ex:
            errors.append((ex, specimen.to_dict()))

    return ComparisonResult(
        attributes=unit_to_upload,
        unitless_attributes=unitless_to_upload,
        failures=failures,
        skips=skips,
        errors=errors,
    )
