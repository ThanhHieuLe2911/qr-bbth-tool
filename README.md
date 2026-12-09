# QR BBTH Tool

Ứng dụng Windows chạy ngoại tuyến để đối chiếu học viên và tạo PDF mã QR thanh toán lệ phí sát hạch lái xe mô tô hoặc ô tô.

Ứng dụng hỗ trợ hai chế độ:

- Có Biên bản tổng hợp (BBTH): xuất PDF in hai mặt, xen kẽ một trang BBTH và một trang QR cho từng học viên.
- Không có BBTH: xuất riêng các trang QR A4, mỗi học viên một trang.

## Tính năng chính

- Đối chiếu ưu tiên tuyệt đối bằng số CCCD/định danh đã chuẩn hóa (không ghép hai số CCCD khác nhau để tránh ghép nhầm học viên).
- Tự bổ sung số `0` đầu khi Excel làm mất số `0` của CCCD 12 chữ số.
- Hỗ trợ định danh chữ-số như `EN 0744005`.
- Đối khớp chặt họ tên, ngày sinh và hạng GPLX giữa BBTH và các file QR; chặn xuất nếu có sai lệch hoặc trùng lặp.
- Đọc trực tiếp ảnh QR nhúng trong Excel (parse `.xlsx` trực tiếp bằng `zipfile` + XML, không cần `openpyxl`), không tái tạo mã QR.
- Kiểm tra file nguồn có bị thay đổi sau bước xác thực hay không trước khi xuất PDF.
- Hoạt động hoàn toàn ngoại tuyến trên máy, không gửi dữ liệu học viên lên Internet.

## Quy tắc phân loại QR

Ứng dụng phân loại mục đích QR dựa trên **mệnh giá tiền thực tế trên QR** kết hợp **hạng GPLX**, không phụ thuộc vào tên file nguồn (ví dụ: QR mệnh giá `115.000` đ nằm trong file Môn 2 vẫn được phân loại là lệ phí cấp GPLX).

### Hồ sơ mô tô (hạng bắt đầu bằng `A`, ví dụ `A1`, `A1m`, `A`)

- Không chọn file Môn 3 (không có sát hạch Sa hình và Đường trường).
- `70.000` đ → lệ phí sát hạch **Thực hành**.
- `115.000` đ → lệ phí cấp **GPLX**.

### Hồ sơ ô tô (các hạng còn lại: `B`, `B.01`, `B1`, `B2`, `C`, ...)

- File Môn 3 là **tùy chọn** (chọn thêm khi trung tâm xuất file QR Môn 3 riêng).
- `350.000` đ → lệ phí sát hạch **Hình**.
- `80.000` đ → lệ phí sát hạch **Đường trường**.
- `115.000` đ → lệ phí cấp **GPLX**.

Ứng dụng chặn xuất nếu:

- Không đọc được số tiền hoặc mệnh giá không nằm trong các mức phí quy định trên.
- Một học viên có từ hai QR trở lên cùng một nội dung thanh toán.

> **Lưu ý khi phát triển/tùy biến cho đơn vị khác:**
> - Các hằng số mệnh giá phí (`HINH_FEE`, `DUONG_TRUONG_FEE`, `THUC_HANH_FEE`, `GPLX_FEE`) nằm trong `app/payment_rules.py`.
> - Tên cơ sở in trên trang QR (`TRAINING_CENTER_NAME`) nằm trong `app/pdf_generator.py`.

## Thứ tự học viên và bố cục QR

Thứ tự học viên trong PDF kết quả:

- **Có BBTH**: sắp xếp tăng dần theo **SBD** đọc từ BBTH.
- **Không có BBTH**: sắp xếp tăng dần theo **STT** trong file QR (ưu tiên `Môn 2` → `Môn 3` → `GPLX`; nếu thiếu hoặc trùng STT thì sắp theo tên tiếng Việt).

Thứ tự QR trên từng trang được sắp xếp theo nội dung thực tế, không theo tên file nguồn:

```text
Hình/Thực hành → Đường trường → GPLX
```

- Có 3 QR: xếp thành ba hàng so le phải – trái – phải.
- Có 2 QR: xếp thành hai hàng so le phải – trái.
- Có 1 QR: đặt giữa trang.

Trang QR hiển thị:

- Tên cơ sở: `Trung tâm GDNN Lái xe An Cư`.
- Họ và tên học viên.
- Ngày sinh.
- Số CCCD/định danh.
- Nội dung và số tiền của từng QR.

## Định dạng đầu vào

### Biên bản tổng hợp

- Định dạng `.pdf`.
- Không bắt buộc.
- Mỗi học viên nằm trên một trang.
- PDF phải có lớp văn bản; ứng dụng không OCR PDF scan để tránh ghép nhầm học viên.

### Các file QR

- Định dạng `.xlsx`.
- QR Môn 2: bắt buộc.
- QR Môn 3: tùy chọn (dùng cho hồ sơ ô tô khi có file Môn 3 riêng; bỏ trống với hồ sơ mô tô).
- QR cấp GPLX: bắt buộc.

Các cột yêu cầu:

```text
Họ tên thí sinh
Ngày sinh
Số căn cước
Hạng GPLX
Số tiền
Mã QR
```

*(Tùy chọn thêm cột `STT` để sắp xếp thứ tự học viên khi xuất ở chế độ không có BBTH.)*

Ảnh QR phải là ảnh nhúng dạng drawing neo đúng dòng học viên trong cột `Mã QR` (không hỗ trợ ảnh kiểu *Place in Cell* của Excel 365). Mỗi dòng dữ liệu phải có đúng một ảnh QR.

## Cấu trúc mã nguồn

```text
QR_BBTH_Tool/
├── main.py                 # Điểm khởi chạy giao diện desktop (Tkinter)
├── cli.py                  # Điểm khởi chạy dòng lệnh (CLI)
├── app/
│   ├── gui.py              # Giao diện người dùng Windows (Tkinter + worker thread)
│   ├── service.py          # Điều phối validate và export (ToolService)
│   ├── pdf_reader.py       # Đọc thông tin thí sinh từ PDF Biên bản tổng hợp
│   ├── xlsx_reader.py      # Đọc bảng dữ liệu và ảnh QR trực tiếp từ .xlsx
│   ├── matching.py         # Ghép học viên giữa BBTH/Excel và sắp xếp SBD/STT
│   ├── payment_rules.py    # Quy định mệnh giá lệ phí và phân loại mục đích QR
│   ├── pdf_generator.py    # Vẽ trang QR (ReportLab) và ghép PDF 2 mặt (pypdf)
│   ├── models.py           # Các dataclass dữ liệu dùng chung
│   └── utils.py            # Chuẩn hóa tên, ngày sinh, CCCD, hạng GPLX, số tiền
├── assets/                 # Icon ứng dụng (.ico, .png)
├── tests/                  # Bộ kiểm thử đơn vị (unittest / pytest)
├── requirements.txt        # Danh sách thư viện Python cần cài
├── run_tool.bat            # Script mở nhanh GUI bằng .venv trên Windows
└── build_windows.bat       # Script chạy test và đóng gói QR_BBTH_Tool.exe
```

## Cài đặt môi trường để sửa code

Phần này dành cho người được bàn giao mã nguồn để sửa, chạy kiểm thử và đóng gói lại ứng dụng. Nếu chỉ sử dụng file `QR_BBTH_Tool.exe` thì không cần thực hiện các bước này.

### Bước 1: Cài phần mềm cần thiết

1. Tải [Python dành cho Windows](https://www.python.org/downloads/windows/), chọn bản Python `3.13.x` 64-bit.
2. Chạy bộ cài Python. Nếu trình cài đặt có tùy chọn **Add python.exe to PATH** hoặc **Add Python to PATH**, hãy đánh dấu tùy chọn này trước khi cài.
3. Tải và cài [Git for Windows](https://git-scm.com/download/win) nếu nhận và gửi lại code qua GitHub.
4. Có thể cài [Visual Studio Code](https://code.visualstudio.com/download) để chỉnh sửa code thuận tiện hơn.

Microsoft Excel không bắt buộc để ứng dụng hoạt động. Chỉ cần Excel hoặc LibreOffice khi muốn tự mở và kiểm tra trực tiếp nội dung các file `.xlsx`.

Sau khi cài xong, đóng rồi mở lại Command Prompt và kiểm tra:

```cmd
py -3.13 --version
git --version
```

Nếu lệnh đầu tiên hiển thị `Python 3.13.x` thì Python đã được cài đúng. Nếu Windows báo không nhận diện được lệnh, hãy khởi động lại máy hoặc cài lại Python với tùy chọn thêm Python vào `PATH`.

### Bước 2: Lấy mã nguồn

Cách khuyến nghị là clone repository:

```cmd
git clone https://github.com/ThanhHieuLe2911/qr-bbth-tool.git
cd qr-bbth-tool
```

Nếu nhận dự án dưới dạng file ZIP:

1. Giải nén toàn bộ file ZIP.
2. Mở thư mục vừa giải nén trong File Explorer.
3. Bấm vào thanh địa chỉ, nhập `cmd` rồi nhấn Enter để mở Command Prompt đúng tại thư mục dự án.

Không cần sao chép các thư mục `.venv`, `build`, `dist`, `__pycache__` hoặc `.pytest_cache` từ máy cũ. Chúng sẽ được tạo lại trên máy mới.

### Bước 3: Tạo môi trường và cài thư viện

Chạy lần lượt các lệnh sau trong thư mục dự án:

```cmd
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Việc tải thư viện cần kết nối Internet và chỉ phải thực hiện lại khi tạo `.venv` mới hoặc khi `requirements.txt` thay đổi.

### Bước 4: Kiểm tra cài đặt

Chạy toàn bộ kiểm thử:

```cmd
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Nếu cuối kết quả hiển thị `OK`, tiếp tục mở ứng dụng bằng cách nhấp đúp `run_tool.bat` hoặc chạy:

```cmd
.venv\Scripts\python.exe main.py
```

### Bước 5: Quy trình sau khi sửa code

Sau mỗi lần sửa:

1. Chạy lại toàn bộ kiểm thử.
2. Mở ứng dụng và thử bằng bộ dữ liệu mô tô, ô tô phù hợp.
3. Chỉ chạy `build_windows.bat` khi các kiểm thử đều đạt.
4. Lấy file mới tại `dist\QR_BBTH_Tool.exe`.

Nếu được cấp quyền đẩy code lên GitHub, có thể lưu thay đổi bằng:

```cmd
git status
git add .
git commit -m "Mô tả ngắn thay đổi đã thực hiện"
git push origin main
```

Không sử dụng `git add .` nếu trong thư mục đang có dữ liệu học viên chưa được `.gitignore` loại trừ. Luôn kiểm tra danh sách trong `git status` trước khi commit.

## Chạy giao diện

Chạy trực tiếp:

```cmd
.venv\Scripts\python.exe main.py
```

Hoặc nhấp đúp:

```text
run_tool.bat
```

Các bước sử dụng:

1. Chọn QR Môn 2 và QR GPLX.
2. Với hồ sơ ô tô, chọn thêm QR Môn 3 (nếu có file riêng).
3. Nếu muốn tạo file in hai mặt, chọn thêm BBTH. Nếu bỏ trống BBTH, ứng dụng chỉ xuất các trang QR.
4. Bấm **Kiểm tra dữ liệu**.
5. Xem số học viên, số lượng QR và danh sách lỗi/cảnh báo.
6. Chọn nơi lưu và bấm **Xuất PDF**.
7. Nếu có BBTH, in A4 hai mặt và chọn **lật theo cạnh dài**.

## Chạy bằng CLI

Kiểm tra hồ sơ ô tô:

```cmd
.venv\Scripts\python.exe cli.py ^
  --mon2 "Qr Mon 2.xlsx" ^
  --mon3 "Qr Mon 3.xlsx" ^
  --gplx "Qr GPLX.xlsx" ^
  --check-only
```

Xuất riêng các trang QR:

```cmd
.venv\Scripts\python.exe cli.py ^
  --mon2 "Qr Mon 2.xlsx" ^
  --mon3 "Qr Mon 3.xlsx" ^
  --gplx "Qr GPLX.xlsx" ^
  --output "QR_hoc_vien.pdf"
```

Xuất PDF kèm BBTH:

```cmd
.venv\Scripts\python.exe cli.py ^
  --bbth "Bien ban tong hop.pdf" ^
  --mon2 "Qr Mon 2.xlsx" ^
  --mon3 "Qr Mon 3.xlsx" ^
  --gplx "Qr GPLX.xlsx" ^
  --output "BBTH_kem_QR.pdf"
```

Với hồ sơ mô tô hoặc hồ sơ ô tô không có file Môn 3 riêng, bỏ tham số `--mon3`.

## Chạy kiểm thử

Có thể chạy bằng `unittest` (có sẵn trong Python) hoặc `pytest`:

```cmd
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

hoặc:

```cmd
.venv\Scripts\python.exe -m pytest -v
```

## Đóng gói file EXE

Chạy:

```cmd
build_windows.bat
```

Quy trình đóng gói sẽ:

1. Chạy toàn bộ kiểm thử.
2. Dừng nếu có bài kiểm thử thất bại.
3. Đóng gói ứng dụng bằng PyInstaller.
4. Nhúng icon trong thư mục `assets`.

File kết quả:

```text
dist\QR_BBTH_Tool.exe
```

Máy sử dụng file EXE không cần cài Python. Bản `--onefile` có thể khởi động chậm hơn vài giây trong lần mở đầu tiên.

## Kiểm soát an toàn dữ liệu

- Không đưa PDF, XLSX hoặc DOCX chứa dữ liệu học viên lên GitHub.
- Ứng dụng không sửa các file đầu vào.
- Nếu file nguồn thay đổi sau bước kiểm tra, người dùng phải kiểm tra lại trước khi xuất.
- Định danh trùng, ảnh QR thiếu/thừa, ngày sinh hoặc hạng thi không khớp, kết quả ghép mơ hồ, mức phí không phân loại được và khoản thu bị trùng đều chặn xuất.
