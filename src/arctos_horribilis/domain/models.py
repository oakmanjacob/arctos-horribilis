import dataclasses
import datetime
import enum
import re
from decimal import Decimal
from typing import Self


class ReviewNeededException(Exception):
    """Raised when a specimen record is flagged for manual review."""


class LifeStage(enum.StrEnum):
    ADULT = "adult"
    SUBADULT = "subadult"
    JUVENILE = "juvenile"
    EMBRYO = "embryo"
    VIEW_DOCUMENTATION = "* View Documentation"

    @classmethod
    def from_string(cls, life_stage: str) -> Self:
        cleaned = life_stage.strip(". ").lower()

        if cleaned in {"adult", "ad", "young adult"}:
            return cls.ADULT

        if cleaned in {"subadult", "immature", "imm", "im", "yg", "yng"}:
            return cls.SUBADULT

        if cleaned in {"juvenile", "juv", "jv", "j"}:
            return cls.JUVENILE

        if cleaned in {"embryo", "emb"}:
            return cls.EMBRYO

        if cleaned == "* view documentation":
            return cls.VIEW_DOCUMENTATION

        raise ValueError("Invalid lifestage value: ", cleaned)

    @classmethod
    def parse(cls, life_stage: str) -> Self:
        return cls.from_string(life_stage)


class Sex(enum.StrEnum):
    FEMALE = "female"
    MALE = "male"
    INTERSEX = "intersex"
    UNKNOWN = "unknown"

    @classmethod
    def from_string(cls, raw_value: str) -> Self:
        cleaned = raw_value.strip().lower()
        if cleaned.endswith("?") or cleaned == "hermaphrodite":
            return cls.UNKNOWN
        return cls(cleaned)


class DataSource(enum.StrEnum):
    RANGES = "ranges"
    ARCTOS = "arctos"


class WeightUnit(enum.StrEnum):
    GRAMS = "g"
    KILOGRAMS = "kg"
    OUNCES = "oz"
    POUNDS = "lb"

    GRAMS_ALIAS = enum.nonmember(("g", "gm", "gms", "grams"))
    KILOGRAMS_ALIAS = enum.nonmember(("kg", "kgs", "kilograms"))
    OUNCES_ALIAS = enum.nonmember(("oz", "ounces"))
    POUNDS_ALIAS = enum.nonmember(("lb", "lbs", "pounds"))

    REGEX_ALIAS_MATCH = enum.nonmember(
        re.compile(
            r"^(.*?[0-9\s])\s*("
            + "|".join(GRAMS_ALIAS + KILOGRAMS_ALIAS + OUNCES_ALIAS + POUNDS_ALIAS)
            + r")$",
            re.IGNORECASE,
        )
    )

    @classmethod
    def from_string(cls, value: str | None) -> Self | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Could not parse weight unit from value", value)

        cleaned = value.strip().lower()
        if cleaned in cls.GRAMS_ALIAS:
            return cls.GRAMS
        if cleaned in cls.KILOGRAMS_ALIAS:
            return cls.KILOGRAMS
        if cleaned in cls.OUNCES_ALIAS:
            return cls.OUNCES
        if cleaned in cls.POUNDS_ALIAS:
            return cls.POUNDS
        raise ValueError("Could not parse weight unit from value", value)

    @classmethod
    def split_value(cls, value: str | None) -> tuple[str, Self | None]:
        if value is None:
            raise ValueError("Cannot split None value")

        matched = cls.REGEX_ALIAS_MATCH.match(value.strip())
        if matched is None:
            return value.strip(), None

        value_cleaned = matched.group(1).strip()
        extracted_unit = matched.group(2).strip()
        return value_cleaned, cls.from_string(extracted_unit)


class DistanceUnit(enum.StrEnum):
    INCHES = "in"
    MILLIMETERS = "mm"
    CENTIMETERS = "cm"

    INCHES_ALIAS = enum.nonmember(("in", "in.", "inches", "inch"))
    REGEX_ALIAS_MATCH = enum.nonmember(
        re.compile(r"^(.*?[0-9\s])\s*(mm|cm|in\.?|inches|inch)$", re.IGNORECASE)
    )

    @classmethod
    def from_string(cls, value: str | None) -> Self | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Could not parse distance unit from value", value)

        cleaned = value.strip().lower()
        if cleaned in cls.INCHES_ALIAS:
            return cls.INCHES
        if cleaned == "mm":
            return cls.MILLIMETERS
        if cleaned == "cm":
            return cls.CENTIMETERS
        raise ValueError("Could not parse distance unit from value", value)

    @classmethod
    def split_value(cls, value: str | None) -> tuple[str, Self | None]:
        if value is None:
            raise ValueError("Cannot split None value")

        matched = cls.REGEX_ALIAS_MATCH.match(value.strip())
        if matched is None:
            return value.strip(), None

        value_cleaned = matched.group(1).strip()
        extracted_unit = matched.group(2).strip()
        return value_cleaned, cls.from_string(extracted_unit)


@dataclasses.dataclass(frozen=True)
class Measurement:
    """A parsed measurement retaining original value, unit, and optional remark."""

    value: Decimal | None = None
    unit: DistanceUnit | WeightUnit | None = None
    remark: str | None = None


@dataclasses.dataclass
class MetricSpecimen:
    # Length measurements are stored in mm
    # Mass measurements are stored in g

    guid: str
    scientific_name: str | None
    collectors: str | None
    collected_date: datetime.date | None

    country: str | None
    state_prov: str | None
    county: str | None
    spec_locality: str | None
    dec_lat: float | None
    dec_long: float | None
    coordinate_uncertainty: float | None

    sex: Sex | None
    total_length: Decimal | float | None
    tail_length: Decimal | float | None
    hind_foot_with_claw: Decimal | float | None
    ear_from_notch: Decimal | float | None
    ear_from_crown: Decimal | float | None
    tragus_length: Decimal | float | None
    forearm_length: Decimal | float | None
    weight: Decimal | float | None
    unformatted_measurements: str | None

    life_stage: LifeStage | None
    testes_length: Decimal | float | None
    testes_width: Decimal | float | None
    embryo_count: int | None
    embryo_count_left: int | None
    embryo_count_right: int | None
    crown_rump_length: Decimal | float | None
    scars: str | None
    reproductive_data: str | None

    source: DataSource
    ranges_date: datetime.date | None
    initials: str | None


@dataclasses.dataclass
class PartialSpecimen:
    guid: str
    scientific_name: str | None
    collectors: str | None
    collected_date: datetime.date | None

    country: str | None
    state_prov: str | None
    county: str | None
    spec_locality: str | None
    dec_lat: float | None
    dec_long: float | None
    coordinate_uncertainty: float | None

    sex: Sex | None
