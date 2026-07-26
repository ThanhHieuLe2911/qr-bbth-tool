from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.service import ToolService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Tạo PDF QR, có thể ghép kèm Biên bản tổng hợp.")
    parser.add_argument("--bbth", help="File Biên bản tổng hợp PDF (tùy chọn)")
    parser.add_argument("--mon2", required=True, help="File QR Môn 2 XLSX")
    parser.add_argument("--mon3", help="File QR Môn 3 XLSX (tùy chọn cho hồ sơ ô tô)")
    parser.add_argument("--gplx", required=True, help="File QR GPLX XLSX")
    parser.add_argument("--output", help="File PDF kết quả")
    parser.add_argument("--check-only", action="store_true", help="Chỉ kiểm tra, không xuất PDF")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    service = ToolService()
    try:
        prepared = service.validate(args.bbth, args.mon2, args.gplx, mon3_path=args.mon3)
    except Exception as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        return 2

    print(
        f"Học viên: {len(prepared.matches)} | 3 QR: {prepared.three_count} | "
        f"2 QR: {prepared.two_count} | "
        f"1 QR: {prepared.one_count} | 0 QR: {prepared.zero_count} | "
        f"Lỗi: {prepared.error_count} | Cảnh báo: {prepared.warning_count}"
    )
    for issue in prepared.issues:
        print(f"[{issue.severity.upper()}] {issue.code}: {issue.message}")
    if not prepared.can_export:
        return 2
    if args.check_only:
        return 0
    if not args.output:
        print("LỖI: cần --output khi không dùng --check-only.", file=sys.stderr)
        return 2

    def progress(percent: int, message: str) -> None:
        print(f"{percent:3d}% {message}")

    try:
        pages = service.export(prepared, Path(args.output), progress)
    except Exception as exc:
        print(f"LỖI: {exc}", file=sys.stderr)
        return 2
    print(f"Đã tạo {pages} trang: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
