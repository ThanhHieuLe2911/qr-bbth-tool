# QR BBTH Tool

Ứng dụng Windows chạy ngoại tuyến để tạo trang mã QR thanh toán cho từng học viên thi mô tô hoặc ô tô. Có thể ghép kèm Biên bản tổng hợp hoặc xuất riêng các trang QR.

## Quy tắc nghiệp vụ

- Khóa đối chiếu ưu tiên: số CCCD/định danh đã chuẩn hóa.
- CCCD bị Excel làm mất số `0` đầu được bổ sung đủ 12 chữ số để đối chiếu.
- Định danh chữ-số như `EN 0744005` được hỗ trợ.
- Nếu CCCD hoặc họ tên khác nhau, Tool kiểm tra bổ sung ngày sinh và hạng thi.
- Trường hợp CMND cũ/CCCD mới có thể được ghép khi họ tên, ngày sinh và hạng thi trùng khớp.
- Nếu cả CCCD và họ tên khác nhau, ngày sinh và hạng thi phải xác định duy nhất một học viên; nếu có nhiều người phù hợp thì Tool chặn xuất.
- Các trường hợp ghép dự phòng hợp lệ được hiển thị dưới dạng cảnh báo để người dùng kiểm tra.
- Hồ sơ mô tô hỗ trợ QR Môn 2 và QR cấp GPLX.
- Hồ sơ ô tô hỗ trợ thêm QR Môn 3 (đường trường), tối đa 3 QR cho một học viên.
- File Môn 3 là tùy chọn; không chọn file này khi xử lý hồ sơ mô tô.
- Với hồ sơ ô tô, Tool tự nhận diện phí Đường trường từ file Môn 3 theo từng hạng GPLX; không hard-code mức tiền.
- QR trong file Môn 2 có số tiền bằng phí Đường trường vừa nhận diện sẽ được hiển thị là Đường trường; các mức khác được hiển thị là Hình.
- Nếu không đủ dữ liệu để phân biệt Hình/Đường trường hoặc một học viên có hai QR cùng nội dung, Tool sẽ chặn xuất.
- Có 3 QR: Môn 2, Môn 3 và GPLX được xếp thành ba hàng so le phải - trái - phải.
- Có 2 QR: các QR được xếp so le phải - trái, theo thứ tự Môn 2, Môn 3, GPLX.
- Có 1 QR: QR được đặt giữa trang.
- Khi có BBTH, mỗi trang BBTH luôn có đúng một trang mặt sau để không lệch khi in hai mặt.
- Khi không có BBTH, Tool hợp nhất học viên từ các file Excel và xuất mỗi học viên một trang QR A4.
- Tool sử dụng nguyên ảnh QR trong Excel, không tạo lại QR.
- Trang QR hiển thị tên cơ sở `Trung tâm GDNN Lái xe An Cư`, họ tên, ngày sinh và số CCCD.

## Định dạng đầu vào

1. Biên bản tổng hợp: `.pdf`, tùy chọn; nếu sử dụng thì mỗi học viên một trang và phải có lớp văn bản.
2. QR Môn 2: `.xlsx` với các cột `Họ tên thí sinh`, `Ngày sinh`, `Số căn cước`, `Hạng GPLX`, `Số tiền`, `Mã QR`.
3. QR Môn 3: `.xlsx` có cấu trúc tương tự, chỉ cần chọn khi xử lý hồ sơ ô tô.
4. QR cấp GPLX: `.xlsx` có cấu trúc tương tự.

Ảnh QR phải được neo tại cùng dòng dữ liệu trong cột `Mã QR`. Tool không hỗ trợ PDF scan không có lớp văn bản vì OCR có nguy cơ ghép nhầm học viên.

## Cài đặt tại máy hiện tại

Giải nén dự án vào:

```text
D:\ThucTapDoanhNghiep\Tools\QR_BBTH_Tool
```

Mở CMD:

```cmd
cd /d D:\ThucTapDoanhNghiep\Tools\QR_BBTH_Tool
py -3.13 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Máy của bạn đã có `.venv` và các thư viện, nên sau khi giải nén chỉ cần bảo đảm mã nguồn nằm cùng cấp với thư mục `.venv`.

## Chạy trong VS Code

1. Mở VS Code.
2. Chọn **File > Open Folder**.
3. Mở `D:\ThucTapDoanhNghiep\Tools\QR_BBTH_Tool`.
4. Nếu VS Code hỏi Python interpreter, chọn:

```text
D:\ThucTapDoanhNghiep\Tools\QR_BBTH_Tool\.venv\Scripts\python.exe
```

5. Chạy `main.py`, hoặc nhấp đúp `run_tool.bat`.

## Cách sử dụng

1. Chọn QR Môn 2 và QR GPLX. Với hồ sơ ô tô, chọn thêm QR Môn 3 để Tool nhận diện mức phí Đường trường.
2. Nếu muốn tạo file in hai mặt, chọn thêm Biên bản tổng hợp. Nếu bỏ trống, Tool chỉ xuất các trang QR.
3. Bấm **Kiểm tra dữ liệu**.
4. Kiểm tra tổng số học viên, số người có 3 QR, 2 QR, 1 QR, 0 QR và danh sách lỗi.
5. Tool chỉ cho phép xuất khi không có lỗi nghiêm trọng.
6. Chọn nơi lưu và bấm **Xuất PDF**.
7. Khi có BBTH, in A4 hai mặt và **lật theo cạnh dài**. Khi không có BBTH, mỗi trang PDF là trang QR của một học viên.

## Chạy kiểm thử

```cmd
.venv\Scripts\activate
python -m unittest discover -s tests -v
```

## Đóng gói `.exe`

Nhấp đúp `build_windows.bat`, hoặc chạy:

```cmd
build_windows.bat
```

File sau khi đóng gói:

```text
dist\QR_BBTH_Tool.exe
```

Máy chạy file `.exe` không cần cài Python. Bản `--onefile` có thể khởi động chậm hơn vài giây ở lần mở đầu tiên.

## Kiểm soát an toàn dữ liệu

- Mọi xử lý diễn ra trên máy, không gửi CCCD hoặc QR lên Internet.
- Tool không sửa các file đầu vào.
- Nếu file nguồn thay đổi sau bước kiểm tra, Tool yêu cầu kiểm tra lại trước khi xuất.
- Định danh trùng, ảnh QR thiếu/thừa, ngày sinh hoặc hạng thi không khớp, kết quả ghép mơ hồ, mức phí không phân loại được, khoản thu bị trùng hay QR không xác định được học viên đều chặn xuất.
