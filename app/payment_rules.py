from __future__ import annotations

from collections import defaultdict
from dataclasses import replace

from .models import Issue, MatchedCandidate, PaymentPurpose
from .utils import format_amount, normalize_license_class, parse_amount


PURPOSE_ORDER: dict[PaymentPurpose, int] = {
    "hinh": 0,
    "thuc_hanh": 0,
    "duong_truong": 1,
    "gplx": 2,
}

PURPOSE_NAMES: dict[PaymentPurpose, str] = {
    "hinh": "lệ phí sát hạch Hình",
    "duong_truong": "lệ phí sát hạch Đường trường",
    "thuc_hanh": "lệ phí sát hạch Thực hành",
    "gplx": "lệ phí cấp GPLX",
}


def _is_motorcycle_class(license_class: str) -> bool:
    return normalize_license_class(license_class).startswith("A")


def classify_payment_purposes(
    matches: list[MatchedCandidate],
    *,
    mon3_enabled: bool,
    initial_issues: list[Issue] | None = None,
) -> tuple[list[MatchedCandidate], list[Issue]]:
    """Phân loại ý nghĩa QR độc lập với tên file nguồn."""
    issues = list(initial_issues or [])
    road_amounts_by_class: dict[str, set[int]] = defaultdict(set)
    class_display_names: dict[str, str] = {}

    for match in matches:
        if not match.mon3:
            continue
        class_key = normalize_license_class(match.mon3.license_class)
        amount = parse_amount(match.mon3.amount)
        if not class_key or amount is None:
            issues.append(Issue(
                "error",
                "INVALID_ROAD_FEE",
                f"File QR Môn 3, dòng {match.mon3.excel_row}: không đọc được hạng thi hoặc số tiền.",
            ))
            continue
        road_amounts_by_class[class_key].add(amount)
        class_display_names.setdefault(class_key, match.mon3.license_class)

    road_fee_by_class: dict[str, int] = {}
    for class_key, amounts in sorted(road_amounts_by_class.items()):
        display_class = class_display_names[class_key]
        if len(amounts) != 1:
            formatted = ", ".join(format_amount(amount) for amount in sorted(amounts))
            issues.append(Issue(
                "error",
                "AMBIGUOUS_ROAD_FEE",
                f"File QR Môn 3 có nhiều mức phí Đường trường cho hạng {display_class}: {formatted}.",
            ))
            continue
        amount = next(iter(amounts))
        road_fee_by_class[class_key] = amount
        issues.append(Issue(
            "info",
            "ROAD_FEE_DETECTED",
            f"Đã nhận diện phí Đường trường hạng {display_class}: {format_amount(amount)}.",
        ))

    global_road_fees = set(road_fee_by_class.values())
    global_fallback_fee = next(iter(global_road_fees)) if len(global_road_fees) == 1 else None
    fallback_classes_reported: set[str] = set()
    classified_matches: list[MatchedCandidate] = []

    for match in matches:
        mon2 = match.mon2
        mon3 = replace(match.mon3, purpose="duong_truong") if match.mon3 else None
        gplx = replace(match.gplx, purpose="gplx") if match.gplx else None

        if mon2:
            class_key = normalize_license_class(mon2.license_class)
            amount = parse_amount(mon2.amount)
            purpose: PaymentPurpose | None = None

            if _is_motorcycle_class(mon2.license_class):
                purpose = "thuc_hanh"
            elif amount is None:
                issues.append(Issue(
                    "error",
                    "INVALID_MON2_FEE",
                    f"File QR Môn 2, dòng {mon2.excel_row}: không đọc được số tiền để xác định nội dung QR.",
                ))
            elif not mon3_enabled:
                issues.append(Issue(
                    "error",
                    "MISSING_ROAD_FEE_SOURCE",
                    f"File QR Môn 2, dòng {mon2.excel_row}: không thể phân biệt phí Hình/Đường trường "
                    "vì chưa chọn file QR Môn 3.",
                ))
            else:
                road_fee = road_fee_by_class.get(class_key)
                if road_fee is None and global_fallback_fee is not None:
                    road_fee = global_fallback_fee
                    if class_key not in fallback_classes_reported:
                        issues.append(Issue(
                            "warning",
                            "ROAD_FEE_GLOBAL_FALLBACK",
                            f"Hạng {mon2.license_class} không có mẫu trong file Môn 3; tạm dùng mức phí "
                            f"Đường trường chung {format_amount(road_fee)}.",
                        ))
                        fallback_classes_reported.add(class_key)
                if road_fee is None:
                    issues.append(Issue(
                        "error",
                        "UNKNOWN_ROAD_FEE",
                        f"File QR Môn 2, dòng {mon2.excel_row}: không xác định được mức phí Đường trường "
                        f"cho hạng {mon2.license_class}.",
                    ))
                else:
                    purpose = "duong_truong" if amount == road_fee else "hinh"

            mon2 = replace(mon2, purpose=purpose)

        purposes = [
            record.purpose
            for record in (mon2, mon3, gplx)
            if record is not None and record.purpose is not None
        ]
        duplicated = {purpose for purpose in purposes if purposes.count(purpose) > 1}
        for purpose in sorted(duplicated, key=lambda item: PURPOSE_ORDER[item]):
            issues.append(Issue(
                "error",
                "DUPLICATE_PAYMENT_PURPOSE",
                f"Học viên {match.candidate.name} có nhiều QR cùng nội dung {PURPOSE_NAMES[purpose]}.",
            ))

        classified_matches.append(MatchedCandidate(
            candidate=match.candidate,
            mon2=mon2,
            mon3=mon3,
            gplx=gplx,
        ))

    return classified_matches, issues
