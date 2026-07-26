import unittest
from pathlib import Path

from app.models import CandidateRecord, MatchedCandidate, PaymentRecord
from app.payment_rules import classify_payment_purposes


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


class PaymentRulesTests(unittest.TestCase):
    def test_learns_changed_road_fee_and_classifies_mon2(self) -> None:
        full_id = "001204048900"
        two_subject_id = "001204048901"
        full = matched(
            full_id,
            mon2=payment("mon2", full_id, "200.000"),
            mon3=payment("mon3", full_id, "100.000"),
            gplx=payment("gplx", full_id, "115.000"),
        )
        two_subject = matched(
            two_subject_id,
            mon2=payment("mon2", two_subject_id, "100.000"),
            gplx=payment("gplx", two_subject_id, "115.000"),
        )

        classified, issues = classify_payment_purposes([full, two_subject], mon3_enabled=True)

        self.assertEqual(classified[0].mon2.purpose, "hinh")  # type: ignore[union-attr]
        self.assertEqual(classified[0].mon3.purpose, "duong_truong")  # type: ignore[union-attr]
        self.assertEqual(classified[1].mon2.purpose, "duong_truong")  # type: ignore[union-attr]
        self.assertFalse(any(issue.severity == "error" for issue in issues))

    def test_duplicate_road_payment_blocks_export(self) -> None:
        identifier = "001204048900"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, "100.000"),
            mon3=payment("mon3", identifier, "100.000"),
            gplx=payment("gplx", identifier, "115.000"),
        )

        _, issues = classify_payment_purposes([match], mon3_enabled=True)

        self.assertTrue(any(issue.code == "DUPLICATE_PAYMENT_PURPOSE" for issue in issues))

    def test_motorcycle_mon2_is_practical_fee_without_mon3(self) -> None:
        identifier = "001204048900"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, "70.000", license_class="A1m"),
            gplx=payment("gplx", identifier, "115.000", license_class="A1m"),
        )

        classified, issues = classify_payment_purposes([match], mon3_enabled=False)

        self.assertEqual(classified[0].mon2.purpose, "thuc_hanh")  # type: ignore[union-attr]
        self.assertFalse(any(issue.severity == "error" for issue in issues))

    def test_automobile_without_mon3_cannot_be_classified_safely(self) -> None:
        identifier = "001204048900"
        match = matched(
            identifier,
            mon2=payment("mon2", identifier, "100.000"),
            gplx=payment("gplx", identifier, "115.000"),
        )

        _, issues = classify_payment_purposes([match], mon3_enabled=False)

        self.assertTrue(any(issue.code == "MISSING_ROAD_FEE_SOURCE" for issue in issues))

    def test_multiple_road_fees_for_same_class_are_ambiguous(self) -> None:
        first_id = "001204048900"
        second_id = "001204048901"
        matches = [
            matched(first_id, mon3=payment("mon3", first_id, "100.000")),
            matched(second_id, mon3=payment("mon3", second_id, "120.000")),
        ]

        _, issues = classify_payment_purposes(matches, mon3_enabled=True)

        self.assertTrue(any(issue.code == "AMBIGUOUS_ROAD_FEE" for issue in issues))


if __name__ == "__main__":
    unittest.main()
