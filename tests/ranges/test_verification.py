import csv
import io
import unittest
from decimal import Decimal
from pathlib import Path

from src.ranges import verification

GOLDEN_DIR = (
    Path(__file__).resolve().parents[1] / "test_data" / "upload_verification"
)


def _load_csv_rows(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _roundtrip_csv(rows: list[dict]) -> list[dict[str, str]]:
    if not rows:
        return []
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), quoting=csv.QUOTE_MINIMAL)
    writer.writeheader()
    writer.writerows(rows)
    return list(csv.DictReader(buf.getvalue().splitlines()))


def _make_raw_record(**overrides) -> dict:
    record = {
        "guid": "MVZ:Mamm:199640",
        "scientific_name": "Peromyscus truei chlorus",
        "collectors": "Mark McKnight",
        "total_length": "226",
        "tail_length": "114",
        "hind_foot_with_claw": "22",
        "ear_from_notch": "25",
        "ear_from_crown": "",
        "length_units": "mm",
        "weight": "",
        "weight_units": "g",
        "reproductive_data": "",
        "initials": "JO",
    }
    record.update(overrides)
    return record


class TestVerificationDuplicateIssues(unittest.TestCase):
    # --- Issue #8: ".0" decimals, non-numeric Arctos values, units, unsigned rows ---

    def test_issue_8_decimal_point_zero_in_arctos_skips_whole_number(self):
        parsed = verification.parse_upload_sheet([_make_raw_record()])
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "226.0",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "114.0",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "hind foot with claw",
                "ATTRIBUTE_VALUE": "22.0",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "ear from notch",
                "ATTRIBUTE_VALUE": "25.0",
                "ATTRIBUTE_UNITS": "mm",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 4)

    def test_issue_8_non_numeric_existing_arctos_value_blocks_without_crashing_specimen(
        self,
    ):
        """A malformed/blank existing Arctos value must flag a conflict rather than crashing the loop."""
        parsed = verification.parse_upload_sheet([_make_raw_record()])
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "114.0",
                "ATTRIBUTE_UNITS": "mm",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(result.failures[0]["type"], "total length")
        self.assertEqual(result.skips, 1)
        uploaded_types = [a["attribute_type"] for a in result.attributes]
        self.assertEqual(uploaded_types, ["hind foot with claw", "ear from notch"])

    def test_issue_8_different_units_in_arctos_and_sheet_do_not_false_skip(self):
        """If Arctos has 10 cm and sheet has 10 mm, flag a conflict displaying units."""
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    total_length="10",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                    length_units="mm",
                )
            ]
        )
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "10.0",
                "ATTRIBUTE_UNITS": "cm",
            }
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.skips, 0)
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(result.failures[0]["type"], "total length")
        self.assertEqual(result.failures[0]["arctos_value"], "10.0 cm")
        self.assertEqual(result.failures[0]["sheet_value"], "10 mm")

    def test_issue_8_unit_aliases_in_arctos_and_sheet_match(self):
        """Canonical aliases like 'gm' vs 'g' and 'in.' vs 'in' should skip as equal."""
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    total_length="10",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                    length_units="in",
                    weight="25",
                    weight_units="g",
                )
            ]
        )
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "10.0",
                "ATTRIBUTE_UNITS": "in.",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "weight",
                "ATTRIBUTE_VALUE": "25.0",
                "ATTRIBUTE_UNITS": "gm",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 2)

    def test_issue_8_unsigned_rows_are_never_uploaded(self):
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(initials=""),
                _make_raw_record(guid="MVZ:Mamm:199641", initials="   "),
                _make_raw_record(guid="MVZ:Mamm:199642", initials="not recorded"),
                _make_raw_record(guid="MVZ:Mamm:199643", initials="NA"),
            ]
        )
        self.assertEqual(parsed.specimens, [])

    # --- Issue #9: Duplicate unit and unitless attributes ---

    def test_issue_9_whitespace_and_casing_in_arctos_do_not_create_duplicates(self):
        """Whitespace/casing differences in Arctos GUID, ATTRIBUTE_TYPE, or value must still deduplicate."""
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    guid="MVZ:Mamm:243393",
                    total_length="337",
                    tail_length="154",
                    hind_foot_with_claw="32",
                    ear_from_notch="30",
                    weight="189.4",
                    reproductive_data="t: 15x10 mm",
                )
            ]
        )
        arctos_data = [
            {
                "GUID": " MVZ:Mamm:243393 ",
                "ATTRIBUTE_TYPE": "Total Length",
                "ATTRIBUTE_VALUE": " 337.0 ",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "tail length ",
                "ATTRIBUTE_VALUE": "154",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "Hind Foot With Claw",
                "ATTRIBUTE_VALUE": "32",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "ear from notch",
                "ATTRIBUTE_VALUE": "30",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "Weight",
                "ATTRIBUTE_VALUE": "189.4",
                "ATTRIBUTE_UNITS": "g",
            },
            {
                "GUID": "MVZ:Mamm:243393 ",
                "ATTRIBUTE_TYPE": "Reproductive Data",
                "ATTRIBUTE_VALUE": "t: 15x10 mm ",
                "ATTRIBUTE_UNITS": "",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.unitless_attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 6)

    def test_issue_9_multiple_arctos_rows_for_same_attribute_do_not_overwrite_match(
        self,
    ):
        """When Arctos already has multiple entries for a (GUID, ATTRIBUTE_TYPE), any matching entry must skip."""
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    guid="MVZ:Mamm:243393",
                    total_length="337",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                    reproductive_data="t: 15x10 mm",
                )
            ]
        )
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "337",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "338",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "reproductive data",
                "ATTRIBUTE_VALUE": "t: 15x10 mm",
                "ATTRIBUTE_UNITS": "",
            },
            {
                "GUID": "MVZ:Mamm:243393",
                "ATTRIBUTE_TYPE": "reproductive data",
                "ATTRIBUTE_VALUE": "no emb",
                "ATTRIBUTE_UNITS": "",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.unitless_attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 2)

    def test_issue_9_duplicate_rows_in_upload_sheet_fail_record_for_review(
        self,
    ):
        """Duplicate specimen rows in the upload sheet must fail the record and exclude it from upload."""
        duplicate_row = _make_raw_record(
            guid="MVZ:Mamm:228842",
            total_length="185",
            tail_length="51",
            hind_foot_with_claw="23",
            ear_from_notch="",
            reproductive_data="no emb",
        )
        unique_row = _make_raw_record(
            guid="MVZ:Mamm:199640",
            total_length="226",
            tail_length="",
            hind_foot_with_claw="",
            ear_from_notch="",
        )
        parsed = verification.parse_upload_sheet(
            [duplicate_row, dict(duplicate_row), unique_row]
        )

        self.assertEqual([s.guid for s in parsed.specimens], ["MVZ:Mamm:199640"])
        self.assertEqual(
            parsed.review_needed,
            [["MVZ:Mamm:228842", "Duplicate record in uploaded sheet (2 rows)"]],
        )

        result = verification.compare_with_arctos(parsed.specimens, [])
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(
            [(a["guid"], a["attribute_type"]) for a in result.attributes],
            [("MVZ:Mamm:199640", "total length")],
        )
        self.assertEqual(result.unitless_attributes, [])

    def test_issue_9_conflicting_or_unsigned_duplicate_rows_fail_entire_record(
        self,
    ):
        """Conflicting or partially unsigned duplicate rows must exclude the entire specimen record."""
        row1 = _make_raw_record(
            guid="MVZ:Mamm:228842",
            total_length="185",
            tail_length="51",
            hind_foot_with_claw="",
            ear_from_notch="",
        )
        row2 = _make_raw_record(
            guid="MVZ:Mamm:228842",
            total_length="190",
            tail_length="51",
            hind_foot_with_claw="",
            ear_from_notch="",
        )
        row3 = _make_raw_record(
            guid="MVZ:Mamm:228842",
            total_length="185",
            tail_length="51",
            hind_foot_with_claw="",
            ear_from_notch="",
            initials="",
        )
        parsed = verification.parse_upload_sheet([row1, row2, row3])

        self.assertEqual(parsed.specimens, [])
        self.assertEqual(
            parsed.review_needed,
            [["MVZ:Mamm:228842", "Duplicate record in uploaded sheet (3 rows)"]],
        )

    # --- Issue #10: Bats with existing forearm/tragus attributes ---

    def test_issue_10_bat_existing_forearm_and_tragus_with_determiner_are_skipped(self):
        """Bat specimen MVZ:Mamm:225395 with existing forearm/tragus in Arctos must not be re-uploaded."""
        bat_row = _make_raw_record(
            guid="MVZ:Mamm:225395",
            scientific_name="Myotis californicus californicus",
            collectors="Eleanore D. Sternberg",
            total_length="80",
            tail_length="35",
            hind_foot_with_claw="6",
            ear_from_notch="13",
            tragus_length="7",
            forearm_length="31",
            weight="5",
            initials="MS",
        )
        parsed = verification.parse_upload_sheet([bat_row])
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "forearm length",
                "ATTRIBUTE_VALUE": "31",
                "ATTRIBUTE_UNITS": "mm",
                "ATTRIBUTE_DETERMINER": "Eleanore D. Sternberg",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "tragus length",
                "ATTRIBUTE_VALUE": "7",
                "ATTRIBUTE_UNITS": "mm",
                "ATTRIBUTE_DETERMINER": "Eleanore D. Sternberg",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "80",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "35",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "hind foot with claw",
                "ATTRIBUTE_VALUE": "6",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "ear from notch",
                "ATTRIBUTE_VALUE": "13",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "weight",
                "ATTRIBUTE_VALUE": "5",
                "ATTRIBUTE_UNITS": "g",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 7)

    def test_issue_10_bat_space_separated_headers_and_duplicate_arctos_rows(self):
        """Bat sheets using 'forearm length'/'tragus length' headers and multi-row Arctos exports deduplicate cleanly."""
        bat_row = _make_raw_record(
            guid="MVZ:Mamm:225395",
            scientific_name="Myotis californicus californicus",
            total_length="",
            tail_length="",
            hind_foot_with_claw="",
            ear_from_notch="",
            **{"tragus length": "7", "forearm length": "31"},
            initials="MS",
        )
        parsed = verification.parse_upload_sheet([bat_row])
        self.assertEqual(len(parsed.specimens), 1)
        self.assertEqual(parsed.specimens[0].tragus_length.value, Decimal(7))
        self.assertEqual(parsed.specimens[0].forearm_length.value, Decimal(31))

        arctos_data = [
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "forearm length",
                "ATTRIBUTE_VALUE": "31.0",
                "ATTRIBUTE_UNITS": "mm",
                "ATTRIBUTE_DETERMINER": "Eleanore D. Sternberg",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "forearm length",
                "ATTRIBUTE_VALUE": "",
                "ATTRIBUTE_UNITS": "mm",
                "ATTRIBUTE_DETERMINER": "",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "tragus length",
                "ATTRIBUTE_VALUE": "7.0",
                "ATTRIBUTE_UNITS": "mm",
                "ATTRIBUTE_DETERMINER": "Eleanore D. Sternberg",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "tragus length",
                "ATTRIBUTE_VALUE": "7",
                "ATTRIBUTE_UNITS": "mm",
                "ATTRIBUTE_DETERMINER": "",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 2)

    # --- Additional edge cases ---

    def test_review_needed_falls_back_to_mvz_num_when_guid_absent(self):
        row = _make_raw_record(**{"MVZ #": "12345", "REVIEW NEEDED": "check ear"})
        del row["guid"]
        parsed = verification.parse_upload_sheet([row])

        self.assertEqual(parsed.specimens, [])
        self.assertEqual(len(parsed.review_needed), 1)
        self.assertEqual(parsed.review_needed[0][0], "12345")

    def test_arctos_none_values_and_column_validation(self):
        self.assertEqual(
            verification.find_missing_arctos_columns(
                ["GUID", "ATTRIBUTE_TYPE", "ATTRIBUTE_VALUE"]
            ),
            [],
        )
        self.assertEqual(
            verification.find_missing_arctos_columns(["GUID"]),
            ["ATTRIBUTE_TYPE", "ATTRIBUTE_VALUE"],
        )

        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    total_length="226",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                )
            ]
        )
        result = verification.compare_with_arctos(
            parsed.specimens,
            [
                {
                    "GUID": "MVZ:Mamm:199640",
                    "ATTRIBUTE_TYPE": "total length",
                    "ATTRIBUTE_VALUE": None,
                    "ATTRIBUTE_UNITS": None,
                }
            ],
        )
        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(len(result.failures), 1)

    def test_compare_with_arctos_defensively_blocks_duplicate_specimens(self):
        """Even if called directly without parse_upload_sheet, duplicate GUIDs fail and emit nothing."""
        dup_a = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    guid="MVZ:Mamm:228842",
                    total_length="185",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                    reproductive_data="no emb",
                )
            ]
        ).specimens[0]
        dup_b = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    guid="MVZ:Mamm:228842",
                    total_length="190",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                    reproductive_data="T 5x3",
                )
            ]
        ).specimens[0]
        unique = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    guid="MVZ:Mamm:199640",
                    total_length="226",
                    tail_length="",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                )
            ]
        ).specimens[0]

        result = verification.compare_with_arctos([dup_a, dup_b, unique], [])

        self.assertEqual(result.errors, [])
        self.assertEqual(
            [(a["guid"], a["attribute_type"]) for a in result.attributes],
            [("MVZ:Mamm:199640", "total length")],
        )
        self.assertEqual(result.unitless_attributes, [])
        self.assertEqual(
            result.failures,
            [
                {
                    "guid": "MVZ:Mamm:228842",
                    "type": "record",
                    "arctos_value": "duplicate in sheet (2 rows)",
                    "sheet_value": "",
                }
            ],
        )

    def test_multi_row_arctos_conflict_joins_values_and_ignores_blank_entries(self):
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    guid="MVZ:Mamm:225395",
                    total_length="33",
                    tail_length="10",
                    hind_foot_with_claw="",
                    ear_from_notch="",
                    length_units="mm",
                )
            ]
        )
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "31",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "32",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "3.1",
                "ATTRIBUTE_UNITS": "cm",
            },
            {
                "GUID": "MVZ:Mamm:225395",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "32",
                "ATTRIBUTE_UNITS": "mm",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(len(result.failures), 2)
        self.assertEqual(result.failures[0]["arctos_value"], "31, 32")
        self.assertEqual(result.failures[0]["sheet_value"], "33")
        self.assertEqual(result.failures[1]["arctos_value"], "3.1 cm, 32 mm")
        self.assertEqual(result.failures[1]["sheet_value"], "10 mm")

    def test_lifestage_and_unformatted_measurements_deduplicate_against_arctos(self):
        row = _make_raw_record(
            guid="MVZ:Mamm:199640",
            total_length="",
            tail_length="13+",
            hind_foot_with_claw="",
            ear_from_notch="",
            life_stage="immature",
        )
        parsed = verification.parse_upload_sheet([row])
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "life stage",
                "ATTRIBUTE_VALUE": "subadult",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "unformatted measurements",
                "ATTRIBUTE_VALUE": '"tail length": "13+"',
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.unitless_attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 2)

    def test_mixed_specimen_skips_conflicts_and_emits_new_attributes_together(self):
        row = _make_raw_record(
            guid="MVZ:Mamm:199640",
            total_length="226",
            tail_length="114",
            hind_foot_with_claw="22",
            ear_from_notch="",
            reproductive_data="T 5x3",
            life_stage="adult",
        )
        parsed = verification.parse_upload_sheet([row])
        arctos_data = [
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "226.0",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "120",
                "ATTRIBUTE_UNITS": "mm",
            },
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "life stage",
                "ATTRIBUTE_VALUE": "adult",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.skips, 2)
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(result.failures[0]["type"], "tail length")
        self.assertEqual(
            [a["attribute_type"] for a in result.attributes],
            ["hind foot with claw"],
        )
        self.assertEqual(
            [a["attribute_type"] for a in result.unitless_attributes],
            ["reproductive data"],
        )

    def test_parse_upload_sheet_empty_missing_columns_and_mvz_num_matching(self):
        empty = verification.parse_upload_sheet([])
        self.assertEqual(empty.specimens, [])
        self.assertEqual(empty.review_needed, [])
        self.assertEqual(empty.warnings, ["The uploaded sheet is empty"])

        missing = verification.parse_upload_sheet([{"guid": "MVZ:Mamm:1"}])
        self.assertEqual(missing.specimens, [])
        self.assertEqual(len(missing.warnings), 1)
        self.assertIn("Missing columns", missing.warnings[0])
        self.assertEqual(len(missing.review_needed), 1)

        mvz_only = _make_raw_record(
            **{"MVZ #": "199640", "life stage": "select"},
            tail_length="",
            hind_foot_with_claw="",
            ear_from_notch="",
        )
        del mvz_only["guid"]
        parsed = verification.parse_upload_sheet([mvz_only])
        self.assertEqual(len(parsed.specimens), 1)
        self.assertEqual(parsed.specimens[0].guid, "MVZ:Mamm:199640")
        self.assertEqual(parsed.specimens[0].life_stage, (None, None))

        result = verification.compare_with_arctos(
            parsed.specimens,
            [
                {
                    "GUID": "MVZ:Mamm:199640",
                    "ATTRIBUTE_TYPE": "total length",
                    "ATTRIBUTE_VALUE": "226.0",
                }
            ],
        )
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.failures, [])
        self.assertEqual(result.skips, 1)

    def test_missing_arctos_units_unknown_units_and_cross_unit_magnitudes(self):
        parsed = verification.parse_upload_sheet(
            [
                _make_raw_record(
                    total_length="100",
                    tail_length="20",
                    hind_foot_with_claw="15",
                    ear_from_notch="",
                    length_units="mm",
                )
            ]
        )
        arctos_data = [
            # Cross-unit equivalent magnitude (10 cm vs 100 mm) is conservatively flagged as conflict
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "total length",
                "ATTRIBUTE_VALUE": "10.0",
                "ATTRIBUTE_UNITS": "cm",
            },
            # Unrecognized unit string falls back to lowercase comparison and flags conflict
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "tail length",
                "ATTRIBUTE_VALUE": "20",
                "ATTRIBUTE_UNITS": "ft",
            },
            # Omitting ATTRIBUTE_UNITS altogether still skips equal numeric values
            {
                "GUID": "MVZ:Mamm:199640",
                "ATTRIBUTE_TYPE": "hind foot with claw",
                "ATTRIBUTE_VALUE": "15.0",
            },
        ]

        result = verification.compare_with_arctos(parsed.specimens, arctos_data)

        self.assertEqual(result.errors, [])
        self.assertEqual(result.attributes, [])
        self.assertEqual(result.skips, 1)
        self.assertEqual(len(result.failures), 2)
        self.assertEqual(result.failures[0]["arctos_value"], "10.0 cm")
        self.assertEqual(result.failures[0]["sheet_value"], "100 mm")
        self.assertEqual(result.failures[1]["arctos_value"], "20 ft")
        self.assertEqual(result.failures[1]["sheet_value"], "20 mm")

    def test_golden_datasets_match_expected_outputs(self):
        for prefix in ("p_boylii", "t_speciosus"):
            with self.subTest(dataset=prefix):
                sheet_rows = _load_csv_rows(GOLDEN_DIR / f"{prefix}_sheet.csv")
                arctos_rows = _load_csv_rows(GOLDEN_DIR / f"{prefix}_attributes.csv")

                parsed = verification.parse_upload_sheet(sheet_rows)
                result = verification.compare_with_arctos(parsed.specimens, arctos_rows)

                self.assertEqual(result.errors, [])
                expected_review = [
                    [r["guid"], r["Issue"]]
                    for r in _load_csv_rows(GOLDEN_DIR / f"{prefix}_review_needed.csv")
                ]
                self.assertEqual(parsed.review_needed, expected_review)
                self.assertEqual(
                    result.failures,
                    _load_csv_rows(GOLDEN_DIR / f"{prefix}_conflicts.csv"),
                )
                self.assertEqual(
                    _roundtrip_csv(result.attributes),
                    _load_csv_rows(GOLDEN_DIR / f"{prefix}_unit_attributes.csv"),
                )
                self.assertEqual(
                    _roundtrip_csv(result.unitless_attributes),
                    _load_csv_rows(GOLDEN_DIR / f"{prefix}_unitless_attributes.csv"),
                )


if __name__ == "__main__":
    unittest.main()
