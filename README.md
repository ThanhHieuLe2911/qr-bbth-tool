# QR BBTH Tool

Ứng dụng Windows chạy ngoại tuyến để đối chiếu học viên và tạo PDF mã QR thanh toán lệ phí sát hạch lái xe mô tô hoặc ô tô.

Ứng dụng hỗ trợ hai chế độ:

- Có Biên bản tổng hợp (BBTH): xuất PDF in hai mặt, xen kẽ một trang BBTH và một trang QR cho từng học viên.
- Không có BBTH: xuất riêng các trang QR A4, mỗi học viên một trang.

## Tính năng chính

- Đối chiếu ưu tiên bằng số CCCD/định danh đã chuẩn hóa.
- Tự bổ sung số `0` đầu khi Excel làm mất số `0` của CCCD 12 chữ số.
- Hỗ trợ định danh chữ-số như `EN 0744005`.
- Hỗ trợ trường hợp BBTH dùng CMND cũ nhưng Excel dùng CCCD mới.
- Khi CCCD hoặc họ tên khác nhau, kiểm tra bổ sung ngày sinh và hạng GPLX.
- Chặn xuất nếu kết quả đối chiếu không xác định được duy nhất một học viên.
- Đọc trực tiếp ảnh QR nhúng trong Excel, không tái tạo QR.
- Kiểm tra file nguồn có bị thay đổi sau bước xác thực hay không.
- Hoạt động hoàn toàn trên máy, không gửi dữ liệu học viên lên Internet.

## Quy tắc phân loại QR

### Hồ sơ mô tô

- Không chọn file Môn 3.
- QR trong file Môn 2 được hiển thị là lệ phí sát hạch Thực hành.
- QR GPLX được hiển thị là lệ phí cấp Giấy phép lái xe.

### Hồ sơ ô tô

File Môn 3 là bắt buộc để ứng dụng nhận diện mức phí Đường trường theo từng hạng GPLX. Ứng dụng không hard-code số tiền:

1. Học mức phí Đường trường từ file Môn 3 theo từng hạng GPLX.
2. QR trong file Môn 2 có số tiền bằng mức phí Đường trường vừa nhận diện sẽ được phân loại là Đường trường.
3. QR trong file Môn 2 có số tiền khác mức phí Đường trường sẽ được phân loại là Hình.
4. QR trong file GPLX luôn được phân loại là lệ phí cấp GPLX.

Ví dụ, nếu Môn 3 có phí Đường trường là `100.000` đồng:

- QR Môn 2 có số tiền `100.000` đồng → Đường trường.
- QR Môn 2 có số tiền `200.000` đồng → Hình.

Ứng dụng chặn xuất nếu:

- Một hạng GPLX có nhiều mức phí Đường trường trong file Môn 3.
- Không đủ dữ liệu để phân biệt Hình và Đường trường.
- Một học viên có nhiều QR cùng nội dung thanh toán.

## Thứ tự và bố cục QR

QR được sắp xếp theo nội dung thực tế, không theo tên file nguồn:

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
- QR Môn 3: bắt buộc với hồ sơ ô tô, không sử dụng với hồ sơ mô tô.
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

Ảnh QR phải được neo đúng dòng học viên trong cột `Mã QR`. Mỗi dòng dữ liệu phải có đúng một ảnh QR.

## Cài đặt từ mã nguồn

Yêu cầu:

- Windows.
- Python 3.13 hoặc phiên bản tương thích.
- Git.

Clone repository:

```cmd
git clone https://github.com/ThanhHieuLe2911/qr-bbth-tool.git
cd qr-bbth-tool
```

Tạo môi trường Python và cài thư viện:

```cmd
py -3.13 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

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
2. Với hồ sơ ô tô, chọn thêm QR Môn 3.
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

Với hồ sơ mô tô, bỏ tham số `--mon3`.

## Chạy kiểm thử

```cmd
.venv\Scripts\python.exe -m unittest discover -s tests -v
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
