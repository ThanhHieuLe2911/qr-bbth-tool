import unittest

from app.utils import (
    format_amount,
    normalize_date,
    normalize_identifier,
    normalize_license_class,
    normalize_name,
    parse_amount,
)


class UtilsTests(unittest.TestCase):
    def test_identifier_restores_leading_zeros(self) -> None:
        self.assertEqual(normalize_identifier("1204048906"), "001204048906")

    def test_identifier_supports_letters_and_spaces(self) -> None:
        self.assertEqual(normalize_identifier("EN 0744005"), "EN0744005")

    def test_name_normalization_handles_vietnamese_d(self) -> None:
        self.assertEqual(normalize_name("Đặng  Thị  Ánh"), "DANG THI ANH")

    def test_date_and_amount_format(self) -> None:
        self.assertEqual(normalize_date("1996-12-20"), "20/12/1996")
        self.assertEqual(format_amount("115.000"), "115.000 đ")
        self.assertEqual(parse_amount("200.000 đ"), 200000)

    def test_license_class_normalization(self) -> None:
        self.assertEqual(normalize_license_class("B.01"), "B01")


if __name__ == "__main__":
    unittest.main()
