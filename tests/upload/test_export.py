import csv
import io
import unittest
import zipfile

from arctos_horribilis.upload import export
from src.ranges import export as legacy_export


def _parse_csv_text(csv_text: str) -> list[dict[str, str]]:
    if not csv_text:
        return []
    return list(csv.DictReader(io.StringIO(csv_text, newline="")))


class TestUploadExport(unittest.TestCase):
    def _sample_rows(self, count: int) -> list[dict]:
        return [
            {
                "guid": f"MVZ:Mamm:{i}",
                "attribute_type": "total length",
                "attribute_value": str(100 + i),
                "attribute_units": "mm",
                "attribute_remark": "",
            }
            for i in range(count)
        ]

    def test_legacy_shim_reexports_upload_export(self):
        self.assertIs(legacy_export.UploadFile, export.UploadFile)
        self.assertIs(legacy_export.rows_to_csv, export.rows_to_csv)
        self.assertIs(legacy_export.build_upload_files, export.build_upload_files)
        self.assertIs(legacy_export.build_zip_archive, export.build_zip_archive)

    def test_chunk_rows_validates_chunk_size_and_handles_empty(self):
        self.assertEqual(export.chunk_rows([]), [])
        self.assertEqual(export.build_upload_files([], "dipo_unit_attributes"), [])
        self.assertEqual(export.rows_to_csv([]), "")

        for bad_size in (0, -5, False, True):
            with self.subTest(chunk_size=bad_size):
                with self.assertRaises(ValueError):
                    export.chunk_rows(self._sample_rows(1), chunk_size=bad_size)
                with self.assertRaises(ValueError):
                    export.build_upload_files([], "dipo", chunk_size=bad_size)

    def test_rows_to_csv_supports_explicit_fieldnames(self):
        self.assertEqual(export.rows_to_csv([], fieldnames=[]), "")

        header_only = export.rows_to_csv([], fieldnames=["guid", "scientific_name"])
        self.assertEqual(header_only.splitlines(), ["guid,scientific_name"])

        ordered = export.rows_to_csv(
            [{"b": "2", "a": "1"}],
            fieldnames=["a", "b"],
        )
        self.assertEqual(ordered.splitlines(), ["a,b", "1,2"])

    def test_build_upload_files_single_file_up_to_chunk_limit(self):
        rows = self._sample_rows(export.DEFAULT_UPLOAD_CHUNK_SIZE)
        files = export.build_upload_files(rows, "dipo_unit_attributes")

        self.assertEqual(len(files), 1)
        upload_file = files[0]
        self.assertIsInstance(upload_file, export.UploadFile)
        self.assertEqual(upload_file.file_name, "dipo_unit_attributes.csv")
        self.assertEqual(upload_file.row_count, export.DEFAULT_UPLOAD_CHUNK_SIZE)
        parsed_rows = _parse_csv_text(upload_file.content)
        self.assertEqual(len(parsed_rows), export.DEFAULT_UPLOAD_CHUNK_SIZE)

    def test_build_upload_files_boundary_counts_and_zero_padded_part_names(self):
        # Exact multiple (> 1 chunk): no trailing empty chunk
        exact_multiple = export.build_upload_files(
            self._sample_rows(4), "exact", chunk_size=2
        )
        self.assertEqual(
            [(f.file_name, f.row_count) for f in exact_multiple],
            [("exact_part1.csv", 2), ("exact_part2.csv", 2)],
        )

        # chunk_size + 1 spills into 2 files
        plus_one = export.build_upload_files(
            self._sample_rows(export.DEFAULT_UPLOAD_CHUNK_SIZE + 1),
            "boundary",
        )
        self.assertEqual(
            [(f.file_name, f.row_count) for f in plus_one],
            [
                ("boundary_part1.csv", export.DEFAULT_UPLOAD_CHUNK_SIZE),
                ("boundary_part2.csv", 1),
            ],
        )

        # 10+ parts zero-pad so alphabetical order matches chunk order
        ten_parts = export.build_upload_files(
            self._sample_rows(10), "large", chunk_size=1
        )
        names = [f.file_name for f in ten_parts]
        self.assertEqual(names[0], "large_part01.csv")
        self.assertEqual(names[-1], "large_part10.csv")
        self.assertEqual(names, sorted(names))

    def test_build_upload_files_splits_at_20k_preserving_order_and_headers(self):
        rows = self._sample_rows(58_511)
        files = export.build_upload_files(rows, "dipo_unit_attributes")

        self.assertEqual(len(files), 3)
        self.assertEqual(
            [(f.file_name, f.row_count) for f in files],
            [
                ("dipo_unit_attributes_part1.csv", 20_000),
                ("dipo_unit_attributes_part2.csv", 20_000),
                ("dipo_unit_attributes_part3.csv", 18_511),
            ],
        )

        reconstructed = []
        for upload_file in files:
            chunk = _parse_csv_text(upload_file.content)
            self.assertEqual(len(chunk), upload_file.row_count)
            reconstructed.extend(chunk)
        self.assertEqual(reconstructed, rows)

    def test_build_zip_archive_preserves_special_csv_values_and_utf8(self):
        rows = [
            {
                "guid": "MVZ:Mamm:1",
                "attribute_type": "unformatted measurements",
                "attribute_value": '"tail length": "13+", ear ~12±1 mm',
                "attribute_remark": None,
            },
            {
                "guid": "MVZ:Mamm:2",
                "attribute_type": "reproductive data",
                "attribute_value": "line 1\nline 2, 37°C",
                "attribute_remark": "note with, comma",
            },
            {
                "guid": "MVZ:Mamm:3",
                "attribute_type": "life stage",
                "attribute_value": "adult",
                "attribute_remark": "José",
            },
        ]
        files = export.build_upload_files(
            rows, "species_unitless_attributes", chunk_size=2
        )
        self.assertEqual([f.row_count for f in files], [2, 1])

        archive_bytes = export.build_zip_archive(files)
        with zipfile.ZipFile(io.BytesIO(archive_bytes), mode="r") as zf:
            self.assertEqual(
                zf.namelist(),
                [
                    "species_unitless_attributes_part1.csv",
                    "species_unitless_attributes_part2.csv",
                ],
            )
            reconstructed = []
            for upload_file in files:
                actual_csv = zf.read(upload_file.file_name).decode("utf-8")
                self.assertEqual(actual_csv, upload_file.content)
                reconstructed.extend(_parse_csv_text(actual_csv))

        expected = [
            {k: ("" if v is None else v) for k, v in row.items()} for row in rows
        ]
        self.assertEqual(reconstructed, expected)


if __name__ == "__main__":
    unittest.main()
