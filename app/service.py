from __future__ import annotations

from pathlib import Path

from .matching import match_payment_workbooks, match_records
from .models import InputSignature, PreparedData
from .payment_rules import classify_payment_purposes
from .pdf_generator import ProgressCallback, generate_back_only_pdf, generate_duplex_pdf
from .pdf_reader import read_bbth
from .utils import ensure_supported_file
from .xlsx_reader import read_payment_workbook


class ToolService:
    def validate(
        self,
        bbth_path: str | Path | None,
        mon2_path: str | Path,
        gplx_path: str | Path,
        mon3_path: str | Path | None = None,
    ) -> PreparedData:
        bbth = Path(bbth_path).expanduser().resolve() if bbth_path else None
        mon2 = Path(mon2_path).expanduser().resolve()
        gplx = Path(gplx_path).expanduser().resolve()
        mon3 = Path(mon3_path).expanduser().resolve() if mon3_path else None

        if bbth:
            ensure_supported_file(bbth, ".pdf", "Biên bản tổng hợp")
        ensure_supported_file(mon2, ".xlsx", "QR Môn 2")
        if mon3:
            ensure_supported_file(mon3, ".xlsx", "QR Môn 3")
        ensure_supported_file(gplx, ".xlsx", "QR GPLX")

        mon2_result = read_payment_workbook(mon2, "mon2")
        mon3_result = read_payment_workbook(mon3, "mon3") if mon3 else None
        gplx_result = read_payment_workbook(gplx, "gplx")
        workbook_issues = (
            mon2_result.issues
            + (mon3_result.issues if mon3_result else [])
            + gplx_result.issues
        )
        if bbth:
            candidates, bbth_issues = read_bbth(bbth)
            matches, issues = match_records(
                candidates,
                mon2_result.records,
                gplx_result.records,
                mon3_records=mon3_result.records if mon3_result else None,
                initial_issues=bbth_issues + workbook_issues,
            )
        else:
            matches, issues = match_payment_workbooks(
                mon2_result.records,
                gplx_result.records,
                mon3_records=mon3_result.records if mon3_result else None,
                initial_issues=workbook_issues,
            )
        matches, issues = classify_payment_purposes(
            matches,
            mon3_enabled=mon3 is not None,
            initial_issues=issues,
        )
        signatures = tuple(InputSignature.from_path(path) for path in (bbth, mon2, mon3, gplx) if path)
        return PreparedData(
            bbth_path=bbth,
            mon2_path=mon2,
            mon3_path=mon3,
            gplx_path=gplx,
            matches=matches,
            issues=issues,
            signatures=signatures,
        )

    def export(
        self,
        prepared: PreparedData,
        output_path: str | Path,
        progress: ProgressCallback | None = None,
    ) -> int:
        if not prepared.can_export:
            raise ValueError("Dữ liệu còn lỗi nên chưa thể xuất PDF.")
        changed = [signature.path.name for signature in prepared.signatures if not signature.is_current()]
        if changed:
            raise ValueError(
                "Các file đầu vào đã thay đổi sau khi kiểm tra: " + ", ".join(changed) + ". Hãy kiểm tra dữ liệu lại."
            )
        output = Path(output_path).expanduser().resolve()
        if prepared.bbth_path:
            return generate_duplex_pdf(prepared.bbth_path, output, prepared.matches, progress)
        return generate_back_only_pdf(output, prepared.matches, progress)
