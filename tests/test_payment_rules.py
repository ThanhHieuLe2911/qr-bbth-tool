import unittest
from pathlib import Path

from app.models import CandidateRecord, MatchedCandidate, PaymentRecord
from app.payment_rules import (
    HINH_FEE,
    DUONG_TRUONG_FEE,
    GPLX_FEE,
    THUC_HANH_FEE,
    classify_payment_purposes,
)


def payment(kind: str, identifier: str, amount: str, license_class: str = "B") -> PaymentRecord:
    return PaymentRecord(
        kind=kind,  # type: ignore[arg-type]
        source_file=Path(f"{kind}.xlsx"),
        excel_row=2,
        stt="1",
        name=f"NGUYỄN VĂN {identifier[-1]}",
        date_of_birth="01/01/2000",
        raw_identifier=identifier,
        identifier=identifier,
        license_class=license_class,
        amount=amount,
        image_bytes=b"image",
    )


def matched(
    identifier: str,
    *,
    mon2: PaymentRecord | None = None,
    mon3: PaymentRecord | None = None,
    gplx: PaymentRecord | None = None,
) -> MatchedCandidate:
    reference = gplx or mon3 or mon2
    assert reference is not None
    candidate = CandidateRecord(
        page_index=int(identifier[-1]) + 1,
        sbd=identifier[-1],
        name=reference.name,
        date_of_birth=reference.date_of_birth,
        raw_identifier=identifier,
        identifier=identifier,
        license_class=reference.license_class,
    )
    return MatchedCandidate(candidate=candidate, mon2=mon2, mon3=mon3, gplx=gplx)


def format_amount(value: int) -> str:
    return f"{value:,}".replace(",", ".")


class PaymentRulesTests(unittest.TestCase):
    def test_automobile_amount_classifies_correctly(self) -> None:
        identifier = "001204048900"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, format_amount(HINH_FEE)),
            mon3=payment("mon3", identifier, format_amount(DUONG_TRUONG_FEE)),
            gplx=payment("gplx", identifier, format_amount(GPLX_FEE)),
        )
        classified, issues = classify_payment_purposes([match])
        self.assertEqual(classified[0].mon2.purpose, "hinh")  # type: ignore[union-attr]
        self.assertEqual(classified[0].mon3.purpose, "duong_truong")  # type: ignore[union-attr]
        self.assertEqual(classified[0].gplx.purpose, "gplx")  # type: ignore[union-attr]
        self.assertFalse(any(issue.severity == "error" for issue in issues))

    def test_motorcycle_amount_classifies_thuc_hanh(self) -> None:
        """Mô tô: Môn 2 thực hành = 70.000 → thuc_hanh."""
        identifier = "001204048900"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, format_amount(THUC_HANH_FEE), license_class="A1m"),
            gplx=payment("gplx", identifier, format_amount(GPLX_FEE), license_class="A1m"),
        )
        classified, issues = classify_payment_purposes([match])
        self.assertEqual(classified[0].mon2.purpose, "thuc_hanh")  # type: ignore[union-attr]
        self.assertFalse(any(issue.severity == "error" for issue in issues))

    def test_mon2_with_gplx_amount_is_gplx(self) -> None:
        """Trường hợp NGUYỄN TUẤN ANH: QR ở Mon 2 nhưng mệnh giá 115k → GPLX."""
        identifier = "096092007434"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, format_amount(GPLX_FEE)),
        )
        classified, issues = classify_payment_purposes([match])
        self.assertEqual(classified[0].mon2.purpose, "gplx")  # type: ignore[union-attr]
        self.assertFalse(any(issue.severity == "error" for issue in issues))

    def test_unrecognized_amount_reports_error(self) -> None:
        identifier = "001204048900"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, "200.000"),
            gplx=payment("gplx", identifier, format_amount(GPLX_FEE)),
        )
        _, issues = classify_payment_purposes([match])
        self.assertTrue(any(issue.code == "UNRECOGNIZED_QR_AMOUNT" for issue in issues))

    def test_duplicate_purpose_blocks_export(self) -> None:
        identifier = "001204048900"
        # Hai QR đều 115k → trùng GPLX.
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, format_amount(GPLX_FEE)),
            gplx=payment("gplx", identifier, format_amount(GPLX_FEE)),
        )
        _, issues = classify_payment_purposes([match])
        self.assertTrue(any(issue.code == "DUPLICATE_PAYMENT_PURPOSE" for issue in issues))


if __name__ == "__main__":
    unittest.main()
