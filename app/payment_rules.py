from __future__ import annotations

from collections import Counter
from dataclasses import replace

from .models import Issue, MatchedCandidate, PaymentPurpose, PaymentRecord
from .utils import normalize_license_class, parse_amount


# Mệnh giá tiền quy định của Trung tâm An Cư. Tool dựa vào đây để biết QR
# nào thuộc về nội dung nào, thay vì suy đoán từ tên file.
HINH_FEE = 350_000
THUC_HANH_FEE = 350_000
DUONG_TRUONG_FEE = 80_000
GPLX_FEE = 115_000

# Khi một học viên đã có QR GPLX (115k) rồi mà vẫn xuất hiện QR 115k khác
# trong file khác → coi như QR GPLX trùng.
FEE_TO_PURPOSE_AUTOMOBILE: dict[int, PaymentPurpose] = {
    HINH_FEE: "hinh",
    DUONG_TRUONG_FEE: "duong_truong",
    GPLX_FEE: "gplx",
}

FEE_TO_PURPOSE_MOTORCYCLE: dict[int, PaymentPurpose] = {
    THUC_HANH_FEE: "thuc_hanh",
    DUONG_TRUONG_FEE: "duong_truong",
    GPLX_FEE: "gplx",
}


# Thứ tự hiển thị QR trên PDF: Hình → Đường trường → GPLX.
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


def _classify_amount(amount: int | None, license_class: str) -> PaymentPurpose | None:
    """Trả về mục đích QR dựa trên mệnh giá và hạng GPLX.

    Quy ước Trung tâm An Cư:
        - 350.000 đ  → Hình (ô tô) / Thực hành (xe máy)
        -  80.000 đ  → Đường trường
        - 115.000 đ  → Cấp GPLX
    """
    if amount is None:
        return None
    if _is_motorcycle_class(license_class):
        return FEE_TO_PURPOSE_MOTORCYCLE.get(amount)
    return FEE_TO_PURPOSE_AUTOMOBILE.get(amount)


def classify_payment_purposes(
    matches: list[MatchedCandidate],
    *,
    initial_issues: list[Issue] | None = None,
) -> tuple[list[MatchedCandidate], list[Issue]]:
    """Gán mục đích QR theo mệnh giá thực tế của từng record.

    Mỗi record trong tập (mon2, mon3, gplx) đã là một mã QR vật lý, nhưng
    nội dung của nó phụ thuộc vào số tiền in trên QR, không phụ thuộc vào
    tên file. Ví dụ, file "Mon 2" có thể chứa cả QR Hình (350k), Đường (80k)
    và GPLX (115k) tuỳ theo học viên đã đóng phí những phần nào trước đó.

    Một học viên không được có hai QR cùng mục đích.
    """
    issues = list(initial_issues or [])
    classified: list[MatchedCandidate] = []

    for match in matches:
        records = [
            ("mon2", match.mon2),
            ("mon3", match.mon3),
            ("gplx", match.gplx),
        ]
        # Tìm hạng dùng chung (ưu tiên GPLX vì là danh sách đầy đủ nhất)
        license_class = ""
        for kind, record in records:
            if record is not None:
                license_class = record.license_class
                break

        labelled: list[tuple[str, PaymentRecord, PaymentPurpose | None]] = []
        for kind, record in records:
            if record is None:
                continue
            amount = parse_amount(record.amount)
            if amount is None:
                issues.append(Issue(
                    "error",
                    "INVALID_QR_AMOUNT",
                    f"File QR, dòng {record.excel_row}: không đọc được số tiền “{record.amount}”.",
                ))
                purpose = None
            else:
                purpose = _classify_amount(amount, license_class)
                if purpose is None:
                    issues.append(Issue(
                        "error",
                        "UNRECOGNIZED_QR_AMOUNT",
                        f"Học viên {match.candidate.name} (CCCD {record.raw_identifier}), "
                        f"dòng {record.excel_row}: mệnh giá {amount:,} đ không khớp "
                        "lệ phí Hình (350.000), Đường trường (80.000) hay GPLX (115.000).",
                    ))
            labelled.append((kind, record, purpose))

        # Kiểm tra trùng mục đích trong cùng một học viên.
        purposes = [purpose for _, _, purpose in labelled if purpose is not None]
        duplicates = {
            purpose for purpose, count in Counter(purposes).items() if count > 1
        }
        for purpose in sorted(duplicates, key=lambda item: PURPOSE_ORDER[item]):
            issues.append(Issue(
                "error",
                "DUPLICATE_PAYMENT_PURPOSE",
                f"Học viên {match.candidate.name}: có nhiều QR cùng nội dung {PURPOSE_NAMES[purpose]}.",
            ))

        new_mon2 = new_mon3 = new_gplx = None
        for kind, record, purpose in labelled:
            updated = replace(record, purpose=purpose)
            if kind == "mon2":
                new_mon2 = updated
            elif kind == "mon3":
                new_mon3 = updated
            else:
                new_gplx = updated

        classified.append(MatchedCandidate(
            candidate=match.candidate,
            mon2=new_mon2,
            mon3=new_mon3,
            gplx=new_gplx,
        ))

    return classified, issues
