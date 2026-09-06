from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .models import CandidateRecord, Issue, MatchedCandidate, PaymentKind, PaymentRecord
from .utils import alphabet_sort_key, normalize_license_class, normalize_name, numeric_stt_sort_key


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
        # Khoá chính là CCCD; QR không có CCCD sẽ được xử lý ở bước ghép bằng
        # fallback tên + ngày sinh + hạng. Tại đây vẫn nhóm theo CCCD để phát
        # hiện trùng lặp trong cùng file.
        key = record.identifier or f"row:{record.excel_row}"
        grouped[key].append(record)

    result: dict[str, PaymentRecord] = {}
    for identifier, values in grouped.items():
        if len(values) > 1:
            if identifier.startswith("row:"):
                rows = ", ".join(str(value.excel_row) for value in values)
                issues.append(Issue("error", "XLSX_DUPLICATE_ROW", f"File QR {label}: có nhiều bản ghi tại dòng {rows}."))
            else:
                rows = ", ".join(str(value.excel_row) for value in values)
                issues.append(Issue("error", "XLSX_DUPLICATE_ID", f"File QR {label}: định danh {identifier} bị trùng tại dòng {rows}."))
        else:
            result[identifier] = values[0]
    return result


def _auxiliary_data_matches(candidate: CandidateRecord, payment: PaymentRecord) -> bool:
    """So khớp khi CCCD trong QR rỗng (dữ liệu cũ).

    Yêu cầu: tên + ngày sinh + hạng đều khớp. Ngày sinh và hạng là hai trường
    có thể trùng giữa nhiều học viên, nên tool CHỈ ghép fallback khi bộ ba
    khớp với đúng một học viên duy nhất.
    """
    candidate_class = normalize_license_class(candidate.license_class)
    payment_class = normalize_license_class(payment.license_class)
    name_matches = normalize_name(candidate.name) == normalize_name(payment.name)
    return bool(
        name_matches
        and candidate.date_of_birth
        and candidate.date_of_birth == payment.date_of_birth
        and candidate_class
        and candidate_class == payment_class
    )


def _payment_auxiliary_data_matches(reference: PaymentRecord, payment: PaymentRecord) -> bool:
    """Phiên bản khi không có BBTH: CCCD trong QR rỗng và file khác đã có CCCD."""
    reference_class = normalize_license_class(reference.license_class)
    payment_class = normalize_license_class(payment.license_class)
    name_matches = normalize_name(reference.name) == normalize_name(payment.name)
    return bool(
        name_matches
        and reference.date_of_birth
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


def _resolve_payment_to_candidate(
    candidate_map: dict[str, CandidateRecord],
    candidates: list[CandidateRecord],
    payment: PaymentRecord,
    label: str,
    issues: list[Issue],
) -> CandidateRecord | None:
    """Tìm học viên tương ứng với QR.

    Ưu tiên tuyệt đối: CCCD trong QR phải trùng CCCD trong BBTH.
    Nếu QR không có CCCD (mã cũ), mới dùng fallback khi tên + ngày sinh + hạng
    khớp duy nhất một học viên.
    """
    if payment.identifier:
        candidate = candidate_map.get(payment.identifier)
        if candidate is not None:
            return candidate
        # CCCD có nhưng không tìm được: báo lỗi và KHÔNG ghép.
        issues.append(Issue(
            "error",
            "UNMATCHED_PAYMENT",
            f"File QR {label}, dòng {payment.excel_row}: {payment.name} ({payment.raw_identifier}) "
            "không có trong Biên bản tổng hợp.",
        ))
        return None

    # QR không có CCCD → fallback theo tên + ngày sinh + hạng.
    auxiliary_matches = [
        item for item in candidates if _auxiliary_data_matches(item, payment)
    ]
    if len(auxiliary_matches) == 1:
        return auxiliary_matches[0]
    if len(auxiliary_matches) > 1:
        sbds = ", ".join(item.sbd for item in auxiliary_matches)
        issues.append(Issue(
            "error",
            "AMBIGUOUS_PAYMENT",
            f"File QR {label}, dòng {payment.excel_row}: QR không có CCCD, các học viên "
            f"trùng tên/ngày sinh/hạng: {sbds}.",
        ))
        return None
    issues.append(Issue(
        "error",
        "UNMATCHED_PAYMENT",
        f"File QR {label}, dòng {payment.excel_row}: {payment.name} (không có CCCD) "
        "không khớp học viên nào trong Biên bản tổng hợp.",
    ))
    return None


def _assign_payment_records(
    candidate_map: dict[str, CandidateRecord],
    payment_map: dict[str, PaymentRecord],
    label: str,
    issues: list[Issue],
) -> dict[int, PaymentRecord]:
    assignments: dict[int, PaymentRecord] = {}
    candidates = list(candidate_map.values())
    # Để có thể báo "trùng dòng QR cho cùng học viên", cần biết payment được
    # gom vào cùng một trang BBTH; chỉ đánh dấu trùng khi payment.identifier
    # rỗng (fallback) hoặc khi chính payment_map đã báo XLSX_DUPLICATE_ID.

    for payment in payment_map.values():
        candidate = _resolve_payment_to_candidate(
            candidate_map, candidates, payment, label, issues
        )
        if candidate is None:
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

    return assignments


def _validate_person(candidate: CandidateRecord, payment: PaymentRecord, label: str, issues: list[Issue]) -> None:
    name_matches = normalize_name(candidate.name) == normalize_name(payment.name)
    date_matches = candidate.date_of_birth == payment.date_of_birth
    class_matches = (
        bool(normalize_license_class(candidate.license_class))
        and normalize_license_class(candidate.license_class) == normalize_license_class(payment.license_class)
    )

    if not name_matches:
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
    # Ưu tiên xếp theo SBD từ file BBTH để thứ tự PDF khớp biên bản tổng hợp.
    # Học viên thiếu SBD (lỗi BBTH) được đẩy xuống cuối và phụ sort theo alphabet.
    for candidate in sorted(
        candidates,
        key=lambda item: (
            int(item.sbd) if item.sbd.isdigit() else (1 << 30),
            alphabet_sort_key(item.name),
        ),
    ):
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


def match_payment_workbooks(
    mon2_records: list[PaymentRecord],
    gplx_records: list[PaymentRecord],
    mon3_records: list[PaymentRecord] | None = None,
    initial_issues: list[Issue] | None = None,
) -> tuple[list[MatchedCandidate], list[Issue]]:
    """Hợp nhất học viên từ các file QR khi không có Biên bản tổng hợp.

    CCCD là khoá duy nhất: cùng CCCD → cùng một học viên. Khi QR không có CCCD
    (dữ liệu cũ) mới dùng fallback theo tên + ngày sinh + hạng và bắt buộc khớp
    duy nhất một cụm.
    """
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
    # Xử lý theo hai pass:
    # Pass 1: gom các QR có CCCD thành cụm (CCCD là khoá chính).
    # Pass 2: gom các QR không CCCD vào cụm có CCCD trùng phụ trợ;
    #         nếu không có, mới tạo cụm mới (cụm không CCCD).
    id_payments: list[tuple[str, PaymentRecord]] = []
    no_id_payments: list[PaymentRecord] = []
    for label, records in sources:
        for payment in records:
            if payment.identifier:
                id_payments.append((label, payment))
            else:
                no_id_payments.append(payment)

    for label, payment in id_payments:
        exact_matches = [
            cluster for cluster in clusters if payment.identifier in cluster.identifiers
        ]
        if len(exact_matches) >= 1:
            cluster = exact_matches[0]
            # Trước khi dùng cluster có CCCD, gộp mọi cụm không CCCD cùng phụ trợ.
            orphans = [
                item for item in clusters
                if item is not cluster
                and not item.reference.identifier
                and _payment_auxiliary_data_matches(cluster.reference, item.reference)
            ]
            for orphan in orphans:
                for kind, qr in orphan.payments.items():
                    if kind in cluster.payments:
                        issues.append(Issue(
                            "error",
                            "MULTIPLE_WORKBOOK_PAYMENT",
                            f"File QR {label}: dòng {cluster.payments[kind].excel_row} "
                            f"và dòng {qr.excel_row} cùng thuộc học viên "
                            f"{cluster.reference.name} (CCCD {cluster.reference.raw_identifier}).",
                        ))
                        continue
                    cluster.payments[kind] = qr
                clusters.remove(orphan)
        else:
            # Trước khi tạo cụm mới, gộp mọi cụm không CCCD cùng phụ trợ.
            cluster = _PaymentCluster(reference=payment, payments={payment.kind: payment})
            orphans = [
                item for item in clusters
                if not item.reference.identifier
                and _payment_auxiliary_data_matches(cluster.reference, item.reference)
            ]
            for orphan in orphans:
                for kind, qr in orphan.payments.items():
                    if kind in cluster.payments:
                        continue
                    cluster.payments[kind] = qr
                clusters.remove(orphan)
            clusters.append(cluster)
            continue

        if payment.kind in cluster.payments:
            previous = cluster.payments[payment.kind]
            issues.append(Issue(
                "error",
                "MULTIPLE_WORKBOOK_PAYMENT",
                f"File QR {label}: các dòng {previous.excel_row} và {payment.excel_row} cùng thuộc "
                f"học viên {cluster.reference.name} (CCCD {cluster.reference.raw_identifier}).",
            ))
            continue
        cluster.payments[payment.kind] = payment

    # Pass 2: gom QR không CCCD vào cụm có CCCD trùng phụ trợ.
    for payment in no_id_payments:
        # Tìm label để ghi thông báo lỗi.
        label = next(
            (lbl for lbl, records in sources if payment in records),
            "QR",
        )
        auxiliary_matches = [
            item for item in clusters
            if _payment_auxiliary_data_matches(item.reference, payment)
        ]
        if len(auxiliary_matches) == 1:
            cluster = auxiliary_matches[0]
            if payment.kind in cluster.payments:
                previous = cluster.payments[payment.kind]
                issues.append(Issue(
                    "error",
                    "MULTIPLE_WORKBOOK_PAYMENT",
                    f"File QR {label}: các dòng {previous.excel_row} và {payment.excel_row} cùng thuộc "
                    f"học viên {cluster.reference.name} (CCCD {cluster.reference.raw_identifier}).",
                ))
                continue
            cluster.payments[payment.kind] = payment
            issues.append(Issue(
                "warning",
                "WORKBOOK_IDENTIFIER_FALLBACK",
                f"File QR {label}, dòng {payment.excel_row}: QR không có CCCD, đã hợp nhất vì "
                "họ tên, ngày sinh và hạng thi trùng khớp với học viên "
                f"{cluster.reference.name} (CCCD {cluster.reference.raw_identifier}).",
            ))
            continue
        if len(auxiliary_matches) > 1:
            issues.append(Issue(
                "error",
                "AMBIGUOUS_WORKBOOK_PERSON",
                f"File QR {label}, dòng {payment.excel_row}: QR không có CCCD và có "
                "nhiều học viên đã hợp nhất trùng tên/ngày sinh/hạng.",
            ))
            # Bỏ qua QR này để tránh tạo cụm rác; người dùng sẽ cập nhật CCCD.
            continue
        # Không khớp cụm có CCCD nào: bỏ qua để tránh cụm rác không CCCD.
        # Lý do: nếu không có cụm CCCD để ghép thì QR này nên được bổ sung CCCD
        # thủ công; tạo cụm mới sẽ che giấu lỗi dữ liệu và làm sai STT trên PDF.
        issues.append(Issue(
            "warning",
            "WORKBOOK_IDENTIFIER_FALLBACK",
            f"File QR {label}, dòng {payment.excel_row}: QR không có CCCD và không khớp "
            "học viên nào đã hợp nhất; bỏ qua để tránh tạo học viên ảo.",
        ))

    matches: list[MatchedCandidate] = []
    labels = {"mon2": "Môn 2", "mon3": "Môn 3", "gplx": "GPLX"}

    def _cluster_sort_key(cluster: "_PaymentCluster") -> tuple:
        # Ưu tiên STT Môn 2 (vì Môn 2 là thứ tự sát hạch thật). Nếu cụm không
        # có QR Môn 2 thì lần lượt thử Môn 3 rồi GPLX. Khi vẫn không có STT
        # thì giữ thứ tự gặp trong file (index) và phụ sort theo alphabet.
        for kind in ("mon2", "mon3", "gplx"):
            payment = cluster.payments.get(kind)
            if payment and payment.stt:
                return (0, *numeric_stt_sort_key(payment.stt), alphabet_sort_key(cluster.reference.name))
        return (1, cluster.reference.excel_row, alphabet_sort_key(cluster.reference.name))

    # Sắp xếp cụm: ưu tiên STT Môn 2, fallback alphabet. Trước khi gán
    # page_index để thứ tự trên PDF khớp với danh sách đầu vào.
    sorted_clusters = sorted(clusters, key=_cluster_sort_key)
    for page_index, cluster in enumerate(sorted_clusters, start=1):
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
