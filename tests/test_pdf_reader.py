import unittest

from app.pdf_reader import _extract_candidate


class PdfReaderTests(unittest.TestCase):
    def test_extracts_automobile_license_class(self) -> None:
        record = _extract_candidate(
            "\n".join((
                "SBD: 009",
                "Họ và tên thí sinh: NGUYỄN VĂN A",
                "Ngày tháng năm sinh: 01/01/2000",
                "Số định danh: 001204048906",
                "Sát hạch giấy phép lái xe hạng: B.01",
            )),
            page_index=1,
        )
        self.assertEqual(record.license_class, "B.01")

    def test_extracts_motorcycle_license_class(self) -> None:
        record = _extract_candidate(
            "\n".join((
                "SBD: 1",
                "Họ và tên thí sinh: NGUYỄN VĂN A",
                "Ngày tháng năm sinh: 01/01/2000",
                "Số định danh: 001204048906",
                "Thi lấy giấy phép lái xe hạng: A1m",
            )),
            page_index=1,
        )
        self.assertEqual(record.license_class, "A1m")


if __name__ == "__main__":
    unittest.main()
