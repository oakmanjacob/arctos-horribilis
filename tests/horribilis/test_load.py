import contextlib
import dataclasses
import datetime
import sqlite3
from decimal import Decimal

from src.horribilis import horribilis, load, models


def _sample_specimen(guid: str = "MVZ:Mamm:12345") -> models.MetricSpecimen:
    return models.MetricSpecimen(
        guid=guid,
        scientific_name="Peromyscus boylii",
        collectors="J. Patton",
        collected_date=datetime.date(1982, 6, 28),
        country="United States",
        state_prov="California",
        county="Alameda",
        spec_locality="Berkeley",
        dec_lat=None,
        dec_long=None,
        coordinate_uncertainty=None,
        sex=models.Sex.MALE,
        total_length=Decimal("190.126"),
        tail_length=Decimal(95),
        hind_foot_with_claw=Decimal(22),
        ear_from_notch=Decimal(18),
        ear_from_crown=None,
        tragus_length=None,
        forearm_length=None,
        weight=Decimal("24.5"),
        unformatted_measurements=None,
        life_stage=models.LifeStage.ADULT,
        testes_length=Decimal(5),
        testes_width=Decimal(3),
        embryo_count=None,
        embryo_count_left=None,
        embryo_count_right=None,
        crown_rump_length=None,
        scars=None,
        reproductive_data="T 5x3",
        source=models.DataSource.RANGES,
        ranges_date=datetime.date(2025, 5, 10),
        initials="JO",
    )


def test_init_database_upload_and_enrich_in_memory():
    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        client = horribilis.HorribilisClient(connection=conn)
        client.init_database()

        specimen = _sample_specimen()
        load.load_ranges_data([specimen], client)
        # Duplicate insert should be ignored cleanly via ON CONFLICT(guid) DO NOTHING
        load.load_ranges_data([specimen], client)

        row = conn.execute(
            "SELECT guid, scientific_name, total_length, life_stage, source, ranges_date FROM specimens"
        ).fetchone()
        assert row == (
            "MVZ:Mamm:12345",
            "Peromyscus boylii",
            190.13,
            "adult",
            "ranges",
            "2025-05-10",
        )

        partial = models.PartialSpecimen(
            guid="MVZ:Mamm:12345",
            scientific_name="Peromyscus boylii rowleyi",
            collectors="James L. Patton",
            collected_date=datetime.date(1982, 6, 28),
            country="United States",
            state_prov="California",
            county="Alameda",
            spec_locality="Strawberry Canyon",
            dec_lat=37.87,
            dec_long=-122.24,
            coordinate_uncertainty=50.0,
            sex=models.Sex.MALE,
        )
        load.load_arctos_data([partial], client)

        updated = conn.execute(
            "SELECT scientific_name, spec_locality, dec_lat, dec_long, coordinate_uncertainty FROM specimens WHERE guid = ?",
            ("MVZ:Mamm:12345",),
        ).fetchone()
        assert updated == (
            "Peromyscus boylii rowleyi",
            "Strawberry Canyon",
            37.87,
            -122.24,
            50.0,
        )


def test_client_context_manager_creates_and_closes_db(tmp_path):
    db_file = tmp_path / "test.db"
    with horribilis.HorribilisClient(db_path=db_file) as client:
        client.init_database()
        load.load_ranges_data([_sample_specimen()], client)

    assert db_file.exists()
    with contextlib.closing(sqlite3.connect(db_file)) as verify_conn:
        count = verify_conn.execute("SELECT COUNT(*) FROM specimens").fetchone()[0]
    assert count == 1


def test_client_does_not_close_caller_owned_connection():
    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        with horribilis.HorribilisClient(connection=conn) as client:
            client.init_database()
            load.load_ranges_data([_sample_specimen()], client)

        # Caller's connection must remain open after exiting context manager
        count = conn.execute("SELECT COUNT(*) FROM specimens").fetchone()[0]
        assert count == 1


def test_specimen_insert_columns_match_model_fields():
    model_fields = {f.name for f in dataclasses.fields(models.MetricSpecimen)}
    assert set(horribilis.SPECIMEN_INSERT_COLUMNS) == model_fields
