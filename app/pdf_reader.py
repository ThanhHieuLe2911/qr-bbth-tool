from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

from .models import CandidateRecord, Issue
from .utils import normalize_date, normalize_header, normalize_identifier, normalize_spaces


class BbthReadError(ValueError):
    pass


def _value_after_colon(line: str) -> str:
    return normalize_spaces(line.split(":", 1)[1]) if ":" in line else ""


def _extract_candidate(text: str, page_index: int) -> CandidateRecord:
    sbd = ""
    name = ""
    date_of_birth = ""
    raw_identifier = ""
    license_class = ""

    for raw_line in text.splitlines():
        line = normalize_spaces(raw_line)
        normalized = normalize_header(line)

        if not sbd:
            sbd_match = re.search(r"\bSBD\s*:\s*(\d+)", line, flags=re.IGNORECASE)
            if sbd_match:
                sbd = sbd_match.group(1)

        if not name and "HO VA TEN THI SINH" in normalized:
            name = _value_after_colon(line)
        elif not date_of_birth and "NGAY THANG NAM SINH" in normalized:
            date_of_birth = normalize_date(_value_after_colon(line))
        elif not raw_identifier and "SO DINH DANH" in normalized:
            raw_identifier = _value_after_colon(line)
        elif not license_class and (
            "SAT HACH GIAY PHEP LAI XE HANG" in normalized
            or "THI LAY GIAY PHEP LAI XE HANG" in normalized
        ):
            license_class = _value_after_colon(line)

    return CandidateRecord(
        page_index=page_index,
        sbd=sbd,
        name=name,
        date_of_birth=date_of_birth,
        raw_identifier=raw_identifier,
        identifier=normalize_identifier(raw_identifier),
        license_class=license_class,
    )


def read_bbth(path: Path) -> tuple[list[CandidateRecord], list[Issue]]:
    issues: list[Issue] = []
    try:
        reader = PdfReader(str(path), strict=False)
    except Exception as exc:
        raise BbthReadError(f"Không thể mở file Biên bản tổng hợp: {exc}") from exc

    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:
            raise BbthReadError("File Biên bản tổng hợp đang được đặt mật khẩu.") from exc

    if not reader.pages:
        raise BbthReadError("File Biên bản tổng hợp không có trang nào.")

    records: list[CandidateRecord] = []
    for page_index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            issues.append(Issue("error", "BBTH_TEXT_ERROR", f"Trang {page_index}: không đọc được nội dung ({exc})."))
            continue

        if not text.strip():
            issues.append(Issue(
                "error",
                "BBTH_SCAN_PAGE",
                f"Trang {page_index}: không có lớp văn bản; Tool không tự OCR để tránh ghép nhầm.",
            ))
            continue

        record = _extract_candidate(text, page_index)
        missing = []
        if not record.sbd:
            missing.append("SBD")
        if not record.name:
            missing.append("họ tên")
        if not record.date_of_birth:
            missing.append("ngày sinh")
        if not record.identifier:
            missing.append("số định danh")
        if not record.license_class:
            missing.append("hạng thi")

        if missing:
            issues.append(Issue(
                "error",
                "BBTH_MISSING_FIELD",
                f"Trang {page_index}: thiếu {', '.join(missing)}.",
            ))
        records.append(record)

    return records, issues
