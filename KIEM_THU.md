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

## Bản thử nghiệm 0.1.0-alpha.5

Đối chiếu [crestall/ha-tuya-lock-monitor](https://github.com/crestall/ha-tuya-lock-monitor/tree/bd32232292ee258f466f0b1b16b2915f9f26469c) ở commit `bd322322`, giấy phép MIT. Bản này tham khảo cách lấy pin và triển khai độc lập dựa trên [ký request Tuya](https://developer.tuya.com/en/docs/iot/new-singnature?id=Kbw0q34cs2e5g) và [cấp token](https://developer.tuya.com/en/docs/cloud/6c1636a9bd?id=Ka7kjumkoa53v). Không chép mã của crestall.

| Hạng mục | Crestall | VietPhuong alpha.5 |
|---|---|---|
| Mở cửa, lặp cùng thông tin xác thực | Dựa trên snapshot và đổi giá trị. Hai lần liên tiếp cùng giá trị có thể không phân biệt được. Một số cảm biến được reset về 0 sau 1 giây. | Giữ Pulsar, Event Entity, ID bản tin/DP chống trùng, kiểm timestamp. Hai bản tin khác ID vẫn được phát. |
| Pin | Bản đồ LAN có DP 12. Pin đọc từ status code residual_electricity. Cloud polling 60 giây. | Cùng status code, snapshot mặc định 30 phút, đọc ngay khi setup, cache lần cuối, Push cập nhật tức thời. Scale tùy theo từng khóa. |
| Cloud API và metadata | Lấy token, status và device info. Hybrid có refresh metadata và Local Key. Một số nhánh mở nhiều HTTP session và ghi raw token/metadata ở debug. | Một HTTP session của HA, token có hạn và thử lại khi hết hạn. Chỉ GET token/status, giới hạn thời gian/kích thước phản hồi, lưu mã lỗi an toàn. Device info và lịch sử chưa thêm. |
| Local, Hybrid | TinyTuya, quét UDP trong LAN, chọn IP/key/protocol 3.3/3.4/3.5. Coordinator thực tế gọi status trực tiếp trong vòng lặp nhanh, có executor, timeout 0,3 s và retry thấp. Cloud fallback lọc các DP event chỉ tin cậy từ LAN. | Hybrid Push + Cloud đọc pin. LAN chưa bật. Các tác vụ độc lập và Cloud snapshot không phát Event Entity. |
| Người dùng, nhiều khóa | Cấu hình theo thiết bị, ánh xạ số thành tên theo loại credential. | Giữ nhiều khóa theo entry và ánh xạ method:credential. Số chỉ có ý nghĩa ID khi DP/model xác nhận. |
| Chuông, alarm, cưỡng ép | Có binary sensor cho chuông, alarm và hijack. Bản đồ DP phụ thuộc mẫu khóa thử. | Giữ Doorbell/Alarm Event Entity và các tên alarm đã hỗ trợ. Chưa thêm định nghĩa cưỡng ép riêng khi chưa có mẫu Push thật. |
| Trạng thái và liên lạc | Giữ dữ liệu khi thiết bị không tới được. Cache metadata có thể cũ. normal_open_switch biểu thị chế độ đi qua. | Tách Pulsar, REST và online do khóa báo. Hiển thị mốc nhận và mốc đọc pin. Không suy ra trạng thái chốt từ chế độ đi qua. |
| Phát hành | HACS. | Giữ cấu trúc HACS, domain, unique ID và kho trạng thái. ZIP cài thử riêng. |

### LAN và hướng Hybrid

Mã tham khảo mô tả cổng TCP 6668. Vòng lặp thực gọi TinyTuya status() để vừa kết nối vừa đọc, thay cho kết nối TCP thăm dò rồi mở phiên khác. Khi online nó ngủ 0,2 s sau mỗi lần thành công, khi offline ngủ 0,8 s sau mỗi lần thất bại. Với Local Only, lần refresh đầu có thể thất bại nếu cờ reachable chưa được vòng lặp xác nhận và chưa có dữ liệu. Nhận định khóa chỉ chấp nhận một phiên mỗi lần thức dậy là quan sát theo thiết bị tham khảo, chưa xác minh cho khóa của anh. Quét LAN cũng có thể bỏ qua khóa đang ngủ.

Nếu thử LAN sau này, nên thử một lượt status() khi thiết bị vừa hoạt động, từ cùng mạng hoặc VLAN có tuyến phù hợp. Kiểm tra IP, Local Key và phiên bản đã biết, đo số lần kết nối và ảnh hưởng pin trên thiết bị thật. Chỉ cân nhắc tích hợp LAN theo từng khóa khi có kết quả. Không thêm TinyTuya, quét mạng, lưu Local Key hay chạy tác vụ LAN trong alpha.5.

Push là nguồn sự kiện duy nhất. REST lấy snapshot pin riêng, chỉ cập nhật entity pin và chẩn đoán. API status không có timestamp cho phép xếp thứ tự với Push. Do đó giữ số pin từ Push nếu hai nguồn bất đồng, và hiển thị sự bất đồng. Giữ nguyên entity cũ để không phá automation và chỉ thêm một entity chẩn đoán khả năng gọi REST khi nguồn đó được bật. Các entity cũ có thể còn trạng thái Unknown trên model không hỗ trợ. Metadata, lịch sử và LAN sẽ cần xác minh riêng trước khi tham gia Hybrid.

### Xác minh alpha.5

- Kiểm thử offline bằng Python gồm luồng Push cũ, pin hợp lệ/không hợp lệ, scale, giữ dữ liệu qua restore, ưu tiên Push, ký HTTP, token cache và thử lại sau token lỗi. HTTP chạy qua loopback, dữ liệu giả lập.
- Smoke trên Home Assistant Core 2025.12.0 dùng Push và Cloud mô phỏng, kiểm tra khởi tạo pin, hai lần mở, reload, giữ entity và hủy tác vụ.
- Chưa xác minh OpenAPI của project thật, phần trăm theo model, LAN hoặc độ ổn định 24/7. Push hoạt động trên HAOS thật là kết quả do người dùng ghi nhận trước nâng cấp, không phải phép thử trực tiếp của alpha.5.

## Kiểm kê nguồn alpha.5

Manifest ZIP xác nhận phiên bản `0.1.0-alpha.5`. So với `main` ở `f92e1b0`, ZIP bổ sung
`cloud.py`, `tests/test_cloud.py` và sửa cấu hình, lưu trạng thái, cảm biến, bản dịch,
kiểm thử HA cùng tài liệu phục vụ đồng bộ pin. Giữ `.gitignore` từ repository.

| Tệp | Trách nhiệm |
| --- | --- |
| `__init__.py`, `const.py`, `manifest.json` | Vòng đời entry, domain, region, topic và metadata tích hợp |
| `config_flow.py`, `strings.json`, `translations/{en,vi}.json` | Thiết lập, Options, mapping thiết bị và people |
| `transport.py`, `protocol.py` | WebSocket/Pulsar, xác thực AES-GCM, ACK và reconnect |
| `cloud.py` | Chỉ đọc trạng thái pin, lấy token và xử lý lỗi |
| `model.py`, `coordinator.py` | Chuẩn hóa DP, lọc replay, dispatch và HA Store v1 |
| `entity.py`, `event.py`, `sensor.py`, `binary_sensor.py` | Định danh và các entity Unlock, Doorbell, Alarm, pin, kết nối và chẩn đoán |
| `diagnostics.py` | Xuất bộ đếm và nhóm lỗi, giới hạn metadata |
| `tests/{test_monitor,test_cloud,ha_smoke,benchmark}.py`, `tests/fixtures/*.json` | Fixture, kiểm thử protocol/model/Cloud/HA và benchmark |
| `.github/workflows/ci.yml`, `scripts/package.py`, `pyproject.toml`, `hacs.json` | CI, gói cài, lint và HACS |
| `README.md`, `CHANGELOG.md`, `KIEM_THU.md`, `LICENSE` | Tài liệu và giấy phép |

Alpha.6 thêm `history.py`, `services.yaml` và `tests/test_history.py`. Store tiếp tục dùng
version 1, với trường `history` tùy chọn. Nguồn alpha.5 không có trường này nên lịch sử
ban đầu rỗng.

### Kiểm thử alpha.6

- Chạy 21 kiểm thử và smoke test với HA Core 2026.12.1 / Python 3.14.10 và HA Core 2025.12.0 / Python 3.13.11.
- Broker WebSocket và Cloud API trong bộ kiểm thử chạy cục bộ. Smoke test dùng HA Core thật với transport và Cloud giả lập. Đã kiểm tra reload, giữ entity ID, phục hồi lịch sử từ Store, giữ UTC và hiển thị UTC+7.
- Cần chạy thử trên HAOS và khóa thật để xác nhận Cloud Push, ACK và ánh xạ trong cấu hình thực tế.
