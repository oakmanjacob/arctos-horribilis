import unittest
from decimal import Decimal

from arctos_horribilis.domain import Measurement
from src.ranges import sheets
from src.ranges.units import DistanceUnit, WeightUnit


class TestSheets(unittest.TestCase):
    def test_is_recorded(self):
        self.assertFalse(sheets.is_recorded("not Recorded"))
        self.assertFalse(sheets.is_recorded("NOT RECORDED"))
        self.assertFalse(sheets.is_recorded("not recorded"))
        self.assertFalse(sheets.is_recorded(None))
        self.assertFalse(sheets.is_recorded("NOT Recoded"))
        self.assertFalse(sheets.is_recorded("no recorded"))
        self.assertFalse(sheets.is_recorded(""))
        self.assertFalse(sheets.is_recorded("select"))
        self.assertFalse(sheets.is_recorded("NA"))

        self.assertTrue(sheets.is_recorded("64"))
        self.assertTrue(sheets.is_recorded("123+"))
        self.assertTrue(sheets.is_recorded("123+\n in!"))
        self.assertTrue(sheets.is_recorded("123 in"))

    def test_parse_guid(self):
        self.assertEqual(sheets.parse_guid("MVZ:Mamm:12345"), ("MVZ:Mamm", "12345"))
        self.assertEqual(sheets.parse_guid("MVZ:Herp:12345"), ("MVZ:Herp", "12345"))
        self.assertEqual(sheets.parse_guid("UCMP:Val:12345"), ("UCMP:Val", "12345"))

        with self.assertRaises(ValueError):
            sheets.parse_guid("Mamm:12345")

        with self.assertRaises(ValueError):
            sheets.parse_guid("12345")

        with self.assertRaises(ValueError):
            sheets.parse_guid("::12345")

        with self.assertRaises(ValueError, msg="Couldn't parse guid from value '55g'"):
            sheets.parse_guid("55g")

        with self.assertRaises(ValueError, msg="Couldn't parse guid from value ''"):
            sheets.parse_guid("")

    def test_parse_numerical_attribute(self):
        self.assertEqual(
            sheets.parse_numerical_attribute(
                "211mm", DistanceUnit.MILLIMETERS, DistanceUnit.MILLIMETERS
            ),
            Measurement(Decimal(211), DistanceUnit.MILLIMETERS, None),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute(
                "211 mm", DistanceUnit.MILLIMETERS, DistanceUnit.MILLIMETERS
            ),
            Measurement(Decimal(211), DistanceUnit.MILLIMETERS, None),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute(
                " mm", DistanceUnit.INCHES, DistanceUnit.MILLIMETERS
            ),
            Measurement(None, DistanceUnit.INCHES, " mm"),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute(
                "1 1/8 in", None, DistanceUnit.MILLIMETERS
            ),
            Measurement(Decimal("1.12"), DistanceUnit.INCHES, "1 1/8"),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute("42 3/8", None, DistanceUnit.MILLIMETERS),
            Measurement(Decimal("42.38"), DistanceUnit.MILLIMETERS, "42 3/8"),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute("5/8", None, DistanceUnit.MILLIMETERS),
            Measurement(Decimal("0.62"), DistanceUnit.MILLIMETERS, "5/8"),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute("65*", None, DistanceUnit.MILLIMETERS),
            Measurement(None, DistanceUnit.MILLIMETERS, "65*"),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute("65 oz", None, WeightUnit.GRAMS),
            Measurement(Decimal(65), WeightUnit.OUNCES, None),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute(None, None, DistanceUnit.MILLIMETERS),
            Measurement(None, None, None),
        )
        self.assertEqual(
            sheets.parse_numerical_attribute(None, None, None),
            Measurement(None, None, None),
        )

        with self.assertRaises(TypeError):
            sheets.parse_numerical_attribute("123", None, "millimeteres")

        with self.assertRaises(TypeError):
            sheets.parse_numerical_attribute("123", None, None)


if __name__ == "__main__":
    unittest.main()
