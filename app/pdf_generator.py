from __future__ import annotations

import os
import tempfile
from io import BytesIO
from pathlib import Path
from typing import Callable

from PIL import Image
from pypdf import PdfReader, PdfWriter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .models import MatchedCandidate, PaymentPurpose, PaymentRecord
from .payment_rules import PURPOSE_ORDER
from .utils import format_amount


ProgressCallback = Callable[[int, str], None]
TRAINING_CENTER_NAME = "Trung tâm GDNN Lái xe An Cư"

CARD_TITLES: dict[PaymentPurpose, str] = {
    "hinh": "LỆ PHÍ SÁT HẠCH HÌNH",
    "duong_truong": "LỆ PHÍ SÁT HẠCH ĐƯỜNG TRƯỜNG",
    "thuc_hanh": "LỆ PHÍ SÁT HẠCH THỰC HÀNH",
    "gplx": "LỆ PHÍ CẤP GIẤY PHÉP LÁI XE",
}

STAGGERED_TITLES: dict[PaymentPurpose, tuple[str, ...]] = {
    "hinh": ("MÃ QR LỆ PHÍ SÁT HẠCH", "HÌNH"),
    "duong_truong": ("MÃ QR LỆ PHÍ SÁT HẠCH", "ĐƯỜNG TRƯỜNG"),
    "thuc_hanh": ("MÃ QR LỆ PHÍ SÁT HẠCH", "THỰC HÀNH"),
    "gplx": ("MÃ QR LỆ PHÍ CẤP", "GIẤY PHÉP LÁI XE"),
}


class PdfGenerationError(RuntimeError):
    pass


def _payment_purpose(record: PaymentRecord) -> PaymentPurpose:
    if record.purpose:
        return record.purpose
    return {"mon2": "hinh", "mon3": "duong_truong", "gplx": "gplx"}[record.kind]


def _register_fonts() -> tuple[str, str]:
    regular_candidates = (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arial.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    )
    bold_candidates = (
        Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" / "arialbd.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    )

    regular_path = next((path for path in regular_candidates if path.exists()), None)
    bold_path = next((path for path in bold_candidates if path.exists()), None)
    if not regular_path:
        return "Helvetica", "Helvetica-Bold"

    regular_name = "QRToolRegular"
    bold_name = "QRToolBold"
    if regular_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(regular_name, str(regular_path)))
    if bold_path and bold_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(bold_name, str(bold_path)))
    elif not bold_path:
        bold_name = regular_name
    return regular_name, bold_name


def _fit_image(record: PaymentRecord, max_width: float, max_height: float) -> tuple[float, float]:
    width = record.image_width
    height = record.image_height
    if width <= 0 or height <= 0:
        with Image.open(BytesIO(record.image_bytes)) as image:
            width, height = image.size
    scale = min(max_width / width, max_height / height)
    return width * scale, height * scale


def _draw_payment_card(
    pdf: canvas.Canvas,
    record: PaymentRecord,
    title: str,
    bottom: float,
    card_height: float,
    regular_font: str,
    bold_font: str,
    *,
    center_x: float | None = None,
    card_width: float = 112 * mm,
    image_max_width: float = 52 * mm,
    image_max_height: float = 57 * mm,
    title_size: float = 12,
    amount_size: float = 13,
) -> None:
    page_width, _ = A4
    center_x = center_x if center_x is not None else page_width / 2
    left = center_x - card_width / 2
    top = bottom + card_height

    pdf.setStrokeColor(colors.HexColor("#B7BDC7"))
    pdf.setLineWidth(0.8)
    pdf.setFillColor(colors.white)
    pdf.roundRect(left, bottom, card_width, card_height, 4 * mm, stroke=1, fill=1)

    pdf.setFillColor(colors.HexColor("#1F2937"))
    pdf.setFont(bold_font, title_size)
    pdf.drawCentredString(center_x, top - 9 * mm, title)

    pdf.setFillColor(colors.HexColor("#B91C1C"))
    pdf.setFont(bold_font, amount_size)
    pdf.drawCentredString(center_x, top - 17 * mm, format_amount(record.amount))

    image_width, image_height = _fit_image(record, image_max_width, image_max_height)
    image_left = center_x - image_width / 2
    image_bottom = bottom + 7 * mm
    pdf.drawImage(
        ImageReader(BytesIO(record.image_bytes)),
        image_left,
        image_bottom,
        width=image_width,
        height=image_height,
        preserveAspectRatio=True,
        mask="auto",
    )

    pdf.setFillColor(colors.HexColor("#4B5563"))
    pdf.setFont(regular_font, 8)
    pdf.drawCentredString(center_x, bottom + 3 * mm, "Quét đúng mã tương ứng với nội dung và số tiền phía trên")


def _draw_staggered_payment_row(
    pdf: canvas.Canvas,
    record: PaymentRecord,
    title_lines: tuple[str, ...],
    bottom: float,
    qr_on_right: bool,
    regular_font: str,
    bold_font: str,
) -> None:
    page_width, _ = A4
    row_width = 170 * mm
    row_height = 60 * mm
    qr_area_width = 58 * mm
    left = (page_width - row_width) / 2
    right = left + row_width
    split_x = right - qr_area_width if qr_on_right else left + qr_area_width

    pdf.setFillColor(colors.white)
    pdf.setStrokeColor(colors.HexColor("#374151"))
    pdf.setLineWidth(1)
    pdf.rect(left, bottom, row_width, row_height, stroke=1, fill=1)
    pdf.line(split_x, bottom, split_x, bottom + row_height)

    if qr_on_right:
        qr_center_x = split_x + qr_area_width / 2
        text_center_x = left + (split_x - left) / 2
    else:
        qr_center_x = left + qr_area_width / 2
        text_center_x = split_x + (right - split_x) / 2

    image_width, image_height = _fit_image(record, 48 * mm, 48 * mm)
    pdf.drawImage(
        ImageReader(BytesIO(record.image_bytes)),
        qr_center_x - image_width / 2,
        bottom + (row_height - image_height) / 2,
        width=image_width,
        height=image_height,
        preserveAspectRatio=True,
        mask="auto",
    )

    title_y = bottom + row_height / 2 + (7 * mm if len(title_lines) > 1 else 3 * mm)
    pdf.setFillColor(colors.HexColor("#111827"))
    pdf.setFont(bold_font, 13)
    for index, line in enumerate(title_lines):
        pdf.drawCentredString(text_center_x, title_y - index * 6 * mm, line)
    pdf.setFillColor(colors.HexColor("#B91C1C"))
    pdf.setFont(bold_font, 12)
    pdf.drawCentredString(text_center_x, bottom + 15 * mm, format_amount(record.amount))


def _draw_back_page(
    pdf: canvas.Canvas,
    match: MatchedCandidate,
    regular_font: str,
    bold_font: str,
) -> None:
    page_width, page_height = A4
    candidate = match.candidate

    pdf.setFillColor(colors.HexColor("#111827"))
    pdf.setFont(bold_font, 16)
    pdf.drawCentredString(page_width / 2, page_height - 18 * mm, TRAINING_CENTER_NAME)
    pdf.setStrokeColor(colors.HexColor("#111827"))
    pdf.setLineWidth(0.8)
    pdf.line(28 * mm, page_height - 23 * mm, page_width - 28 * mm, page_height - 23 * mm)

    info_left = 24 * mm
    label_widths = {}
    for label, value, y in (
        ("Họ và tên:", candidate.name, page_height - 31 * mm),
        ("Ngày sinh:", candidate.date_of_birth, page_height - 38 * mm),
        ("Số CCCD:", candidate.raw_identifier, page_height - 45 * mm),
    ):
        pdf.setFont(bold_font, 11)
        pdf.drawString(info_left, y, label)
        label_widths[label] = pdfmetrics.stringWidth(label, bold_font, 11)
        pdf.drawString(info_left + label_widths[label] + 2 * mm, y, value)

    payment_records = [record for record in (match.mon2, match.mon3, match.gplx) if record]
    payment_records.sort(key=lambda record: PURPOSE_ORDER[_payment_purpose(record)])
    payments = [
        (record, CARD_TITLES[_payment_purpose(record)])
        for record in payment_records
    ]

    if len(payments) == 3:
        # Ba QR so le phải - trái - phải như mẫu, theo thứ tự Môn 2, Môn 3, GPLX.
        _draw_staggered_payment_row(
            pdf, payments[0][0], STAGGERED_TITLES[_payment_purpose(payments[0][0])],
            165 * mm, True, regular_font, bold_font,
        )
        _draw_staggered_payment_row(
            pdf, payments[1][0], STAGGERED_TITLES[_payment_purpose(payments[1][0])],
            99 * mm, False, regular_font, bold_font,
        )
        _draw_staggered_payment_row(
            pdf, payments[2][0], STAGGERED_TITLES[_payment_purpose(payments[2][0])],
            33 * mm, True, regular_font, bold_font,
        )
    elif len(payments) == 2:
        # Hai QR so le phải - trái, vẫn giữ thứ tự Môn 2, Môn 3, GPLX.
        _draw_staggered_payment_row(
            pdf, payments[0][0], STAGGERED_TITLES[_payment_purpose(payments[0][0])],
            151 * mm, True, regular_font, bold_font,
        )
        _draw_staggered_payment_row(
            pdf, payments[1][0], STAGGERED_TITLES[_payment_purpose(payments[1][0])],
            79 * mm, False, regular_font, bold_font,
        )
    elif len(payments) == 1:
        _draw_payment_card(pdf, payments[0][0], payments[0][1], 96 * mm, 96 * mm, regular_font, bold_font)
    else:
        pdf.setFillColor(colors.HexColor("#FEF2F2"))
        pdf.setStrokeColor(colors.HexColor("#DC2626"))
        pdf.roundRect(35 * mm, 115 * mm, page_width - 70 * mm, 42 * mm, 4 * mm, stroke=1, fill=1)
        pdf.setFillColor(colors.HexColor("#991B1B"))
        pdf.setFont(bold_font, 13)
        pdf.drawCentredString(page_width / 2, 137 * mm, "KHÔNG TÌM THẤY MÃ QR THANH TOÁN")
        pdf.setFont(regular_font, 9)
        pdf.drawCentredString(page_width / 2, 127 * mm, "Vui lòng kiểm tra lại dữ liệu nguồn trước khi sử dụng.")

    pdf.setFillColor(colors.HexColor("#6B7280"))
    pdf.setFont(regular_font, 8)
    pdf.drawCentredString(
        page_width / 2,
        18 * mm,
        "Vui lòng kiểm tra đúng họ tên, số định danh, nội dung và số tiền trước khi thanh toán.",
    )
    pdf.showPage()


def _build_back_pdf(matches: list[MatchedCandidate], progress: ProgressCallback | None) -> BytesIO:
    regular_font, bold_font = _register_fonts()
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, pageCompression=1)
    pdf.setTitle("Mặt sau QR thanh toán")
    total = max(len(matches), 1)
    for index, match in enumerate(matches, start=1):
        _draw_back_page(pdf, match, regular_font, bold_font)
        if progress and (index == total or index % 10 == 0):
            progress(int(index / total * 45), f"Đang tạo mặt sau QR: {index}/{total}")
    pdf.save()
    buffer.seek(0)
    return buffer


def generate_duplex_pdf(
    bbth_path: Path,
    output_path: Path,
    matches: list[MatchedCandidate],
    progress: ProgressCallback | None = None,
) -> int:
    if output_path.suffix.lower() != ".pdf":
        raise PdfGenerationError("File đầu ra phải có phần mở rộng .pdf.")
    if bbth_path.resolve() == output_path.resolve():
        raise PdfGenerationError("File đầu ra không được trùng với file Biên bản tổng hợp gốc.")
    if not matches:
        raise PdfGenerationError("Không có dữ liệu học viên để xuất PDF.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        if progress:
            progress(0, "Bắt đầu tạo mặt sau QR...")
        back_buffer = _build_back_pdf(matches, progress)
        # Tool sắp xếp theo alphabet, nên page_index của matches không còn
        # trùng với page_index của BBTH. Ghép hai mặt theo CCCD khi đọc được
        # từ BBTH; nếu không đọc được CCCD (PDF giả, font không nhúng) thì
        # giữ thứ tự trang như cũ.
        from .pdf_reader import _extract_candidate  # tránh vòng tròn import

        front_reader = PdfReader(str(bbth_path), strict=False)
        back_reader = PdfReader(back_buffer, strict=False)
        if len(front_reader.pages) != len(matches):
            raise PdfGenerationError(
                f"Số trang BBTH ({len(front_reader.pages)}) không bằng số học viên đã đối chiếu ({len(matches)})."
            )
        if len(back_reader.pages) != len(matches):
            raise PdfGenerationError("Số trang mặt sau được tạo không chính xác.")

        front_by_identifier: dict[str, int] = {}
        for page_index, page in enumerate(front_reader.pages):
            try:
                text = page.extract_text() or ""
            except Exception:
                continue
            candidate = _extract_candidate(text, page_index)
            if candidate.identifier and candidate.identifier not in front_by_identifier:
                front_by_identifier[candidate.identifier] = page_index

        writer = PdfWriter()
        writer.add_metadata({
            "/Title": "Biên bản tổng hợp kèm mã QR thanh toán",
            "/Author": "QR BBTH Tool",
            "/Subject": "In hai mặt A4 - lật theo cạnh dài",
        })
        total = len(matches)
        # Khi nhiều học viên đều có CCCD đọc được từ BBTH thì ưu tiên ghép
        # theo CCCD (vì alphabet làm lệch page_index). Ngược lại giữ theo
        # page_index như phiên bản cũ.
        use_identifier_lookup = len(front_by_identifier) >= len(matches) * 0.8
        for index, match in enumerate(matches):
            if use_identifier_lookup:
                front_page = front_by_identifier.get(match.candidate.identifier)
                if front_page is None:
                    raise PdfGenerationError(
                        f"Không tìm thấy trang BBTH cho học viên {match.candidate.name} "
                        f"(CCCD {match.candidate.raw_identifier})."
                    )
            else:
                front_page = index
            writer.add_page(front_reader.pages[front_page])
            writer.add_page(back_reader.pages[index])
            completed = index + 1
            if progress and (completed == total or completed % 10 == 0):
                percent = 45 + int(completed / total * 50)
                progress(percent, f"Đang ghép PDF: {completed}/{total}")

        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".pdf",
            prefix="qr_bbth_",
            dir=output_path.parent,
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            writer.write(temp_file)

        verification = PdfReader(str(temp_path), strict=False)
        expected_pages = len(matches) * 2
        if len(verification.pages) != expected_pages:
            raise PdfGenerationError(
                f"PDF kết quả có {len(verification.pages)} trang, dự kiến {expected_pages} trang."
            )
        os.replace(temp_path, output_path)
        temp_path = None
        if progress:
            progress(100, f"Hoàn tất: {expected_pages} trang")
        return expected_pages
    except PdfGenerationError:
        raise
    except Exception as exc:
        raise PdfGenerationError(f"Không thể tạo PDF kết quả: {exc}") from exc
    finally:
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass


def generate_back_only_pdf(
    output_path: Path,
    matches: list[MatchedCandidate],
    progress: ProgressCallback | None = None,
) -> int:
    if output_path.suffix.lower() != ".pdf":
        raise PdfGenerationError("File đầu ra phải có phần mở rộng .pdf.")
    if not matches:
        raise PdfGenerationError("Không có dữ liệu học viên để xuất PDF.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None
    try:
        if progress:
            progress(0, "Bắt đầu tạo các trang QR...")
        back_buffer = _build_back_pdf(matches, progress)
        back_reader = PdfReader(back_buffer, strict=False)
        if len(back_reader.pages) != len(matches):
            raise PdfGenerationError("Số trang QR được tạo không chính xác.")

        writer = PdfWriter()
        writer.add_metadata({
            "/Title": "Mã QR thanh toán của học viên",
            "/Author": "QR BBTH Tool",
            "/Subject": "Mỗi học viên một trang A4",
        })
        total = len(matches)
        for index, page in enumerate(back_reader.pages, start=1):
            writer.add_page(page)
            if progress and (index == total or index % 10 == 0):
                progress(45 + int(index / total * 50), f"Đang ghi PDF: {index}/{total}")

        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".pdf",
            prefix="qr_only_",
            dir=output_path.parent,
            delete=False,
        ) as temp_file:
            temp_path = Path(temp_file.name)
            writer.write(temp_file)

        verification = PdfReader(str(temp_path), strict=False)
        expected_pages = len(matches)
        if len(verification.pages) != expected_pages:
            raise PdfGenerationError(
                f"PDF kết quả có {len(verification.pages)} trang, dự kiến {expected_pages} trang."
            )
        os.replace(temp_path, output_path)
        temp_path = None
        if progress:
            progress(100, f"Hoàn tất: {expected_pages} trang")
        return expected_pages
    except PdfGenerationError:
        raise
    except Exception as exc:
        raise PdfGenerationError(f"Không thể tạo PDF kết quả: {exc}") from exc
    finally:
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
