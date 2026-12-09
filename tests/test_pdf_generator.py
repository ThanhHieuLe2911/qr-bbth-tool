import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.models import CandidateRecord, MatchedCandidate, PaymentRecord
from app.pdf_generator import (
    TRAINING_CENTER_NAME,
    _draw_back_page,
    generate_back_only_pdf,
    generate_duplex_pdf,
)


def make_png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (200, 221), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def make_payment(kind: str, purpose: str | None = None, amount: str | None = None) -> PaymentRecord:
    # amount mặc định: ô tô (Hình 350k, Đường trường 80k, GPLX 115k).
    defaults = {"mon2": "350.000", "mon3": "80.000", "gplx": "115.000"}
    return PaymentRecord(
        kind=kind,  # type: ignore[arg-type]
        source_file=Path("source.xlsx"),
        excel_row=2,
        stt="1",
        name="NGUYỄN VĂN A",
        date_of_birth="01/01/2000",
        raw_identifier="001204048906",
        identifier="001204048906",
        license_class="B1",
        amount=amount or defaults.get(kind, "115.000"),
        image_bytes=make_png(),
        image_format="PNG",
        image_width=200,
        image_height=221,
        purpose=purpose,  # type: ignore[arg-type]
    )


class PdfGeneratorTests(unittest.TestCase):
    def test_three_qr_rows_are_staggered_right_left_right(self) -> None:
        candidate = CandidateRecord(
            page_index=1,
            sbd="1",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048906",
            identifier="001204048906",
            license_class="B1",
        )
        match = MatchedCandidate(
            candidate=candidate,
            mon2=make_payment("mon2"),
            mon3=make_payment("mon3"),
            gplx=make_payment("gplx"),
        )
        pdf = canvas.Canvas(BytesIO(), pagesize=A4)

        with patch("app.pdf_generator._draw_staggered_payment_row") as draw_row:
            _draw_back_page(pdf, match, "Helvetica", "Helvetica-Bold")

        self.assertEqual([round(call.args[3] / mm) for call in draw_row.call_args_list], [165, 99, 33])
        self.assertEqual([call.args[4] for call in draw_row.call_args_list], [True, False, True])

    def test_two_qr_rows_are_staggered_right_left(self) -> None:
        candidate = CandidateRecord(
            page_index=1,
            sbd="1",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048906",
            identifier="001204048906",
            license_class="B1",
        )
        match = MatchedCandidate(
            candidate,
            make_payment("mon2", purpose="duong_truong", amount="80.000"),
            make_payment("gplx", purpose="gplx"),
        )
        pdf = canvas.Canvas(BytesIO(), pagesize=A4)

        with patch("app.pdf_generator._draw_staggered_payment_row") as draw_row:
            _draw_back_page(pdf, match, "Helvetica", "Helvetica-Bold")

        self.assertEqual([round(call.args[3] / mm) for call in draw_row.call_args_list], [151, 79])
        self.assertEqual([call.args[4] for call in draw_row.call_args_list], [True, False])
        self.assertIn("ĐƯỜNG TRƯỜNG", draw_row.call_args_list[0].args[2])

    def test_interleaves_front_and_staggered_back(self) -> None:
        candidate = CandidateRecord(
            page_index=1,
            sbd="1",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048906",
            identifier="001204048906",
            license_class="B1",
        )
        match = MatchedCandidate(candidate, make_payment("mon2"), make_payment("gplx"))

        with tempfile.TemporaryDirectory() as directory:
            front_path = Path(directory) / "front.pdf"
            output_path = Path(directory) / "output.pdf"
            front = canvas.Canvas(str(front_path), pagesize=A4)
            # File BBTH phải có đầy đủ CCCD để tool tra cứu đúng trang.
            front.drawString(72, 760, "FRONT PAGE")
            front.drawString(72, 720, "SBD: 1")
            front.drawString(72, 700, "Họ và tên thí sinh: NGUYỄN VĂN A")
            front.drawString(72, 680, "Ngày tháng năm sinh: 01/01/2000")
            front.drawString(72, 660, "Số định danh: 001204048906")
            front.drawString(72, 640, "Sát hạch giấy phép lái xe hạng: B1")
            front.save()

            pages = generate_duplex_pdf(front_path, output_path, [match])
            reader = PdfReader(str(output_path))
            self.assertEqual(pages, 2)
            self.assertEqual(len(reader.pages), 2)
            self.assertIn("FRONT PAGE", reader.pages[0].extract_text())
            back_text = reader.pages[1].extract_text()
            self.assertIn(TRAINING_CENTER_NAME, back_text)
            self.assertIn("Họ và tên:", back_text)
            self.assertIn("Ngày sinh:", back_text)
            self.assertIn("Số CCCD:", back_text)
            self.assertIn("HÌNH", back_text)
            self.assertIn("GIẤY PHÉP LÁI XE", back_text)
            self.assertLess(back_text.index("HÌNH"), back_text.index("GIẤY PHÉP LÁI XE"))

    def test_renders_three_qr_in_payment_order(self) -> None:
        candidate = CandidateRecord(
            page_index=1,
            sbd="1",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048906",
            identifier="001204048906",
            license_class="B1",
        )
        match = MatchedCandidate(
            candidate=candidate,
            mon2=make_payment("mon2"),
            mon3=make_payment("mon3"),
            gplx=make_payment("gplx"),
        )

        with tempfile.TemporaryDirectory() as directory:
            front_path = Path(directory) / "front.pdf"
            output_path = Path(directory) / "output.pdf"
            front = canvas.Canvas(str(front_path), pagesize=A4)
            front.drawString(72, 760, "FRONT PAGE")
            front.drawString(72, 720, "SBD: 1")
            front.drawString(72, 700, "Họ và tên thí sinh: NGUYỄN VĂN A")
            front.drawString(72, 680, "Ngày tháng năm sinh: 01/01/2000")
            front.drawString(72, 660, "Số định danh: 001204048906")
            front.drawString(72, 640, "Sát hạch giấy phép lái xe hạng: B1")
            front.save()

            pages = generate_duplex_pdf(front_path, output_path, [match])
            reader = PdfReader(str(output_path))
            self.assertEqual(pages, 2)
            back_text = reader.pages[1].extract_text()
            self.assertIn("HÌNH", back_text)
            self.assertIn("ĐƯỜNG TRƯỜNG", back_text)
            self.assertIn("GIẤY PHÉP LÁI XE", back_text)
            self.assertLess(back_text.index("HÌNH"), back_text.index("ĐƯỜNG TRƯỜNG"))
            self.assertLess(back_text.index("ĐƯỜNG TRƯỜNG"), back_text.index("GIẤY PHÉP LÁI XE"))

    def test_generates_back_only_pdf(self) -> None:
        candidate = CandidateRecord(
            page_index=1,
            sbd="",
            name="NGUYỄN VĂN A",
            date_of_birth="01/01/2000",
            raw_identifier="001204048906",
            identifier="001204048906",
            license_class="B1",
        )
        match = MatchedCandidate(candidate, make_payment("mon2"), make_payment("gplx"))

        with tempfile.TemporaryDirectory() as directory:
            output_path = Path(directory) / "qr_only.pdf"
            pages = generate_back_only_pdf(output_path, [match])
            reader = PdfReader(str(output_path))
            self.assertEqual(pages, 1)
            self.assertEqual(len(reader.pages), 1)
            self.assertIn(TRAINING_CENTER_NAME, reader.pages[0].extract_text())


if __name__ == "__main__":
    unittest.main()
