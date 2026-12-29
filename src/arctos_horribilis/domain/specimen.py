import dataclasses
from typing import Self

from arctos_horribilis.domain.models import (
    DistanceUnit,
    LifeStage,
    Measurement,
    ReviewNeededException,
    WeightUnit,
)
from arctos_horribilis.parsing import sheets


@dataclasses.dataclass
class Specimen:
    guid: str
    scientific_name: str | None
    collectors: str | None
    collected_date: str | None

    total_length: Measurement
    tail_length: Measurement
    hind_foot_with_claw: Measurement
    ear_from_notch: Measurement
    ear_from_crown: Measurement
    tragus_length: Measurement
    forearm_length: Measurement
    weight: Measurement
    unformatted_measurements: str | None

    life_stage: tuple[LifeStage | None, str | None]
    testes_length: Measurement
    testes_width: Measurement
    embryo_count: tuple[int | None, str | None]
    embryo_count_left: tuple[int | None, str | None]
    embryo_count_right: tuple[int | None, str | None]
    crown_rump_length: Measurement
    scars: str | None
    repro_comments: str | None

    distance_unit: DistanceUnit | None
    weight_unit: WeightUnit | None
    initials: str | None

    @classmethod
    def from_raw_record(cls, raw_record: dict) -> Self:
        record = sheets.extract_record(raw_record)

        if not record["guid"] and not record["mvz_num"]:
            raise ValueError(f"Could not find guid or mvz_num field in {raw_record}")

        guid = (
            ":".join(sheets.parse_guid(record["guid"]))
            if record["guid"]
            else f"MVZ:Mamm:{int(record['mvz_num'])}"
        )
        distance_unit = DistanceUnit.from_string(record["distance_unit"])
        weight_unit = WeightUnit.from_string(record["weight_unit"])

        if record["review_needed"] is not None:
            raise ReviewNeededException(
                "Record has been marked with Review Needed:", record["review_needed"]
            )

        return cls(
            guid=guid,
            scientific_name=record["scientific_name"],
            collectors=record["collectors"],
            collected_date=record["collected_date"],
            total_length=sheets.parse_numerical_attribute(
                record["total_length"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            tail_length=sheets.parse_numerical_attribute(
                record["tail_length"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            hind_foot_with_claw=sheets.parse_numerical_attribute(
                record["hind_foot_with_claw"],
                distance_unit,
                DistanceUnit.MILLIMETERS,
            ),
            ear_from_notch=sheets.parse_numerical_attribute(
                record["ear_from_notch"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            ear_from_crown=sheets.parse_numerical_attribute(
                record["ear_from_crown"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            tragus_length=sheets.parse_numerical_attribute(
                record["tragus_length"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            forearm_length=sheets.parse_numerical_attribute(
                record["forearm_length"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            weight=sheets.parse_numerical_attribute(
                record["weight"], weight_unit, WeightUnit.GRAMS
            ),
            unformatted_measurements=record["unformatted_measurements"],
            life_stage=sheets.parse_life_stage(record["life_stage"]),
            testes_length=sheets.parse_numerical_attribute(
                record["testes_length"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            testes_width=sheets.parse_numerical_attribute(
                record["testes_width"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            embryo_count=sheets.parse_integer_attribute(record["embryo_count"]),
            embryo_count_left=sheets.parse_integer_attribute(
                record["embryo_count_left"]
            ),
            embryo_count_right=sheets.parse_integer_attribute(
                record["embryo_count_right"]
            ),
            crown_rump_length=sheets.parse_numerical_attribute(
                record["crown_rump_length"], distance_unit, DistanceUnit.MILLIMETERS
            ),
            scars=record["scars"],
            repro_comments=record["reproductive_data"],
            distance_unit=distance_unit,
            weight_unit=weight_unit,
            initials=record["initials"],
        )

    def to_dict(self) -> dict:
        return {
            "guid": self.guid,
            "scientific_name": self.scientific_name,
            "collectors": self.collectors,
            "collected_date": self.collected_date,
            "total_length": self.total_length.value,
            "tail_length": self.tail_length.value,
            "hind_foot_with_claw": self.hind_foot_with_claw.value,
            "ear_from_notch": self.ear_from_notch.value,
            "ear_from_crown": self.ear_from_crown.value,
            "tragus_length": self.tragus_length.value,
            "forearm_length": self.forearm_length.value,
            "weight": self.weight.value,
            "unformatted_measurements": self.unformatted_measurements,
            "life_stage": self.life_stage[0],
            "testes_length": self.testes_length.value,
            "testes_width": self.testes_width.value,
            "embryo_count": self.embryo_count[0],
            "embryo_count_left": self.embryo_count_left[0],
            "embryo_count_right": self.embryo_count_right[0],
            "crown_rump_length": self.crown_rump_length.value,
            "scars": self.scars,
            "repro_comments": self.repro_comments,
            "distance_unit": (self.distance_unit or DistanceUnit.MILLIMETERS).value,
            "weight_unit": (self.weight_unit or WeightUnit.GRAMS).value,
        }

    def export_attributes(self) -> tuple[list[dict], list[dict]]:
        attributes: list[dict] = []
        unitless_attributes: list[dict] = []
        unparsed_values: list[str] = []

        for measurement, attribute_type in [
            (self.total_length, "total length"),
            (self.tail_length, "tail length"),
            (self.hind_foot_with_claw, "hind foot with claw"),
            (self.ear_from_notch, "ear from notch"),
            (self.ear_from_crown, "ear from crown"),
            (self.tragus_length, "tragus length"),
            (self.forearm_length, "forearm length"),
            (self.weight, "weight"),
            (self.crown_rump_length, "crown-rump length"),
        ]:
            if measurement.value is not None and measurement.unit is not None:
                attributes.append(
                    {
                        "guid": self.guid,
                        "attribute_type": attribute_type,
                        "attribute_value": str(measurement.value),
                        "attribute_units": measurement.unit.value,
                        "attribute_remark": measurement.remark,
                    }
                )
            elif measurement.remark is not None:
                unparsed_values.append(f'"{attribute_type}": "{measurement.remark}"')

        if self.unformatted_measurements is not None:
            unparsed_values.append(self.unformatted_measurements)

        if unparsed_values:
            unitless_attributes.append(
                {
                    "guid": self.guid,
                    "attribute_type": "unformatted measurements",
                    "attribute_value": ", ".join(unparsed_values),
                    "attribute_remark": "",
                }
            )

        if self.repro_comments is not None:
            unitless_attributes.append(
                {
                    "guid": self.guid,
                    "attribute_type": "reproductive data",
                    "attribute_value": self.repro_comments,
                    "attribute_remark": "",
                }
            )

        if self.life_stage[0] is not None:
            unitless_attributes.append(
                {
                    "guid": self.guid,
                    "attribute_type": "life stage",
                    "attribute_value": self.life_stage[0].value,
                    "attribute_remark": self.life_stage[1],
                }
            )

        return attributes, unitless_attributes
