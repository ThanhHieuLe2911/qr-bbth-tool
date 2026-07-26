from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .models import CandidateRecord, Issue, MatchedCandidate, PaymentKind, PaymentRecord
from .utils import normalize_license_class, normalize_name


def _unique_candidate_map(records: list[CandidateRecord], issues: list[Issue]) -> dict[str, CandidateRecord]:
    grouped: dict[str, list[CandidateRecord]] = defaultdict(list)
    for record in records:
        if record.identifier:
            grouped[record.identifier].append(record)

    result: dict[str, CandidateRecord] = {}
    for identifier, values in grouped.items():
        if len(values) > 1:
            pages = ", ".join(str(value.page_index) for value in values)
            issues.append(Issue("error", "BBTH_DUPLICATE_ID", f"Định danh {identifier} bị trùng tại các trang {pages}."))
        else:
            result[identifier] = values[0]
    return result


def _unique_payment_map(records: list[PaymentRecord], label: str, issues: list[Issue]) -> dict[str, PaymentRecord]:
    grouped: dict[str, list[PaymentRecord]] = defaultdict(list)
    for record in records:
        if record.identifier:
            grouped[record.identifier].append(record)

    result: dict[str, PaymentRecord] = {}
    for identifier, values in grouped.items():
        if len(values) > 1:
            rows = ", ".join(str(value.excel_row) for value in values)
            issues.append(Issue("error", "XLSX_DUPLICATE_ID", f"File QR {label}: định danh {identifier} bị trùng tại dòng {rows}."))
        else:
            result[identifier] = values[0]
    return result


def _auxiliary_data_matches(candidate: CandidateRecord, payment: PaymentRecord) -> bool:
    candidate_class = normalize_license_class(candidate.license_class)
    payment_class = normalize_license_class(payment.license_class)
    return bool(
        candidate.date_of_birth
        and candidate.date_of_birth == payment.date_of_birth
        and candidate_class
        and candidate_class == payment_class
    )


def _payment_auxiliary_data_matches(reference: PaymentRecord, payment: PaymentRecord) -> bool:
    reference_class = normalize_license_class(reference.license_class)
    payment_class = normalize_license_class(payment.license_class)
    return bool(
        reference.date_of_birth
        and reference.date_of_birth == payment.date_of_birth
        and reference_class
        and reference_class == payment_class
    )


@dataclass
class _PaymentCluster:
    reference: PaymentRecord
    payments: dict[PaymentKind, PaymentRecord] = field(default_factory=dict)

    @property
    def identifiers(self) -> set[str]:
        return {record.identifier for record in self.payments.values() if record.identifier}


def _assign_payment_records(
    candidate_map: dict[str, CandidateRecord],
    payment_map: dict[str, PaymentRecord],
    label: str,
    issues: list[Issue],
) -> dict[int, PaymentRecord]:
    assignments: dict[int, PaymentRecord] = {}
    candidates = list(candidate_map.values())

    for payment in payment_map.values():
        candidate = candidate_map.get(payment.identifier)
        used_fallback = False
        fallback_name_matches = False

        if candidate is None:
            auxiliary_matches = [item for item in candidates if _auxiliary_data_matches(item, payment)]
            name_matches = [
                item for item in auxiliary_matches
                if normalize_name(item.name) == normalize_name(payment.name)
            ]

            if len(name_matches) == 1:
                candidate = name_matches[0]
                used_fallback = True
                fallback_name_matches = True
            elif len(name_matches) > 1 or (not name_matches and len(auxiliary_matches) > 1):
                ambiguous = name_matches or auxiliary_matches
                sbds = ", ".join(item.sbd for item in ambiguous)
                issues.append(Issue(
                    "error",
                    "AMBIGUOUS_PAYMENT",
                    f"File QR {label}, dòng {payment.excel_row}: không thể xác định duy nhất học viên "
                    f"bằng ngày sinh và hạng thi; các SBD phù hợp: {sbds}.",
                ))
                continue
            elif len(auxiliary_matches) == 1:
                candidate = auxiliary_matches[0]
                used_fallback = True
            else:
                issues.append(Issue(
                    "error",
                    "UNMATCHED_PAYMENT",
                    f"File QR {label}, dòng {payment.excel_row}: {payment.name} ({payment.raw_identifier}) "
                    "không có trong Biên bản tổng hợp và không khớp duy nhất theo ngày sinh, hạng thi.",
                ))
                continue

        if candidate.page_index in assignments:
            previous = assignments[candidate.page_index]
            issues.append(Issue(
                "error",
                "MULTIPLE_PAYMENT_MATCH",
                f"File QR {label}: các dòng {previous.excel_row} và {payment.excel_row} cùng được ghép "
                f"với SBD {candidate.sbd}.",
            ))
            continue

        assignments[candidate.page_index] = payment
        if used_fallback:
            matched_fields = "họ tên, ngày sinh và hạng thi" if fallback_name_matches else "ngày sinh và hạng thi"
            issues.append(Issue(
                "warning",
                "IDENTIFIER_FALLBACK_MATCH",
                f"File QR {label}, dòng {payment.excel_row}: định danh {payment.raw_identifier} khác BBTH "
                f"{candidate.raw_identifier}; đã ghép với SBD {candidate.sbd} vì {matched_fields} trùng khớp.",
            ))

    return assignments


def _validate_person(candidate: CandidateRecord, payment: PaymentRecord, label: str, issues: list[Issue]) -> None:
    name_matches = normalize_name(candidate.name) == normalize_name(payment.name)
    date_matches = candidate.date_of_birth == payment.date_of_birth
    class_matches = (
        bool(normalize_license_class(candidate.license_class))
        and normalize_license_class(candidate.license_class) == normalize_license_class(payment.license_class)
    )

    if not name_matches:
        if date_matches and class_matches:
            issues.append(Issue(
                "warning",
                "PERSON_NAME_FALLBACK",
                f"SBD {candidate.sbd}, định danh {candidate.identifier}: họ tên BBTH “{candidate.name}” "
                f"khác file {label} “{payment.name}”, nhưng ngày sinh và hạng thi trùng khớp.",
            ))
        else:
            issues.append(Issue(
                "error",
                "PERSON_NAME_MISMATCH",
                f"SBD {candidate.sbd}, định danh {candidate.identifier}: họ tên BBTH “{candidate.name}” "
                f"khác file {label} “{payment.name}”.",
            ))
    if not date_matches:
        issues.append(Issue(
            "error",
            "PERSON_DOB_MISMATCH",
            f"SBD {candidate.sbd}, định danh {candidate.identifier}: ngày sinh BBTH {candidate.date_of_birth} "
            f"khác file {label} {payment.date_of_birth}.",
        ))
    if not class_matches:
        issues.append(Issue(
            "error",
            "PERSON_CLASS_MISMATCH",
            f"SBD {candidate.sbd}, định danh {candidate.identifier}: hạng thi BBTH {candidate.license_class} "
            f"khác file {label} {payment.license_class}.",
        ))


def match_records(
    candidates: list[CandidateRecord],
    mon2_records: list[PaymentRecord],
    gplx_records: list[PaymentRecord],
    mon3_records: list[PaymentRecord] | None = None,
    initial_issues: list[Issue] | None = None,
) -> tuple[list[MatchedCandidate], list[Issue]]:
    issues = list(initial_issues or [])
    candidate_map = _unique_candidate_map(candidates, issues)
    mon2_map = _unique_payment_map(mon2_records, "Môn 2", issues)
    mon3_map = _unique_payment_map(mon3_records or [], "Môn 3", issues)
    gplx_map = _unique_payment_map(gplx_records, "GPLX", issues)
    mon2_assignments = _assign_payment_records(candidate_map, mon2_map, "Môn 2", issues)
    mon3_assignments = _assign_payment_records(candidate_map, mon3_map, "Môn 3", issues)
    gplx_assignments = _assign_payment_records(candidate_map, gplx_map, "GPLX", issues)

    matches: list[MatchedCandidate] = []
    for candidate in sorted(candidates, key=lambda item: item.page_index):
        mon2 = mon2_assignments.get(candidate.page_index)
        mon3 = mon3_assignments.get(candidate.page_index)
        gplx = gplx_assignments.get(candidate.page_index)
        if mon2:
            _validate_person(candidate, mon2, "Môn 2", issues)
        if mon3:
            _validate_person(candidate, mon3, "Môn 3", issues)
        if gplx:
            _validate_person(candidate, gplx, "GPLX", issues)
        if not mon2 and not mon3 and not gplx:
            issues.append(Issue(
                "warning",
                "NO_QR",
                f"SBD {candidate.sbd}: {candidate.name} không có QR trong các file đã chọn.",
            ))
        matches.append(MatchedCandidate(candidate=candidate, mon2=mon2, mon3=mon3, gplx=gplx))

    return matches, issues


def _validate_workbook_person(
    reference: PaymentRecord,
    payment: PaymentRecord,
    label: str,
    issues: list[Issue],
) -> None:
    name_matches = normalize_name(reference.name) == normalize_name(payment.name)
    date_matches = reference.date_of_birth == payment.date_of_birth
    class_matches = (
        bool(normalize_license_class(reference.license_class))
        and normalize_license_class(reference.license_class) == normalize_license_class(payment.license_class)
    )
    person = reference.name or reference.raw_identifier

    if not name_matches:
        if date_matches and class_matches:
            issues.append(Issue(
                "warning",
                "WORKBOOK_NAME_FALLBACK",
                f"Học viên {person}: họ tên giữa các file Excel khác nhau tại file {label}, "
                "nhưng ngày sinh và hạng thi trùng khớp.",
            ))
        else:
            issues.append(Issue(
                "error",
                "WORKBOOK_NAME_MISMATCH",
                f"Học viên {person}: họ tên không khớp với file {label} dòng {payment.excel_row}.",
            ))
    if not date_matches:
        issues.append(Issue(
            "error",
            "WORKBOOK_DOB_MISMATCH",
            f"Học viên {person}: ngày sinh {reference.date_of_birth} khác file {label} "
            f"{payment.date_of_birth}.",
        ))
    if not class_matches:
        issues.append(Issue(
            "error",
            "WORKBOOK_CLASS_MISMATCH",
            f"Học viên {person}: hạng thi {reference.license_class} khác file {label} "
            f"{payment.license_class}.",
        ))


def match_payment_workbooks(
    mon2_records: list[PaymentRecord],
    gplx_records: list[PaymentRecord],
    mon3_records: list[PaymentRecord] | None = None,
    initial_issues: list[Issue] | None = None,
) -> tuple[list[MatchedCandidate], list[Issue]]:
    """Hợp nhất học viên từ các file QR khi không có Biên bản tổng hợp."""
    issues = list(initial_issues or [])
    mon2_map = _unique_payment_map(mon2_records, "Môn 2", issues)
    mon3_map = _unique_payment_map(mon3_records or [], "Môn 3", issues)
    gplx_map = _unique_payment_map(gplx_records, "GPLX", issues)
    clusters: list[_PaymentCluster] = []

    # Ưu tiên GPLX làm nguồn thông tin đại diện vì đây thường là danh sách đầy đủ nhất.
    sources = (
        ("GPLX", list(gplx_map.values())),
        ("Môn 3", list(mon3_map.values())),
        ("Môn 2", list(mon2_map.values())),
    )
    for label, records in sources:
        for payment in records:
            exact_matches = [cluster for cluster in clusters if payment.identifier in cluster.identifiers]
            cluster: _PaymentCluster | None = None
            used_fallback = False
            fallback_name_matches = False

            if len(exact_matches) == 1:
                cluster = exact_matches[0]
            elif len(exact_matches) > 1:
                issues.append(Issue(
                    "error",
                    "AMBIGUOUS_WORKBOOK_ID",
                    f"File QR {label}, dòng {payment.excel_row}: định danh {payment.raw_identifier} "
                    "đang thuộc nhiều học viên đã hợp nhất.",
                ))
                continue
            else:
                auxiliary_matches = [
                    item for item in clusters
                    if payment.kind not in item.payments
                    if _payment_auxiliary_data_matches(item.reference, payment)
                ]
                name_matches = [
                    item for item in auxiliary_matches
                    if normalize_name(item.reference.name) == normalize_name(payment.name)
                ]
                if len(name_matches) == 1:
                    cluster = name_matches[0]
                    used_fallback = True
                    fallback_name_matches = True
                elif len(name_matches) > 1 or (not name_matches and len(auxiliary_matches) > 1):
                    issues.append(Issue(
                        "error",
                        "AMBIGUOUS_WORKBOOK_PERSON",
                        f"File QR {label}, dòng {payment.excel_row}: không thể xác định duy nhất học viên "
                        "bằng ngày sinh và hạng thi.",
                    ))
                    continue
                elif len(auxiliary_matches) == 1:
                    cluster = auxiliary_matches[0]
                    used_fallback = True

            if cluster is None:
                clusters.append(_PaymentCluster(reference=payment, payments={payment.kind: payment}))
                continue
            if payment.kind in cluster.payments:
                previous = cluster.payments[payment.kind]
                issues.append(Issue(
                    "error",
                    "MULTIPLE_WORKBOOK_PAYMENT",
                    f"File QR {label}: các dòng {previous.excel_row} và {payment.excel_row} cùng thuộc "
                    f"học viên {cluster.reference.name}.",
                ))
                continue

            cluster.payments[payment.kind] = payment
            if used_fallback:
                matched_fields = "họ tên, ngày sinh và hạng thi" if fallback_name_matches else "ngày sinh và hạng thi"
                issues.append(Issue(
                    "warning",
                    "WORKBOOK_IDENTIFIER_FALLBACK",
                    f"File QR {label}, dòng {payment.excel_row}: định danh {payment.raw_identifier} khác "
                    f"{cluster.reference.raw_identifier}; đã hợp nhất vì {matched_fields} trùng khớp.",
                ))

    matches: list[MatchedCandidate] = []
    labels = {"mon2": "Môn 2", "mon3": "Môn 3", "gplx": "GPLX"}
    for page_index, cluster in enumerate(clusters, start=1):
        reference = cluster.reference
        candidate = CandidateRecord(
            page_index=page_index,
            sbd="",
            name=reference.name,
            date_of_birth=reference.date_of_birth,
            raw_identifier=reference.raw_identifier,
            identifier=reference.identifier,
            license_class=reference.license_class,
        )
        for kind, payment in cluster.payments.items():
            if payment is not reference:
                _validate_workbook_person(reference, payment, labels[kind], issues)
        matches.append(MatchedCandidate(
            candidate=candidate,
            mon2=cluster.payments.get("mon2"),
            mon3=cluster.payments.get("mon3"),
            gplx=cluster.payments.get("gplx"),
        ))

    return matches, issues
