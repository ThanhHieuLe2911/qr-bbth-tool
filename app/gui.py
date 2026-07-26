from __future__ import annotations

import os
import sys
import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .models import PreparedData
from .service import ToolService


def resource_path(relative_path: str) -> Path:
    base_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base_path / relative_path


class QRToolApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.service = ToolService()
        self.prepared: PreparedData | None = None
        self.busy = False
        self.event_queue: queue.Queue[tuple[str, tuple[object, ...]]] = queue.Queue()

        root.title("QR BBTH Tool")
        self.app_icon = tk.PhotoImage(file=str(resource_path("assets/app_icon.png")))
        root.iconphoto(True, self.app_icon)
        root.geometry("980x720")
        root.minsize(900, 650)

        self.bbth_var = tk.StringVar()
        self.mon2_var = tk.StringVar()
        self.mon3_var = tk.StringVar()
        self.gplx_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.summary_var = tk.StringVar(value="Chưa kiểm tra dữ liệu.")
        self.status_var = tk.StringVar(value="Sẵn sàng")

        self._configure_style()
        self._build_ui()
        self.root.after(100, self._process_worker_events)

    def _configure_style(self) -> None:
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Title.TLabel", font=("Segoe UI", 18, "bold"))
        style.configure("Subtitle.TLabel", font=("Segoe UI", 10))
        style.configure("Summary.TLabel", font=("Segoe UI", 10, "bold"), foreground="#1F2937")
        style.configure("Primary.TButton", font=("Segoe UI", 10, "bold"))

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=18)
        container.pack(fill="both", expand=True)

        ttk.Label(container, text="TẠO FILE MÃ QR THANH TOÁN", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            container,
            text="Vui lòng làm theo các bước bên dưới để ứng dụng chạy được hiệu quả",
            style="Subtitle.TLabel",
        ).pack(anchor="w", pady=(2, 15))

        input_frame = ttk.LabelFrame(container, text="1. Chọn file đầu vào", padding=12)
        input_frame.pack(fill="x")
        input_frame.columnconfigure(1, weight=1)
        self._file_row(input_frame, 0, "Biên bản tổng hợp (.PDF, tùy chọn)", self.bbth_var, "pdf")
        self._file_row(input_frame, 1, "QR Môn 2 (định dạng .XLSX)", self.mon2_var, "xlsx")
        self._file_row(input_frame, 2, "QR Môn 3 (định dạng .XLSX, tùy chọn)", self.mon3_var, "xlsx")
        self._file_row(input_frame, 3, "QR cấp GPLX (định dạng .XLSX)", self.gplx_var, "xlsx")

        action_row = ttk.Frame(container)
        action_row.pack(fill="x", pady=12)
        self.validate_button = ttk.Button(
            action_row,
            text="Kiểm tra dữ liệu",
            style="Primary.TButton",
            command=self._start_validation,
        )
        self.validate_button.pack(side="left")
        ttk.Label(action_row, textvariable=self.summary_var, style="Summary.TLabel").pack(side="left", padx=15)

        result_frame = ttk.LabelFrame(container, text="2. Kết quả kiểm tra", padding=10)
        result_frame.pack(fill="both", expand=True)
        result_frame.rowconfigure(0, weight=1)
        result_frame.columnconfigure(0, weight=1)
        columns = ("severity", "message")
        self.issue_tree = ttk.Treeview(result_frame, columns=columns, show="headings", height=10)
        self.issue_tree.heading("severity", text="Mức độ")
        self.issue_tree.heading("message", text="Nội dung")
        self.issue_tree.column("severity", width=90, anchor="center", stretch=False)
        self.issue_tree.column("message", width=1450, stretch=False)
        vertical_scrollbar = ttk.Scrollbar(result_frame, orient="vertical", command=self.issue_tree.yview)
        horizontal_scrollbar = ttk.Scrollbar(result_frame, orient="horizontal", command=self.issue_tree.xview)
        self.issue_tree.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )
        self.issue_tree.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")

        output_frame = ttk.LabelFrame(container, text="3. Xuất PDF", padding=12)
        output_frame.pack(fill="x", pady=(12, 0))
        output_frame.columnconfigure(1, weight=1)
        ttk.Label(output_frame, text="File kết quả").grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Entry(output_frame, textvariable=self.output_var).grid(row=0, column=1, sticky="ew")
        ttk.Button(output_frame, text="Chọn nơi lưu...", command=self._browse_output).grid(row=0, column=2, padx=(8, 0))

        controls = ttk.Frame(output_frame)
        controls.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(10, 0))
        self.export_button = ttk.Button(
            controls,
            text="Xuất PDF",
            style="Primary.TButton",
            command=self._start_export,
            state="disabled",
        )
        self.export_button.pack(side="left")
        ttk.Label(
            controls,
            text="Hỗ trợ tối đa 3 QR: Môn 2 - Môn 3 - GPLX",
        ).pack(side="left", padx=15)

        self.progress = ttk.Progressbar(container, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(12, 3))
        ttk.Label(container, textvariable=self.status_var).pack(anchor="w")

    def _file_row(self, parent: ttk.Frame, row: int, label: str, variable: tk.StringVar, extension: str) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10), pady=4)
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", pady=4)
        entry.bind("<KeyRelease>", lambda _event: self._invalidate_validation())
        ttk.Button(
            parent,
            text="Chọn file...",
            command=lambda: self._browse_input(variable, extension),
        ).grid(row=row, column=2, padx=(8, 0), pady=4)

    def _browse_input(self, variable: tk.StringVar, extension: str) -> None:
        filetypes = [("PDF", "*.pdf")] if extension == "pdf" else [("Excel", "*.xlsx")]
        selected = filedialog.askopenfilename(filetypes=filetypes + [("Tất cả file", "*.*")])
        if selected:
            variable.set(selected)
            self._invalidate_validation()
            if extension == "pdf" and not self.output_var.get():
                source = Path(selected)
                self.output_var.set(str(source.with_name(f"{source.stem}_kem_QR.pdf")))

    def _browse_output(self) -> None:
        initial = Path(self.output_var.get()) if self.output_var.get() else Path.cwd() / "QR_hoc_vien.pdf"
        selected = filedialog.asksaveasfilename(
            defaultextension=".pdf",
            filetypes=[("PDF", "*.pdf")],
            initialdir=str(initial.parent),
            initialfile=initial.name,
        )
        if selected:
            self.output_var.set(selected)

    def _invalidate_validation(self) -> None:
        self.prepared = None
        self.export_button.configure(state="disabled")
        self.summary_var.set("Dữ liệu đầu vào đã thay đổi; cần kiểm tra lại.")

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.validate_button.configure(state=state)
        if busy:
            self.export_button.configure(state="disabled")
        elif self.prepared and self.prepared.can_export:
            self.export_button.configure(state="normal")

    def _start_validation(self) -> None:
        if self.busy:
            return
        paths = (
            self.bbth_var.get().strip(),
            self.mon2_var.get().strip(),
            self.mon3_var.get().strip(),
            self.gplx_var.get().strip(),
        )
        if not paths[1] or not paths[3]:
            messagebox.showwarning("Thiếu file", "Vui lòng chọn QR Môn 2 và QR GPLX.")
            return
        self._set_busy(True)
        self.progress["value"] = 0
        self.status_var.set("Đang đọc và đối chiếu dữ liệu...")
        threading.Thread(target=self._validate_worker, args=paths, daemon=True).start()

    def _validate_worker(self, bbth: str, mon2: str, mon3: str, gplx: str) -> None:
        try:
            prepared = self.service.validate(bbth or None, mon2, gplx, mon3_path=mon3 or None)
            self.event_queue.put(("validation_succeeded", (prepared,)))
        except Exception as exc:
            self.event_queue.put(("operation_failed", ("Không thể kiểm tra dữ liệu", exc)))

    def _validation_succeeded(self, prepared: PreparedData) -> None:
        self.prepared = prepared
        self.issue_tree.delete(*self.issue_tree.get_children())
        if prepared.issues:
            labels = {"error": "Lỗi", "warning": "Cảnh báo", "info": "Thông tin"}
            for issue in prepared.issues:
                self.issue_tree.insert("", "end", values=(labels[issue.severity], issue.message))
        else:
            self.issue_tree.insert("", "end", values=("OK", "Không phát hiện lỗi dữ liệu."))

        self.summary_var.set(
            f"{len(prepared.matches)} học viên • 3 QR: {prepared.three_count} • "
            f"2 QR: {prepared.two_count} • "
            f"1 QR: {prepared.one_count} • 0 QR: {prepared.zero_count} • "
            f"Lỗi: {prepared.error_count} • Cảnh báo: {prepared.warning_count}"
        )
        self.progress["value"] = 100
        if prepared.can_export:
            if prepared.bbth_path:
                self.export_button.configure(text="Xuất PDF hai mặt")
                self.status_var.set("Dữ liệu hợp lệ. Có thể xuất PDF hai mặt.")
            else:
                self.export_button.configure(text="Xuất các trang QR")
                self.status_var.set("Dữ liệu hợp lệ. Có thể xuất PDF chỉ gồm các trang QR.")
        else:
            self.status_var.set("Dữ liệu còn lỗi. Vui lòng xem danh sách và sửa file nguồn.")
        self._set_busy(False)

    def _start_export(self) -> None:
        if self.busy or not self.prepared:
            return
        output = self.output_var.get().strip()
        if not output:
            messagebox.showwarning("Thiếu nơi lưu", "Vui lòng chọn file PDF kết quả.")
            return
        output_path = Path(output)
        if output_path.suffix.lower() != ".pdf":
            messagebox.showwarning("Sai định dạng", "File kết quả phải có phần mở rộng .pdf.")
            return
        if output_path.exists() and not messagebox.askyesno(
            "Xác nhận ghi đè",
            f"File đã tồn tại:\n\n{output_path}\n\nBạn có muốn thay thế file này không?",
        ):
            return
        self._set_busy(True)
        self.progress["value"] = 0
        self.status_var.set("Đang tạo PDF...")
        threading.Thread(target=self._export_worker, args=(self.prepared, output), daemon=True).start()

    def _export_worker(self, prepared: PreparedData, output: str) -> None:
        try:
            pages = self.service.export(prepared, output, self._thread_progress)
            self.event_queue.put(("export_succeeded", (Path(output), pages)))
        except Exception as exc:
            self.event_queue.put(("operation_failed", ("Không thể xuất PDF", exc)))

    def _thread_progress(self, percent: int, message: str) -> None:
        self.event_queue.put(("progress", (percent, message)))

    def _process_worker_events(self) -> None:
        try:
            while True:
                event, payload = self.event_queue.get_nowait()
                if event == "validation_succeeded":
                    self._validation_succeeded(payload[0])  # type: ignore[arg-type]
                elif event == "export_succeeded":
                    self._export_succeeded(payload[0], payload[1])  # type: ignore[arg-type]
                elif event == "operation_failed":
                    self._operation_failed(payload[0], payload[1])  # type: ignore[arg-type]
                elif event == "progress":
                    self._update_progress(payload[0], payload[1])  # type: ignore[arg-type]
        except queue.Empty:
            pass
        finally:
            self.root.after(100, self._process_worker_events)

    def _update_progress(self, percent: int, message: str) -> None:
        self.progress["value"] = percent
        self.status_var.set(message)

    def _export_succeeded(self, output: Path, pages: int) -> None:
        self.progress["value"] = 100
        self.status_var.set(f"Hoàn tất: {output}")
        self._set_busy(False)
        answer = messagebox.askyesno(
            "Xuất PDF thành công",
            f"Đã tạo {pages} trang.\n\n{output}\n\nBạn có muốn mở thư mục chứa file không?",
        )
        if answer:
            try:
                os.startfile(str(output.parent))  # type: ignore[attr-defined]
            except OSError:
                pass

    def _operation_failed(self, title: str, error: Exception) -> None:
        self.status_var.set(str(error))
        self.progress["value"] = 0
        self._set_busy(False)
        messagebox.showerror(title, str(error))


def run_gui() -> None:
    root = tk.Tk()
    QRToolApp(root)
    root.mainloop()
