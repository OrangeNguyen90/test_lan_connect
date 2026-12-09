# LAN Monitor Pro

Ứng dụng desktop tiếng Việt giám sát IPv4 LAN trên Windows 10/11, chạy cục bộ không cần dịch vụ đám mây.

## Chạy bản Windows

Mở `dist/LAN Monitor Pro/LAN Monitor Pro.exe`. Khi chuyển sang máy khác, sao chép **toàn bộ thư mục** `LAN Monitor Pro` (bao gồm `_internal`), không chỉ riêng file EXE. Không cần cài Python hoặc quyền quản trị.

## Chạy từ mã nguồn

Yêu cầu Python >=3.11:

```powershell
py -3.11 -m venv .venv
.venv/Scripts/python.exe -m pip install -e ".[dev]"
.venv/Scripts/python.exe -m lan_monitor.app
```

## Sử dụng

1. Chọn card mạng. Ứng dụng ưu tiên card có subnet chứa gateway tham chiếu.
2. Gateway mặc định **4.70.114.1**, DNS mặc định **4.70.255.202**; có thể sửa và lưu sau khi bắt đầu quét. Đây là thông tin tham chiếu, không thay đổi cấu hình Windows hay ép lưu lượng qua gateway/DNS đó.
3. Dải đề xuất `.2–.240` thuộc cùng khối địa chỉ /24 với máy hiện tại, được giới hạn trong subnet thật. Có thể nhập dải khác trong subnet, tối đa 1024 địa chỉ. Không quét chính máy, địa chỉ mạng hoặc broadcast. Có thể nhập gateway làm cả đầu và cuối dải để kiểm tra riêng nếu nằm trong subnet.
4. Chọn **Quét một lượt** hoặc **Bắt đầu giám sát**. Chu kỳ 10–3600 giây được tính sau khi một lượt hoàn tất; không chạy chồng lượt.
5. **Dừng** hủy công việc chờ, đợi các phép kiểm tra đang chạy kết thúc. Đóng cửa sổ cũng dừng an toàn.
6. Nhấp đúp thiết bị xem 100 quan sát gần nhất. **Xuất CSV** xuất danh sách thiết bị đã lưu, mở được bằng Excel.

## Kiểm tra và cảnh báo

- ICMP ping và kết nối TCP 445, tối đa 24 tác vụ đồng thời, có timeout, dùng địa chỉ nguồn của card đã chọn.
- `Online`: có phản hồi ICMP, TCP 445 mở hoặc từ chối kết nối.
- `Không phản hồi`: chưa có bằng chứng phản hồi; có thể do firewall, không nhất thiết máy tắt.
- `Lỗi kiểm tra`: không chạy được ping và TCP không chứng minh được máy có phản hồi.
- TCP 445 mở **không đồng nghĩa** đã xác minh giao thức SMB, tài khoản hoặc quyền truy cập chia sẻ. Không truy cập file/chia sẻ và không gửi thông tin đăng nhập.
- Thay đổi trạng thái được ghi vào nhật ký giao diện và phát âm báo hệ thống. Nhật ký giao diện giữ tối đa 300 dòng, không gửi email hay thông báo bên ngoài.
- SQLite WAL lưu thiết bị và quan sát; quan sát quá 30 ngày được xóa, danh sách thiết bị và lần cuối online được giữ. Thời gian trong bảng/CSV/lịch sử là UTC. Bảng gồm cả thiết bị của các subnet đã quét trước đó.
- Không tự quét khi khởi động. DNS ngoài subnet không được quét, ứng dụng không thực hiện chẩn đoán truy vấn DNS.

## Dữ liệu

Dữ liệu tại `%LOCALAPPDATA%/LANMonitor/LAN Monitor Pro/`: `monitor.db` và `settings.ini`. Đóng ứng dụng trước khi sao lưu cả thư mục dữ liệu. Không lưu dữ liệu bên cạnh EXE nên có thể chạy từ thư mục chỉ đọc.

## Kiểm thử và đóng gói

```powershell
.venv/Scripts/python.exe -m pytest -q
.venv/Scripts/python.exe -m PyInstaller --noconfirm --windowed --name "LAN Monitor Pro" --paths src launcher.py
```

Bản phân phối hiện là portable, không phải installer có ký số. Bộ kiểm thử bao gồm giới hạn subnet, hủy quét, phản hồi giả lập ICMP/TCP, lưu lịch sử, xuất CSV và luồng giao diện nền. Chỉ quét mạng được phép quản trị. Ứng dụng không thay đổi firewall, IP, gateway hoặc DNS của Windows.

Bảng kết quả gồm IP, tên PC (nhận diện NetBIOS khi thiết bị phản hồi và có bật), MAC (đọc từ ARP cache Windows nếu có), trạng thái và thời điểm. Tên/MAC không khả dụng sẽ hiển thị Chưa nhận diện; MAC có thể chưa xuất hiện cho tới khi thiết bị phản hồi trên LAN.

Thời gian trong bảng, lịch sử và CSV hiển thị theo múi giờ địa phương của PC; SQLite vẫn lưu timestamp UTC để bảo đảm nhất quán.
