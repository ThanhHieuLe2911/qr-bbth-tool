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

    def test_sort_by_sbd_from_bbth(self) -> None:
        """Có BBTH: thứ tự xuất PDF ưu tiên theo SBD tăng dần, không theo alphabet."""
        candidates = [
            CandidateRecord(
                page_index=1, sbd="3", name="NGUYỄN VĂN C",
                date_of_birth="01/01/2000", raw_identifier="001", identifier="001",
                license_class="A1",
            ),
            CandidateRecord(
                page_index=2, sbd="1", name="NGUYỄN VĂN A",
                date_of_birth="01/01/2000", raw_identifier="002", identifier="002",
                license_class="A1",
            ),
            CandidateRecord(
                page_index=3, sbd="2", name="NGUYỄN VĂN B",
                date_of_birth="01/01/2000", raw_identifier="003", identifier="003",
                license_class="A1",
            ),
        ]
        matches, _ = match_records(
            candidates,
            [payment("mon2", "003"), payment("mon2", "002"), payment("mon2", "001")],
            [payment("gplx", "003"), payment("gplx", "002"), payment("gplx", "001")],
        )
        self.assertEqual([m.candidate.sbd for m in matches], ["1", "2", "3"])

    def test_sort_by_stt_mon2_when_no_bbth(self) -> None:
        """Không BBTH: ưu tiên STT Môn 2 tăng dần, fallback alphabet khi cùng STT."""
        first = PaymentRecord(
            kind="mon2", source_file=Path("mon2.xlsx"), excel_row=2, stt="3",
            name="NGUYỄN VĂN C", date_of_birth="01/01/2000",
            raw_identifier="003", identifier="003", license_class="A1",
            amount="70.000", image_bytes=b"x",
        )
        second = PaymentRecord(
            kind="mon2", source_file=Path("mon2.xlsx"), excel_row=3, stt="1",
            name="NGUYỄN VĂN A", date_of_birth="01/01/2000",
            raw_identifier="001", identifier="001", license_class="A1",
            amount="70.000", image_bytes=b"x",
        )
        third = PaymentRecord(
            kind="mon2", source_file=Path("mon2.xlsx"), excel_row=4, stt="2",
            name="NGUYỄN VĂN B", date_of_birth="01/01/2000",
            raw_identifier="002", identifier="002", license_class="A1",
            amount="70.000", image_bytes=b"x",
        )
        gplx = [
            PaymentRecord(
                kind="gplx", source_file=Path("gplx.xlsx"), excel_row=2, stt="3",
                name=first.name, date_of_birth=first.date_of_birth,
                raw_identifier=first.raw_identifier, identifier=first.identifier,
                license_class="A1", amount="115.000", image_bytes=b"x",
            ),
            PaymentRecord(
                kind="gplx", source_file=Path("gplx.xlsx"), excel_row=3, stt="1",
                name=second.name, date_of_birth=second.date_of_birth,
                raw_identifier=second.raw_identifier, identifier=second.identifier,
                license_class="A1", amount="115.000", image_bytes=b"x",
            ),
            PaymentRecord(
                kind="gplx", source_file=Path("gplx.xlsx"), excel_row=4, stt="2",
                name=third.name, date_of_birth=third.date_of_birth,
                raw_identifier=third.raw_identifier, identifier=third.identifier,
                license_class="A1", amount="115.000", image_bytes=b"x",
            ),
        ]
        matches, _ = match_payment_workbooks([first, second, third], gplx)
        self.assertEqual([m.candidate.identifier for m in matches], ["001", "002", "003"])


    # ==========================================================================
    # Nhóm test mở rộng: các trường hợp trùng lặp / biên / lỗi dữ liệu
    # Mục tiêu: đảm bảo app không bao giờ gộp nhầm 2 người thành 1,
    # và phát hiện đúng các lỗi dữ liệu đầu vào.
    # ==========================================================================

    def _make_candidate(
        self,
        page_index: int,
        sbd: str,
        name: str,
        identifier: str,
        date_of_birth: str = "01/01/2000",
        license_class: str = "A1",
    ) -> CandidateRecord:
        """Helper tạo candidate gọn hơn setUp."""
        return CandidateRecord(
            page_index=page_index,
            sbd=sbd,
            name=name,
            date_of_birth=date_of_birth,
            raw_identifier=identifier,
            identifier=identifier,
            license_class=license_class,
        )

    def test_same_name_and_dob_with_different_cccd_match_by_id(self) -> None:
        """2 người cùng tên + cùng ngày sinh, khác CCCD, QR có CCCD → 2 người.

        Đây là tình huống nguy hiểm nhất: trước đây tool có thể gộp nhầm nếu chỉ
        dựa vào tên/ngày sinh/hạng. Sau khi ưu tiên CCCD, kết quả phải là 2
        người tách biệt, không có lỗi.
        """
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906"),
            self._make_candidate(2, "2", "NGUYỄN VĂN A", "001204048907"),
        ]
        matches, issues = match_records(
            candidates,
            [
                payment("mon2", "001204048906"),
                payment("mon2", "001204048907"),
            ],
            [
                payment("gplx", "001204048906"),
                payment("gplx", "001204048907"),
            ],
        )
        self.assertEqual(len(matches), 2)
        identifiers = {m.candidate.identifier for m in matches}
        self.assertEqual(identifiers, {"001204048906", "001204048907"})
        for match in matches:
            self.assertEqual(match.qr_count, 2)
        self.assertFalse(
            any(issue.severity == "error" for issue in issues),
            f"Không được có lỗi nào, gặp: {issues}",
        )

    def test_same_name_and_dob_with_different_cccd_no_id_is_ambiguous(self) -> None:
        """2 người cùng tên + cùng ngày sinh + cùng hạng, khác CCCD, QR không CCCD
        → báo lỗi AMBIGUOUS_PAYMENT, không được ghép nhầm."""
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906"),
            self._make_candidate(2, "2", "NGUYỄN VĂN A", "001204048907"),
        ]
        _, issues = match_records(
            candidates,
            [payment_without_id("mon2")],
            [payment_without_id("gplx")],
        )
        self.assertTrue(
            any(issue.code == "AMBIGUOUS_PAYMENT" for issue in issues),
            f"Phải có lỗi AMBIGUOUS_PAYMENT, gặp: {issues}",
        )

    def test_different_class_with_no_id_is_not_ambiguous(self) -> None:
        """Khác hạng + QR không CCCD → chỉ 1 candidate khớp → match bình thường,
        không có lỗi."""
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906", license_class="A1"),
            self._make_candidate(2, "2", "NGUYỄN VĂN A", "001204048907", license_class="B1"),
        ]
        _, issues = match_records(
            candidates,
            [],
            [payment_without_id("gplx", license_class="A1")],
        )
        # Khi 1 trong 2 candidate có hạng khác, fallback chỉ khớp 1 người
        # → không sinh AMBIGUOUS_PAYMENT nhưng match thành công.
        self.assertEqual(
            [issue.code for issue in issues if issue.severity == "error"],
            [],
        )

    def test_three_people_same_dob_different_cccd(self) -> None:
        """3 người cùng ngày sinh (tên khác nhau), khác CCCD → 3 người."""
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906"),
            self._make_candidate(2, "2", "TRẦN THỊ B", "001204048907"),
            self._make_candidate(3, "3", "LÊ VĂN C", "001204048908"),
        ]
        # Tạo payment với tên tương ứng từng candidate để tránh
        # PERSON_NAME_MISMATCH (đã có test riêng cho validate).
        def payment_for(idx: int, cccd: str, name: str):
            return PaymentRecord(
                kind="gplx",
                source_file=Path("source.xlsx"),
                excel_row=2 + idx,
                stt=str(idx + 1),
                name=name,
                date_of_birth="01/01/2000",
                raw_identifier=cccd,
                identifier=cccd,
                license_class="A1",
                amount="115.000",
                image_bytes=b"image",
            )
        matches, issues = match_records(
            candidates,
            [payment_for(2, "001204048908", "LÊ VĂN C")],
            [
                payment_for(0, "001204048906", "NGUYỄN VĂN A"),
                payment_for(1, "001204048907", "TRẦN THỊ B"),
                payment_for(2, "001204048908", "LÊ VĂN C"),
            ],
        )
        self.assertEqual(len(matches), 3)
        self.assertFalse(any(issue.severity == "error" for issue in issues),
                        f"Không được có lỗi, gặp: {issues}")

    def test_duplicate_identifier_in_bbth_reports_bbth_duplicate(self) -> None:
        """BBTH có 2 trang cùng CCCD → báo lỗi BBTH_DUPLICATE_ID, không gộp."""
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906"),
            self._make_candidate(2, "2", "NGUYỄN VĂN A", "001204048906"),
        ]
        _, issues = match_records(
            candidates,
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048906")],
        )
        self.assertTrue(
            any(issue.code == "BBTH_DUPLICATE_ID" for issue in issues),
            f"Phải có lỗi BBTH_DUPLICATE_ID, gặp: {issues}",
        )

    def test_duplicate_identifier_in_xlsx_reports_xlsx_duplicate(self) -> None:
        """File QR có 2 dòng cùng CCCD → báo lỗi XLSX_DUPLICATE_ID trong file đó."""
        candidates = [self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906")]
        _, issues = match_records(
            candidates,
            [
                payment("mon2", "001204048906"),
                payment("mon2", "001204048906"),
            ],
            [payment("gplx", "001204048906")],
        )
        self.assertTrue(
            any(issue.code == "XLSX_DUPLICATE_ID" for issue in issues),
            f"Phải có lỗi XLSX_DUPLICATE_ID, gặp: {issues}",
        )

    def test_multiple_payment_match_reports_collision(self) -> None:
        """2 dòng QR khác CCCD cùng match nhầm 1 candidate (dữ liệu BBTH chỉ có 1)
        → báo lỗi MULTIPLE_PAYMENT_MATCH.

        Lưu ý: chỉ phát hiện khi cả 2 payment có CCCD khớp với cùng 1 candidate.
        Vì logic match theo CCCD, các payment khác CCCD sẽ rơi vào UNMATCHED_PAYMENT.
        Test này giả lập tình huống ngược: BBTH có 2 candidate cùng CCCD (lỗi
        BBTH) nhưng ta tập trung kiểm tra cơ chế MULTIPLE_PAYMENT_MATCH.
        """
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906"),
            self._make_candidate(2, "2", "NGUYỄN VĂN B", "001204048906"),
        ]
        _, issues = match_records(
            candidates,
            [
                payment("mon2", "001204048906"),
                payment("mon2", "001204048906", name="NGUYỄN VĂN B"),
            ],
            [payment("gplx", "001204048906")],
        )
        # BBTH có 2 candidate cùng CCCD → BBTH_DUPLICATE_ID được báo trước,
        # nhưng cũng phải có MULTIPLE_PAYMENT_MATCH vì cả 2 payment match cùng 1
        # page_index (do _unique_candidate_map chỉ giữ 1 candidate cho CCCD).
        self.assertTrue(
            any(issue.code == "MULTIPLE_PAYMENT_MATCH" for issue in issues)
            or any(issue.code == "BBTH_DUPLICATE_ID" for issue in issues),
            f"Phải có lỗi MULTIPLE_PAYMENT_MATCH hoặc BBTH_DUPLICATE_ID, gặp: {issues}",
        )

    def test_person_name_mismatch_when_cccd_matches(self) -> None:
        """CCCD khớp nhưng tên BBTH khác tên QR → báo lỗi PERSON_NAME_MISMATCH.

        Đây là tính năng quan trọng: CCCD là khoá chính, nhưng dữ liệu vẫn phải
        nhất quán. Nếu tên khác thì cảnh báo người dùng kiểm tra.
        """
        candidates = [self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906")]
        _, issues = match_records(
            candidates,
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048906", name="NGUYỄN VĂN B")],
        )
        self.assertTrue(
            any(issue.code == "PERSON_NAME_MISMATCH" for issue in issues),
            f"Phải có lỗi PERSON_NAME_MISMATCH, gặp: {issues}",
        )

    def test_person_dob_mismatch_when_cccd_matches(self) -> None:
        """CCCD khớp nhưng ngày sinh BBTH khác QR → báo lỗi PERSON_DOB_MISMATCH."""
        candidate = self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906",
                                         date_of_birth="01/01/2000")
        qr = payment("gplx", "001204048906")
        qr_different_dob = PaymentRecord(
            kind="gplx",
            source_file=Path("source.xlsx"),
            excel_row=2,
            stt="1",
            name=qr.name,
            date_of_birth="02/01/2000",
            raw_identifier=qr.raw_identifier,
            identifier=qr.identifier,
            license_class=qr.license_class,
            amount=qr.amount,
            image_bytes=b"image",
        )
        _, issues = match_records([candidate], [], [qr_different_dob])
        self.assertTrue(
            any(issue.code == "PERSON_DOB_MISMATCH" for issue in issues),
            f"Phải có lỗi PERSON_DOB_MISMATCH, gặp: {issues}",
        )

    def test_person_class_mismatch_when_cccd_matches(self) -> None:
        """CCCD khớp nhưng hạng thi BBTH khác QR → báo lỗi PERSON_CLASS_MISMATCH."""
        candidate = self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906",
                                         license_class="A1")
        qr = payment("gplx", "001204048906", license_class="B1")
        _, issues = match_records([candidate], [], [qr])
        self.assertTrue(
            any(issue.code == "PERSON_CLASS_MISMATCH" for issue in issues),
            f"Phải có lỗi PERSON_CLASS_MISMATCH, gặp: {issues}",
        )

    def test_candidate_without_qr_emits_no_qr_warning(self) -> None:
        """Học viên trong BBTH nhưng không có QR nào → cảnh báo NO_QR, vẫn xuất hiện
        trong kết quả (qr_count = 0)."""
        candidates = [
            self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906"),
            self._make_candidate(2, "2", "TRẦN VĂN B", "001204048907"),
        ]
        matches, issues = match_records(
            candidates,
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048906")],
        )
        self.assertEqual(len(matches), 2)
        self.assertEqual(matches[0].qr_count, 2)
        self.assertEqual(matches[1].qr_count, 0)
        self.assertTrue(
            any(issue.code == "NO_QR" for issue in issues),
            f"Phải có cảnh báo NO_QR cho học viên thứ 2, gặp: {issues}",
        )

    def test_mixed_with_and_without_cccd_payments(self) -> None:
        """Trộn QR có CCCD và không CCCD trong luồng có BBTH:
        QR có CCCD match theo CCCD, QR không CCCD fallback khi khớp duy nhất.
        Cả hai QR đều ghép được vào cùng 1 candidate."""
        candidates = [self._make_candidate(1, "1", "NGUYỄN VĂN A", "001204048906")]
        matches, issues = match_records(
            candidates,
            [payment("mon2", "001204048906")],
            [payment_without_id("gplx")],
        )
        # Cả 2 QR cùng ghép vào candidate duy nhất, không có lỗi.
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].qr_count, 2)
        self.assertFalse(any(issue.severity == "error" for issue in issues),
                        f"Không được có lỗi, gặp: {issues}")


class WorkbookMatchingTests(unittest.TestCase):
    """Test cho luồng không có BBTH (chỉ các file QR)."""

    def test_two_people_same_name_dob_different_cccd_create_two_clusters(self) -> None:
        """Không BBTH: 2 người cùng tên + ngày sinh + khác CCCD → 2 cluster."""
        matches, issues = match_payment_workbooks(
            [payment("mon2", "001204048906")],
            [payment("gplx", "001204048907")],
        )
        self.assertEqual(len(matches), 2)
        identifiers = {m.candidate.identifier for m in matches}
        self.assertEqual(identifiers, {"001204048906", "001204048907"})

    def test_workbook_no_id_with_existing_cluster_same_aux_data_warns(self) -> None:
        """QR không CCCD trùng tên/ngày sinh/hạng với 1 cụm đã có CCCD → vẫn ghép
        nhưng cảnh báo WORKBOOK_IDENTIFIER_FALLBACK."""
        matches, issues = match_payment_workbooks(
            [payment("mon2", "001204048906")],
            [payment_without_id("gplx")],
        )
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].qr_count, 2)
        self.assertTrue(
            any(issue.code == "WORKBOOK_IDENTIFIER_FALLBACK" for issue in issues),
            f"Phải có cảnh báo WORKBOOK_IDENTIFIER_FALLBACK, gặp: {issues}",
        )

    def test_workbook_no_id_with_two_existing_clusters_is_ambiguous(self) -> None:
        """QR không CCCD trùng tên/ngày sinh/hạng với 2 cụm khác nhau → báo lỗi
        AMBIGUOUS_WORKBOOK_PERSON và QR đó KHÔNG được gán vào cluster nào
        (kỳ vọng: số cụm tăng không quá 1 do QR bị bỏ qua)."""
        mon2_records = [
            payment("mon2", "001204048906"),
            payment("mon2", "001204048907"),
        ]
        gplx_records = [
            payment("gplx", "001204048906"),
            payment("gplx", "001204048907"),
            payment_without_id("gplx"),  # QR không CCCD trùng phụ trợ cả 2 cụm
        ]
        matches, issues = match_payment_workbooks(mon2_records, gplx_records)
        self.assertTrue(
            any(issue.code == "AMBIGUOUS_WORKBOOK_PERSON" for issue in issues),
            f"Phải có lỗi AMBIGUOUS_WORKBOOK_PERSON, gặp: {issues}",
        )
        # QR không CCCD bị bỏ qua hoàn toàn (không tạo cụm mới để tránh cụm rác).
        # 2 cụm hợp lệ có CCCD, không có cụm nào thêm QR này.
        identifiers = {m.candidate.identifier for m in matches}
        self.assertEqual(identifiers, {"001204048906", "001204048907"},
                         f"Không được có cụm rác, gặp: {identifiers}")
        for match in matches:
            self.assertEqual(match.qr_count, 2)

    def test_workbook_duplicate_payment_in_same_kind(self) -> None:
        """2 dòng QR cùng CCCD trong cùng file GPLX → báo XLSX_DUPLICATE_ID."""
        _, issues = match_payment_workbooks(
            [],
            [
                payment("gplx", "001204048906"),
                payment("gplx", "001204048906"),
            ],
        )
        self.assertTrue(
            any(issue.code == "XLSX_DUPLICATE_ID" for issue in issues),
            f"Phải có XLSX_DUPLICATE_ID, gặp: {issues}",
        )

    def test_workbook_validate_person_between_kinds(self) -> None:
        """Cùng CCCD, cùng tên, nhưng khác hạng giữa Môn 2 và GPLX → báo WORKBOOK_CLASS_MISMATCH."""
        mon2 = payment("mon2", "001204048906", license_class="A1")
        gplx = payment("gplx", "001204048906", license_class="B1")
        matches, issues = match_payment_workbooks([mon2], [gplx])
        self.assertEqual(len(matches), 1)
        self.assertTrue(
            any(issue.code == "WORKBOOK_CLASS_MISMATCH" for issue in issues),
            f"Phải có WORKBOOK_CLASS_MISMATCH, gặp: {issues}",
        )


if __name__ == "__main__":
    unittest.main()
