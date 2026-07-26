from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


Severity = Literal["error", "warning", "info"]
PaymentKind = Literal["mon2", "mon3", "gplx"]
PaymentPurpose = Literal["hinh", "duong_truong", "thuc_hanh", "gplx"]


@dataclass(frozen=True)
class Issue:
    severity: Severity
    code: str
    message: str


@dataclass(frozen=True)
class CandidateRecord:
    page_index: int
    sbd: str
    name: str
    date_of_birth: str
    raw_identifier: str
    identifier: str
    license_class: str = ""


@dataclass(frozen=True)
class PaymentRecord:
    kind: PaymentKind
    source_file: Path
    excel_row: int
    stt: str
    name: str
    date_of_birth: str
    raw_identifier: str
    identifier: str
    license_class: str
    amount: str
    image_bytes: bytes = field(repr=False)
    image_format: str = "PNG"
    image_width: int = 0
    image_height: int = 0
    purpose: PaymentPurpose | None = None


@dataclass(frozen=True)
class MatchedCandidate:
    candidate: CandidateRecord
    mon2: PaymentRecord | None
    gplx: PaymentRecord | None
    mon3: PaymentRecord | None = None

    @property
    def qr_count(self) -> int:
        return sum(record is not None for record in (self.mon2, self.mon3, self.gplx))


@dataclass(frozen=True)
class InputSignature:
    path: Path
    size: int
    modified_ns: int

    @classmethod
    def from_path(cls, path: Path) -> "InputSignature":
        stat = path.stat()
        return cls(path=path.resolve(), size=stat.st_size, modified_ns=stat.st_mtime_ns)

    def is_current(self) -> bool:
        try:
            stat = self.path.stat()
        except OSError:
            return False
        return stat.st_size == self.size and stat.st_mtime_ns == self.modified_ns


@dataclass
class PreparedData:
    bbth_path: Path | None
    mon2_path: Path
    gplx_path: Path
    mon3_path: Path | None
    matches: list[MatchedCandidate]
    issues: list[Issue]
    signatures: tuple[InputSignature, ...]

    @property
    def error_count(self) -> int:
        return sum(issue.severity == "error" for issue in self.issues)

    @property
    def warning_count(self) -> int:
        return sum(issue.severity == "warning" for issue in self.issues)

    @property
    def both_count(self) -> int:
        return self.two_count

    @property
    def three_count(self) -> int:
        return sum(match.qr_count == 3 for match in self.matches)

    @property
    def two_count(self) -> int:
        return sum(match.qr_count == 2 for match in self.matches)

    @property
    def one_count(self) -> int:
        return sum(match.qr_count == 1 for match in self.matches)

    @property
    def zero_count(self) -> int:
        return sum(match.qr_count == 0 for match in self.matches)

    @property
    def can_export(self) -> bool:
        return bool(self.matches) and self.error_count == 0


@dataclass
class WorkbookReadResult:
    records: list[PaymentRecord]
    issues: list[Issue]
