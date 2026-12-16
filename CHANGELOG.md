# Thay đổi

## 0.1.0-alpha.7

- Thêm biểu tượng và logo VietPhuong cho Home Assistant 2026.3 trở lên. Gói ZIP có cả ảnh thường và ảnh độ phân giải cao.
- Giữ nguyên mã xử lý sự kiện, cấu hình, ánh xạ người dùng và lịch sử của alpha.6.

## 0.1.0-alpha.6

- Kế thừa nguồn alpha.5 đang chạy. Giữ domain, config entry, entity ID, battery polling và Tuya Pulsar/AES-GCM/ACK.
- Dùng tên hợp lệ từ payload hoặc ánh xạ theo khóa, phương thức và credential ID trong Options. Cần khai báo ánh xạ trên HA cho tên chỉ có trong app Tuya.
- Giữ chín phương thức mở khóa, thêm nhãn tiếng Việt và giờ theo múi giờ HA bên cạnh giờ UTC.
- Lưu 100 lần mở mỗi khóa qua khởi động lại, đọc bằng hành động dành cho quản trị viên. Chống lặp theo ID và giữ bộ lọc sự kiện cũ từ alpha.5.
- Lịch sử bắt đầu từ lúc nâng cấp. Mất điện đột ngột có thể mất các bản ghi chưa ghi xuống đĩa. Cần xác nhận với khóa và broker Tuya thật sau khi cài.

## 0.1.0-alpha.5

- Đọc pin qua Tuya Cloud API khi khởi động và định kỳ, mặc định 30 phút. Có công tắc tùy chọn và cấu hình chu kỳ.
- Giữ Push làm nguồn sự kiện. Snapshot không timestamp không ghi đè pin đã nhận qua Push.
- Thêm nguồn và thời điểm cập nhật pin, tùy chọn scale theo từng khóa, và chẩn đoán Cloud API riêng.

## 0.1.0-alpha.4

- Sửa lỗi hiển thị hướng dẫn nhập JSON trong màn hình tùy chọn.

## 0.1.0-alpha.3

- Xác thực payload bằng tag AES-GCM như SDK Pulsar Python của Tuya. Sửa lỗi bản tin Cloud bị loại ở lớp chữ ký MD5 trước bước giải mã.

## 0.1.0-alpha.2

- Thêm vùng Singapore (`mqe-sg.iotbing.com`) cho Tuya Cloud Message Service.

## 0.1.0-alpha.1

- Nhận Push AES-GCM qua WebSocket Tuya với kênh Test và Production.
- Chẩn đoán riêng cho công tắc ở kênh Test, allowlist nhiều khóa và cấu hình đổi Device ID.
- Event mở khóa, chuông và cảnh báo. Sensor pin, lần mở gần nhất, kết nối và độ trễ.
- Giới hạn frame và cache chống trùng, nhớ dữ liệu cảm biến, lọc sự kiện tồn đọng.
- Bản cài ZIP thử nghiệm cho Home Assistant. Đối chiếu thiết bị thật theo README.
