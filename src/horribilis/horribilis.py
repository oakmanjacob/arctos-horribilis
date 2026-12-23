import dataclasses
import datetime
import decimal
import enum
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from types import TracebackType
from typing import Self

from src.horribilis import models

DEFAULT_DB_PATH = Path("./data/horribilis.db")
SCHEMA_PATH = Path(__file__).with_name("schema.sql")

SPECIMEN_INSERT_COLUMNS = (
    "guid",
    "scientific_name",
    "collectors",
    "collected_date",
    "country",
    "state_prov",
    "county",
    "spec_locality",
    "dec_lat",
    "dec_long",
    "coordinate_uncertainty",
    "sex",
    "total_length",
    "tail_length",
    "hind_foot_with_claw",
    "ear_from_notch",
    "ear_from_crown",
    "tragus_length",
    "forearm_length",
    "weight",
    "life_stage",
    "testes_length",
    "testes_width",
    "embryo_count",
    "embryo_count_left",
    "embryo_count_right",
    "crown_rump_length",
    "scars",
    "unformatted_measurements",
    "reproductive_data",
    "source",
    "ranges_date",
    "initials",
)


def normalize_value(value):
    if value is None:
        return None
    if isinstance(value, decimal.Decimal):
        return float(
            value.quantize(decimal.Decimal("0.01"), rounding="ROUND_HALF_EVEN")
        )
    if isinstance(value, enum.Enum):
        return value.value
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _dataclass_to_row(record: models.MetricSpecimen | models.PartialSpecimen) -> dict:
    return {k: normalize_value(v) for k, v in dataclasses.asdict(record).items()}


def specimen_to_dict(specimen: models.MetricSpecimen) -> dict:
    return _dataclass_to_row(specimen)


def partial_specimen_to_dict(specimen: models.PartialSpecimen) -> dict:
    return _dataclass_to_row(specimen)


class HorribilisClient:
    def __init__(
        self,
        connection: sqlite3.Connection | None = None,
        db_path: str | Path = DEFAULT_DB_PATH,
    ) -> None:
        self._owns_connection = connection is None
        self.connection = (
            connection if connection is not None else sqlite3.connect(db_path)
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_connection:
            self.connection.close()

    def init_database(self, schema: str | None = None) -> None:
        cursor = self.connection.cursor()

        if not schema:
            schema = SCHEMA_PATH.read_text(encoding="utf-8")

        cursor.executescript(schema)

    def upload_specimens(self, specimens: Iterable[models.MetricSpecimen]) -> None:
        columns_sql = ", ".join(SPECIMEN_INSERT_COLUMNS)
        placeholders_sql = ", ".join(f":{col}" for col in SPECIMEN_INSERT_COLUMNS)
        cursor = self.connection.cursor()
        cursor.executemany(
            f"INSERT INTO specimens ({columns_sql}) VALUES ({placeholders_sql}) ON CONFLICT(guid) DO NOTHING",
            [specimen_to_dict(s) for s in specimens],
        )
        self.connection.commit()

    def update_partial_specimens(
        self, partial_specimens: Iterable[models.PartialSpecimen]
    ) -> None:
        cursor = self.connection.cursor()
        cursor.executemany(
            (
                "UPDATE specimens SET"
                " scientific_name = :scientific_name,"
                " collectors = :collectors,"
                " collected_date = :collected_date,"
                " country = :country,"
                " state_prov = :state_prov,"
                " county = :county,"
                " spec_locality = :spec_locality,"
                " dec_lat = :dec_lat,"
                " dec_long = :dec_long,"
                " coordinate_uncertainty = :coordinate_uncertainty,"
                " sex = :sex"
                " WHERE guid = :guid"
            ),
            [partial_specimen_to_dict(s) for s in partial_specimens],
        )
        self.connection.commit()


if __name__ == "__main__":
    with HorribilisClient() as client:
        client.init_database()
