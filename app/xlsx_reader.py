from __future__ import annotations

import zipfile
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

from .models import Issue, PaymentKind, PaymentRecord, WorkbookReadResult
from .utils import (
    excel_column_index,
    normalize_date,
    normalize_header,
    normalize_identifier,
    normalize_spaces,
    relationship_part_path,
    resolve_package_target,
)


MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
DOC_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
XDR_NS = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
DRAWING_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

NS = {
    "m": MAIN_NS,
    "r": DOC_REL_NS,
    "rel": PKG_REL_NS,
    "xdr": XDR_NS,
    "a": DRAWING_NS,
}

HEADER_ALIASES = {
    "stt": {"STT", "SO THU TU"},
    "name": {"HO TEN THI SINH", "HO VA TEN THI SINH"},
    "dob": {"NGAY SINH", "NGAY THANG NAM SINH"},
    "identifier": {"SO CAN CUOC", "SO DINH DANH", "CCCD"},
    "license_class": {"HANG GPLX", "HANG GIAY PHEP LAI XE"},
    "amount": {"SO TIEN", "LE PHI"},
    "qr": {"MA QR", "QR", "QR CODE"},
}

REQUIRED_HEADERS = {"name", "dob", "identifier", "license_class", "amount", "qr"}


class XlsxReadError(ValueError):
    pass


def _read_relationships(zf: zipfile.ZipFile, rel_path: str) -> dict[str, str]:
    if rel_path not in zf.namelist():
        return {}
    root = ET.fromstring(zf.read(rel_path))
    return {
        node.attrib["Id"]: node.attrib["Target"]
        for node in root.findall("rel:Relationship", NS)
    }


def _find_first_sheet_path(zf: zipfile.ZipFile) -> str:
    workbook_part = "xl/workbook.xml"
    workbook = ET.fromstring(zf.read(workbook_part))
    sheet = workbook.find("m:sheets/m:sheet", NS)
    if sheet is None:
        raise XlsxReadError("Workbook không có worksheet.")
    relation_id = sheet.attrib.get(f"{{{DOC_REL_NS}}}id")
    relationships = _read_relationships(zf, relationship_part_path(workbook_part))
    if not relation_id or relation_id not in relationships:
        raise XlsxReadError("Không xác định được worksheet đầu tiên.")
    return resolve_package_target(workbook_part, relationships[relation_id])


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    part = "xl/sharedStrings.xml"
    if part not in zf.namelist():
        return []
    root = ET.fromstring(zf.read(part))
    return [
        "".join(text.text or "" for text in item.iterfind(".//m:t", NS))
        for item in root.findall("m:si", NS)
    ]


def _cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    cell_type = cell.attrib.get("t")
    if cell_type == "inlineStr":
        return "".join(text.text or "" for text in cell.iterfind(".//m:t", NS))
    value_node = cell.find("m:v", NS)
    if value_node is None or value_node.text is None:
        return ""
    if cell_type == "s":
        try:
            return shared_strings[int(value_node.text)]
        except (ValueError, IndexError):
            return ""
    if cell_type == "b":
        return "TRUE" if value_node.text == "1" else "FALSE"
    return value_node.text


def _read_sheet_rows(sheet_root: ET.Element, shared_strings: list[str]) -> list[tuple[int, dict[int, str]]]:
    rows: list[tuple[int, dict[int, str]]] = []
    for row_node in sheet_root.findall(".//m:sheetData/m:row", NS):
        row_index = int(row_node.attrib.get("r", len(rows) + 1))
        cells: dict[int, str] = {}
        for cell in row_node.findall("m:c", NS):
            reference = cell.attrib.get("r", "")
            if reference:
                cells[excel_column_index(reference)] = _cell_value(cell, shared_strings)
        rows.append((row_index, cells))
    return rows


def _map_headers(rows: list[tuple[int, dict[int, str]]]) -> tuple[int, dict[str, int]]:
    alias_lookup = {
        alias: key
        for key, aliases in HEADER_ALIASES.items()
        for alias in aliases
    }
    for row_index, cells in rows[:20]:
        mapped: dict[str, int] = {}
        for column, value in cells.items():
            key = alias_lookup.get(normalize_header(value))
            if key:
                mapped[key] = column
        if REQUIRED_HEADERS.issubset(mapped):
            return row_index, mapped
    raise XlsxReadError(
        "Không tìm thấy hàng tiêu đề hợp lệ. Cần các cột: Họ tên thí sinh, Ngày sinh, "
        "Số căn cước, Hạng GPLX, Số tiền, Mã QR."
    )


def _read_qr_images(
    zf: zipfile.ZipFile,
    sheet_part: str,
    sheet_root: ET.Element,
    qr_zero_column: int,
) -> tuple[dict[int, list[tuple[bytes, str, int, int]]], list[Issue]]:
    issues: list[Issue] = []
    drawing_node = sheet_root.find("m:drawing", NS)
    if drawing_node is None:
        return {}, [Issue("error", "XLSX_NO_DRAWING", "Worksheet không chứa ảnh QR.")]

    relation_id = drawing_node.attrib.get(f"{{{DOC_REL_NS}}}id")
    sheet_relationships = _read_relationships(zf, relationship_part_path(sheet_part))
    if not relation_id or relation_id not in sheet_relationships:
        return {}, [Issue("error", "XLSX_DRAWING_REL", "Không đọc được quan hệ ảnh của worksheet.")]

    drawing_part = resolve_package_target(sheet_part, sheet_relationships[relation_id])
    if drawing_part not in zf.namelist():
        return {}, [Issue("error", "XLSX_DRAWING_MISSING", "Không tìm thấy drawing chứa QR.")]

    drawing_root = ET.fromstring(zf.read(drawing_part))
    drawing_relationships = _read_relationships(zf, relationship_part_path(drawing_part))
    images: dict[int, list[tuple[bytes, str, int, int]]] = defaultdict(list)

    for anchor in list(drawing_root):
        from_node = anchor.find("xdr:from", NS)
        blip = anchor.find(".//a:blip", NS)
        if from_node is None or blip is None:
            continue
        row_node = from_node.find("xdr:row", NS)
        col_node = from_node.find("xdr:col", NS)
        if row_node is None or col_node is None:
            continue
        zero_row = int(row_node.text or "0")
        zero_col = int(col_node.text or "0")
        if zero_col != qr_zero_column:
            continue

        image_relation_id = blip.attrib.get(f"{{{DOC_REL_NS}}}embed")
        if not image_relation_id or image_relation_id not in drawing_relationships:
            issues.append(Issue("error", "XLSX_IMAGE_REL", f"Dòng {zero_row + 1}: không đọc được liên kết ảnh QR."))
            continue
        image_part = resolve_package_target(drawing_part, drawing_relationships[image_relation_id])
        try:
            image_bytes = zf.read(image_part)
            with Image.open(BytesIO(image_bytes)) as image:
                image_format = image.format or "PNG"
                width, height = image.size
                image.verify()
        except Exception as exc:
            issues.append(Issue("error", "XLSX_BAD_IMAGE", f"Dòng {zero_row + 1}: ảnh QR không hợp lệ ({exc})."))
            continue

        if width < 100 or height < 100:
            issues.append(Issue("warning", "XLSX_SMALL_IMAGE", f"Dòng {zero_row + 1}: ảnh QR có kích thước nhỏ {width}x{height}px."))
        images[zero_row + 1].append((image_bytes, image_format, width, height))

    return dict(images), issues


def read_payment_workbook(path: Path, kind: PaymentKind) -> WorkbookReadResult:
    label = {"mon2": "Môn 2", "mon3": "Môn 3", "gplx": "GPLX"}[kind]
    issues: list[Issue] = []
    try:
        zf = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise XlsxReadError(f"Không thể mở file QR {label}: {exc}") from exc

    with zf:
        try:
            sheet_part = _find_first_sheet_path(zf)
            sheet_root = ET.fromstring(zf.read(sheet_part))
            shared_strings = _read_shared_strings(zf)
            rows = _read_sheet_rows(sheet_root, shared_strings)
            header_row, columns = _map_headers(rows)
            qr_images, image_issues = _read_qr_images(
                zf,
                sheet_part,
                sheet_root,
                qr_zero_column=columns["qr"] - 1,
            )
            issues.extend(image_issues)
        except (KeyError, ET.ParseError, XlsxReadError) as exc:
            if isinstance(exc, XlsxReadError):
                raise
            raise XlsxReadError(f"Cấu trúc file QR {label} không hợp lệ: {exc}") from exc

        records: list[PaymentRecord] = []
        data_rows = {row_index: cells for row_index, cells in rows if row_index > header_row}
        used_image_rows: set[int] = set()

        for row_index, cells in sorted(data_rows.items()):
            name = normalize_spaces(cells.get(columns["name"], ""))
            raw_identifier = normalize_spaces(cells.get(columns["identifier"], ""))
            if not name and not raw_identifier:
                continue

            identifier = normalize_identifier(raw_identifier)
            date_of_birth = normalize_date(cells.get(columns["dob"], ""))
            license_class = normalize_spaces(cells.get(columns["license_class"], ""))
            images = qr_images.get(row_index, [])
            if len(images) != 1:
                issues.append(Issue(
                    "error",
                    "XLSX_IMAGE_COUNT",
                    f"File QR {label}, dòng {row_index}: cần đúng 1 ảnh QR nhưng tìm thấy {len(images)}.",
                ))
                continue

            image_bytes, image_format, width, height = images[0]
            used_image_rows.add(row_index)
            if not identifier:
                issues.append(Issue("error", "XLSX_MISSING_ID", f"File QR {label}, dòng {row_index}: thiếu số định danh."))
            if not date_of_birth:
                issues.append(Issue("error", "XLSX_MISSING_DOB", f"File QR {label}, dòng {row_index}: thiếu ngày sinh."))
            if not license_class:
                issues.append(Issue("error", "XLSX_MISSING_CLASS", f"File QR {label}, dòng {row_index}: thiếu hạng GPLX."))

            records.append(PaymentRecord(
                kind=kind,
                source_file=path,
                excel_row=row_index,
                stt=normalize_spaces(cells.get(columns.get("stt", -1), "")),
                name=name,
                date_of_birth=date_of_birth,
                raw_identifier=raw_identifier,
                identifier=identifier,
                license_class=license_class,
                amount=normalize_spaces(cells.get(columns["amount"], "")),
                image_bytes=image_bytes,
                image_format=image_format,
                image_width=width,
                image_height=height,
            ))

        for orphan_row in sorted(set(qr_images) - used_image_rows):
            issues.append(Issue(
                "error",
                "XLSX_ORPHAN_IMAGE",
                f"File QR {label}, dòng {orphan_row}: có ảnh QR nhưng không có dòng dữ liệu tương ứng.",
            ))

    if not records:
        issues.append(Issue("error", "XLSX_NO_RECORDS", f"File QR {label} không có bản ghi hợp lệ."))
    return WorkbookReadResult(records=records, issues=issues)
