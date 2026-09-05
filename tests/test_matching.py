import unittest
from pathlib import Path

from app.matching import match_payment_workbooks, match_records
from app.models import CandidateRecord, PaymentRecord


def payment(
    kind: str,
    identifier: str,
    name: str = "NGUYỄN VĂN A",
    license_class: str = "A1",
) -> PaymentRecord:
    return PaymentRecord(
        kind=kind,  # type: ignore[arg-type]
        source_file=Path("source.xlsx"),
        excel_row=2,
        stt="1",
        name=name,
        date_of_birth="01/01/2000",
        raw_identifier=identifier,
        identifier=identifier,
        license_class=license_class,
        amount="70.000" if kind == "mon2" else "115.000",
        image_bytes=b"image",
    )


def payment_without_id(kind: str, name: str = "NGUYỄN VĂN A", license_class: str = "A1") -> PaymentRecord:
    """Mô phỏng QR cũ không có CCCD."""
    return PaymentRecord(
        kind=kind,  # type: ignore[arg-type]
        source_file=Path("source.xlsx"),
        excel_row=2,
        stt="1",
        name=name,
        date_of_birth="01/01/2000",
        raw_identifier="",
        identifier="",
        license_class=license_class,
        amount="70.000" if kind == "mon2" else "115.000",
        image_bytes=b"image",
    )


class MatchingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.candidate = CandidateRecord(
            page_index=1,
            sbd="1",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048906",
            identifier="001204048906",
            license_class="A1",
        )

    def test_two_qr_match(self) -> None:
        matches, issues = match_records(
            [self.candidate],
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048906")],
        )
        self.assertEqual(matches[0].qr_count, 2)
        self.assertEqual(issues, [])

    def test_three_qr_match(self) -> None:
        matches, issues = match_records(
            [self.candidate],
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048906")],
            mon3_records=[payment("mon3", "001204048906")],
        )
        self.assertEqual(matches[0].qr_count, 3)
        self.assertIsNotNone(matches[0].mon3)
        self.assertEqual(issues, [])

    def test_missing_mon2_is_valid_one_qr(self) -> None:
        matches, issues = match_records(
            [self.candidate],
            [],
            [payment("gplx", "001204048906")],
        )
        self.assertEqual(matches[0].qr_count, 1)
        self.assertEqual(issues, [])

    def test_name_mismatch_blocks_when_auxiliary_data_differs(self) -> None:
        _, issues = match_records(
            [self.candidate],
            [],
            [payment("gplx", "001204048906", name="NGUYỄN VĂN B")],
        )
        self.assertTrue(any(issue.code == "PERSON_NAME_MISMATCH" for issue in issues))

    def test_different_cccd_blocks_match(self) -> None:
        """CCCD khác nhau → không được ghép dù trùng tên/ngày sinh/hạng."""
        _, issues = match_records(
            [self.candidate],
            [],
            [payment("gplx", "079200001234")],
        )
        self.assertFalse(any(issue.code == "IDENTIFIER_FALLBACK_MATCH" for issue in issues))
        self.assertTrue(any(issue.code == "UNMATCHED_PAYMENT" for issue in issues))

    def test_missing_identifier_falls_back_to_name_dob_class(self) -> None:
        """QR không có CCCD → fallback, chỉ ghép khi khớp duy nhất."""
        matches, issues = match_records(
            [self.candidate],
            [],
            [payment_without_id("gplx")],
        )
        self.assertEqual(matches[0].qr_count, 1)
        self.assertFalse(any(issue.severity == "error" for issue in issues))

    def test_missing_identifier_ambiguous_when_two_match(self) -> None:
        """QR không có CCCD nhưng có hai học viên trùng tên/ngày sinh/hạng → báo lỗi."""
        second_candidate = CandidateRecord(
            page_index=2,
            sbd="2",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048907",
            identifier="001204048907",
            license_class="A1",
        )
        _, issues = match_records(
            [self.candidate, second_candidate],
            [],
            [payment_without_id("gplx")],
        )
        self.assertTrue(any(issue.code == "AMBIGUOUS_PAYMENT" for issue in issues))

    def test_builds_candidate_from_workbooks_without_bbth(self) -> None:
        matches, issues = match_payment_workbooks(
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048906")],
            mon3_records=[payment("mon3", "001204048906")],
        )
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].qr_count, 3)
        self.assertEqual(matches[0].candidate.name, "NGUYỄN VĂN A")
        self.assertEqual(issues, [])

    def test_workbooks_with_different_cccd_create_two_people(self) -> None:
        """Trước đây tool ghép BÙI VĂN HẢI BÌNH (CCCD 030206016548) với LÊ ĐÌNH KHẢI
        chỉ vì trùng ngày sinh + hạng. Logic mới: hai CCCD khác nhau → hai người,
        không phát sinh lỗi."""
        matches, issues = match_payment_workbooks(
            [payment("mon2", "030206016548")],
            [payment("gplx", "038206027492")],
        )
        self.assertEqual(len(matches), 2)
        # Không có lỗi liên quan đến việc ghép nhầm CCCD khác.
        self.assertFalse(any(issue.code in {"WORKBOOK_IDENTIFIER_FALLBACK", "AMBIGUOUS_WORKBOOK_PERSON"} for issue in issues))

    def test_same_source_people_with_same_name_dob_and_class_stay_separate(self) -> None:
        matches, issues = match_payment_workbooks(
            [],
            [
                payment("gplx", "001204048906"),
                payment("gplx", "001204048907"),
            ],
        )
        self.assertEqual(len(matches), 2)
        self.assertEqual([match.qr_count for match in matches], [1, 1])
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main()
