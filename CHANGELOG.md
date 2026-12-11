# Thay đổi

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
