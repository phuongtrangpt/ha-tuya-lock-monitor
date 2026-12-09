# Báo cáo kiểm thử 0.1.0-alpha.1

Ngày 09/12/2026. Mục tiêu bản alpha là cài thử vào HAOS để xác minh Push nhận từ công tắc trước, rồi đối chiếu DP của khóa sau khi khóa báo lại trên app Tuya.

## Mã nguồn bàn giao

| Thành phần | Nội dung |
| --- | --- |
| `protocol.py`, `transport.py` | WebSocket TLS, xác thực handshake, chữ ký bản tin, AES-GCM v2, ACK, heartbeat, timeout và reconnect với backoff có jitter. |
| `model.py`, `coordinator.py` | Allowlist theo Device ID, kênh công tắc riêng, lọc DP, bộ đếm, checkpoint 2.048 khóa băm và trạng thái gần nhất qua HA Store. |
| `config_flow.py`, bản dịch vi/en | Cài đặt từ HA, xác minh bắt tay trước khi lưu, cấu hình nhiều khóa và ánh xạ ID người. Xác nhận thay Device ID với ID nội bộ giữ nguyên. |
| `event.py`, `sensor.py`, `binary_sensor.py`, `diagnostics.py` | Sự kiện mở/chuông/cảnh báo, sensor và chẩn đoán đã ẩn danh. |
| `tests/`, `scripts/package.py`, `.github/workflows/ci.yml` | Fixture, kiểm thử cục bộ, đo hiệu năng, luồng CI và cách dựng ZIP. |

Tích hợp gửi duy nhất ACK ở lớp ứng dụng. Frame lỗi định dạng, sai chữ ký hoặc sai tag được đếm và loại bỏ. Nếu frame có `messageId` hợp lệ thì gửi ACK để tránh redelivery lặp vô hạn. Frame thiếu ID ACK không thể xác nhận. Sự kiện lấy thời điểm từ DP đã xác thực, bỏ sự kiện cũ hơn ngưỡng mặc định 60 giây hoặc được tạo trước khi entry khởi tạo. Cảm biến pin và lần mở gần nhất có thể nhận giá trị từ backlog nếu timestamp mới hơn mốc đã lưu. HA ghi checkpoint theo đợt để giảm I/O, nên sự cố tắt đột ngột có thể mất vài trạng thái mới nhất. Chặn sự kiện trước thời điểm khởi tạo giúp ngăn phát lại sau restart khi đồng hồ đồng bộ. Bộ nhớ chống trùng được giới hạn. Quá 2.048 mục trong khoảng thời gian hợp lệ có thể đẩy các ID cũ khỏi cache.

## Đối chiếu giao thức và dependency

- SDK Python Tuya Pulsar `3148d00234c4ef47b26bb43aaf7a0d4e0ee86e61` xác định khóa từ ký tự 8–23 của Access Secret, nonce 12 byte ở đầu, tag 16 byte ở cuối, AAD rỗng. SDK mẫu dùng Pulsar native. Bản alpha dùng định dạng này qua WebSocket.
- Tuya Connector Python `82487205a2c5fb8b33eb2515c7395e8ab8b148e3` (MIT) mô tả URL WebSocket cổng 8285, header xác thực, topic, subscription mặc định và ACK JSON. Alpha triển khai bằng `aiohttp` bất đồng bộ thay cho lớp SDK dùng thread và AES-ECB. TLS xác minh chứng chỉ theo mặc định của Home Assistant.
- Chữ ký payload dùng các trường có giá trị được sắp theo tên, nối theo quy tắc Tuya, thêm Access Secret rồi so khớp MD5. AES-GCM kiểm tra tag độc lập. Alpha yêu cầu `em=aes_gcm`, `encryptVersion=v2` và `pv=2.0`.
- Chạy với dependency đi kèm Home Assistant Core. Trong bài test x86_64 với HA 2025.12.0, `aiohttp==3.13.2`, `cryptography==46.0.2` và `voluptuous==0.15.2`. `pycares==4.11.0` là pin của môi trường kiểm thử để tương thích aiodns của Core cũ, không cài thêm trên HAOS.

Nguồn đối chiếu

- [Tài liệu chữ ký và giải mã của Tuya](https://developer.tuya.com/en/docs/iot/sign?id=Kavqdhsoc03yr)
- [SDK Python Tuya Pulsar, mã giải mã ở phiên bản đã đọc](https://github.com/tuya/tuya-pulsar-sdk-python/blob/3148d00234c4ef47b26bb43aaf7a0d4e0ee86e61/message_util.py)
- [Tuya Connector Python, WebSocket consumer ở phiên bản đã đọc](https://github.com/tuya/tuya-connector-python/blob/82487205a2c5fb8b33eb2515c7395e8ab8b148e3/tuya_connector/openpulsar.py)
- [Topic và Subscription của Tuya](https://developer.tuya.com/en/docs/iot/pulsar-topic-and-subscription?id=Keaq05ltvuczz)

## Kết quả

| Hạng mục | Kết quả |
| --- | --- |
| Test giao thức và model | 13/13 bài offline. Vector AES-GCM switch tạo bằng Node/OpenSSL, mẫu cấu trúc switch từ tài liệu dự án với ID đã thay thế, khóa hoàn toàn giả lập. Kiểm tra tag/chữ ký sai, payload lỗi, auth HTTP 403, ACK và reconnect qua WebSocket loopback. |
| Event và trạng thái | Mẫu giả lập kiểm tra hai lần mở cùng ID, nhiều DP/một frame, nhiều khóa, dedupe/restart/backlog, pin, online/offline báo rõ ràng, bỏ raw và yêu cầu mở từ xa. |
| HA Core | Smoke test thực thi config flow, tạo entity, hai sự kiện từ cùng ID người, đổi cách đọc pin qua options, lưu/khôi phục qua reload, xác nhận migration Device ID và unload. Broker trong smoke test được mô phỏng, WebSocket được thử riêng bằng loopback. |
| Hiệu năng cục bộ | 10.000 frame switch mô phỏng trên Linux x86_64, Python 3.13.18. Decode, xác thực tag AES-GCM và xử lý allowlist có median 19,2 µs, p95 50,9 µs, tổng CPU 0,491 giây và đỉnh cấp phát Python khoảng 480 KiB trong lượt đo riêng. Cache dừng ở 2.048 mục. |
| HAOS và Tuya Cloud thật | Chưa xác minh. Môi trường build không truy cập HAOS hoặc có credential của dự án. Thử kết nối TCP/TLS đến broker từ môi trường build dừng ở bước phân giải DNS. |
| DP khóa thật | Chưa có. Chờ khóa xuất hiện lại trong lịch sử app, rồi xác minh lặp vân tay, cách biểu diễn pin, mở từ trong, alarm và chuông. |

Benchmark chỉ đo decode và model, không bao gồm TCP, HA entity/recorder, độ trễ thiết bị hay mức RAM tổng tiến trình. Cách đo lại là `PYTHONPATH=. python tests/benchmark.py`. Chỉ số 234 ms trung bình của sáu mẫu trong tài liệu dự án là thời gian DP đến lúc Tuya publish, tách biệt với hai bài đo trên.

Các điểm cần xác nhận trên mini PC gồm handshake thật và subscription `-sub`, ACK/backlog và reconnect khi mất WAN, CPU/RAM khi idle và nhận Push, quota, timestamp, DP và độ trễ thao tác đến automation. Hai DP nhật ký raw 57 và 70 bị bỏ qua. Mapping sự kiện khóa vật lý để lại cho tới khi có dữ liệu thực tế.
