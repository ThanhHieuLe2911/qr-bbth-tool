from __future__ import annotations

import posixpath
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath


def strip_accents(value: object) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(char for char in text if unicodedata.category(char) != "Mn")
    return text.replace("Đ", "D").replace("đ", "d")


def normalize_spaces(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def normalize_name(value: object) -> str:
    return normalize_spaces(strip_accents(value).upper())


def normalize_header(value: object) -> str:
    text = normalize_name(value)
    return re.sub(r"[^A-Z0-9 ]", "", text)


def normalize_identifier(value: object) -> str:
    compact = re.sub(r"[^A-Z0-9]", "", str(value or "").upper())
    if compact.isdigit() and compact:
        return compact.zfill(12)
    return compact


def normalize_license_class(value: object) -> str:
    return re.sub(r"[^A-Z0-9]", "", normalize_name(value))


def normalize_date(value: object) -> str:
    raw = normalize_spaces(value)
    if not raw:
        return ""

    for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, pattern).strftime("%d/%m/%Y")
        except ValueError:
            pass

    try:
        serial = float(raw)
        if 1 <= serial <= 100000:
            return (datetime(1899, 12, 30) + timedelta(days=serial)).strftime("%d/%m/%Y")
    except ValueError:
        pass
    return raw


def parse_amount(value: object) -> int | None:
    raw = normalize_spaces(value)
    digits = re.sub(r"\D", "", raw)
    return int(digits) if digits else None


def format_amount(value: object) -> str:
    amount = parse_amount(value)
    if amount is not None:
        return f"{amount:,}".replace(",", ".") + " đ"
    raw = normalize_spaces(value)
    return raw or "Không xác định"


def excel_column_index(cell_reference: str) -> int:
    match = re.match(r"([A-Za-z]+)", cell_reference)
    if not match:
        raise ValueError(f"Địa chỉ ô Excel không hợp lệ: {cell_reference}")
    number = 0
    for char in match.group(1).upper():
        number = number * 26 + ord(char) - 64
    return number


def relationship_part_path(part_path: str) -> str:
    part = PurePosixPath(part_path)
    return str(part.parent / "_rels" / f"{part.name}.rels")


def resolve_package_target(source_part: str, target: str) -> str:
    if target.startswith("/"):
        return target.lstrip("/")
    return posixpath.normpath(posixpath.join(posixpath.dirname(source_part), target))


def ensure_supported_file(path: Path, extension: str, label: str) -> None:
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"Không tìm thấy {label}: {path}")
    if path.suffix.lower() != extension.lower():
        raise ValueError(f"{label} phải là file {extension}: {path.name}")


def alphabet_sort_key(name: str) -> str:
    """Khoá sắp xếp theo alphabet kiểu Việt Nam: ưu tiên Tên, sau đó Họ.

    Ví dụ:
        "LÊ MAI HOÀI AN"      → "AN LE MAI HOAI"
        "NGUYỄN HOÀI AN"      → "AN NGUYEN HOAI"
        "LÊ TUẤN ANH"         → "ANH LE TUAN"
        "VŨ THỊ NGỌC ÁNH"     → "ANH VU THI NGOC"

    Trả về chuỗi đã được bỏ dấu, viết hoa, gộp khoảng trắng, có dạng
    "TÊN HỌ ĐỆM" để các tên giống nhau (AN, ANH, ÁNH...) được gom cụm,
    bên trong cụm lại sắp xếp theo họ.
    """
    parts = normalize_spaces(name).split(" ")
    if not parts or parts == [""]:
        return ""
    normalized = normalize_name(name)
    normalized_parts = normalized.split(" ")
    if not normalized_parts or normalized_parts == [""]:
        return ""
    given_name = normalized_parts[-1]
    family_and_middle = " ".join(normalized_parts[:-1])
    return f"{given_name} {family_and_middle}"


def numeric_stt_sort_key(stt: str) -> tuple[int, str]:
    """Khoá sắp xếp theo STT dạng số (ưu tiên số nguyên, fallback thứ tự gặp).

    STT có thể ở các dạng: "1", "001", "1.0", "1/100". Trả về tuple:
    - phần tử đầu: số nguyên (hoặc ``2**31`` nếu không phải số để đẩy xuống cuối);
    - phần hai: chuỗi gốc để ổn định khi hai STT cùng không parse được.
    """
    text = normalize_spaces(stt)
    if not text:
        return (1 << 30, "")
    match = re.search(r"\d+", text)
    if not match:
        return (1 << 30, text)
    try:
        value = int(match.group(0))
    except ValueError:
        return (1 << 30, text)
    return (value, text)
