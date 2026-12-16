<img src="custom_components/vietphuong_tuya_lock_monitor/brand/icon.png" width="96" alt="VietPhuong">

# VietPhuong Tuya Lock Monitor 0.1.0-alpha.7

Custom integration Home Assistant nhận sự kiện khóa từ Tuya Cloud Message Service. Bản alpha ưu tiên xác minh Push bằng công tắc. Tích hợp chỉ nhận dữ liệu qua WebSocket và gửi ACK cho broker. Không cần Local Key hay mở cổng inbound trên MikroTik. Cloud API chỉ đọc pin và có thể tắt độc lập.

## Cập nhật từ alpha.6

Chọn `v0.1.0-alpha.7` trong HACS (bật bản beta) hoặc chép đè thư mục tích hợp từ ZIP, bao gồm cả thư mục `brand/`. Khởi động lại Home Assistant và tải lại giao diện. Giữ nguyên tích hợp đã cấu hình và thư mục `.storage`.

Từ Home Assistant 2026.3, logo VietPhuong được tải trực tiếp từ thư mục tích hợp. Các phiên bản cũ hơn có thể vẫn hiện biểu tượng mặc định.

## Cài trên HAOS

1. Giải nén ZIP. Chép thư mục `custom_components/vietphuong_tuya_lock_monitor` vào thư mục cấu hình Home Assistant. Đường dẫn cuối phải là `/config/custom_components/vietphuong_tuya_lock_monitor/manifest.json`.
2. Khởi động lại Home Assistant. Vào **Cài đặt → Thiết bị & dịch vụ → Thêm tích hợp → VietPhuong Tuya Lock Monitor**.
3. Chọn vùng trùng Data Center của Cloud Project (Singapore dùng `mqe-sg.iotbing.com`) và kênh `event-test`. Nhập Access ID và Access Secret của dự án ngay trong Home Assistant. Điền Device ID công tắc thử. Có thể để trống Device ID khóa trong lần thử đầu.
4. Mở thiết bị của tích hợp và kiểm tra **Pulsar connected**. Khi thêm tích hợp, HA thử bắt tay broker với subscription mặc định trước khi lưu cấu hình. Chỉ số **Verified frames** xác nhận bước giải mã và xác thực tag AES-GCM của từng bản tin sau đó.

Để cài qua HACS, thêm [repo GitHub](https://github.com/phuongtrangpt/ha-tuya-lock-monitor) trong **HACS → Custom repositories → Integration**. Bật hiển thị bản beta để chọn pre-release alpha, cài và khởi động lại Home Assistant. Với bản đã cài thủ công, giữ nguyên cấu hình tích hợp khi chuyển sang quản lý qua HACS. Các bản đã phát hành và ZIP nằm trong [GitHub Releases](https://github.com/phuongtrangpt/ha-tuya-lock-monitor/releases).

## Đồng bộ pin

Khi có ít nhất một khóa, tích hợp đọc `residual_electricity` qua Cloud API ngay sau setup, bao gồm lần khởi động lại hoặc lưu cấu hình. Mục **Đồng bộ pin qua Cloud API** bật mặc định. Đổi **Chu kỳ đồng bộ pin (phút)** trong Options nếu cần. Mặc định 30 phút, phạm vi 5–1440 phút. Cấu hình chỉ có công tắc thử sẽ không polling.

Project Tuya cần quyền đọc **Get Device Status** cho thiết bị đã liên kết. Kiểm tra entity **Cloud status API** để biết lần gọi thành công hay thất bại và **Pulsar connected** để kiểm tra luồng sự kiện. Lỗi Cloud API không dừng Push. Có thể xem mã lỗi an toàn trong chẩn đoán hoặc thuộc tính `cloud_error` của **Battery report**.

Trong cấu hình khóa, chọn `percent` nếu Cloud/app xác nhận khóa báo trực tiếp 0–100, hoặc `scale_1` nếu model báo 0–1000 và cần chia 10. Mỗi mục khóa có thể thêm `"battery_mode": "percent"` để ghi đè lựa chọn chung. `raw` giữ cách hiển thị cũ. Khi chưa có số hợp lệ, HA hiện **Không rõ**. **Battery report** ghi nguồn và giờ cập nhật cuối. Thời điểm đọc Cloud là lúc HA lấy snapshot, vì API này không cho biết lúc khóa đo pin. Cảnh báo pin yếu vẫn là sự kiện riêng.

Khi khóa đã báo DP pin qua Push, snapshot Cloud thiếu timestamp chỉ dùng đối chiếu. Nếu giá trị khác, xem `cloud_battery_result: older_or_unordered`; số pin từ Push tiếp tục có ưu tiên. Khóa chỉ báo pin qua API vẫn đồng bộ định kỳ. Chỉ Push phát Event Entity, và thuộc tính `source` của sự kiện là `push`.

Xem [KIEM_THU.md](KIEM_THU.md) để đọc bảng so sánh, giới hạn và hướng đánh giá Local LAN. Khi cập nhật, giữ config entry và các khóa ngoài cùng trong JSON để giữ entity ID.

## Test công tắc trước

1. Trong dự án Tuya của anh, mở Message Service và kiểm tra AES-GCM. Giữ công tắc trong test devices và bật `statusReport` ở Test. Đóng phiên Web Message Test trước khi đo và giữ subscription mặc định hậu tố `-sub`.
2. Trong HA nhập Device ID của công tắc thử. Chờ **Pulsar connected** bật. Đóng phiên Web Message Test chỉ đóng consumer trên web. Giữ nguyên thiết lập test device và Test Channel.
3. Bật/tắt từng gang 5–10 lần, cách nhau khoảng hai giây. Kiểm tra **Verified frames**, **Switch test reports** và **Last switch test report** tăng hoặc đổi giờ. Công tắc có thể báo nhiều DP trong một frame. So sánh theo số DP công tắc thực nhận.
4. Xem **Switch cloud publish delay** (DP đến thời điểm Tuya publish) và **Switch publish to HA delay** (Tuya publish đến lúc HA nhận). Giá trị có thể trống nếu timestamp bất thường. Đồng bộ NTP trước khi đo. Kiểm tra `-sub` có một consumer và backlog giảm. Xem quota của Message Service trước khi để chạy dài.
5. Thử gián đoạn WAN ngắn hoặc dùng **Tải lại** trên trang tích hợp. WAN gián đoạn phải làm consumer tự kết nối lại sau backoff. Với thao tác tải lại, bộ đếm theo phiên khởi tạo lại. Tiếp tục bấm công tắc và xác minh số đếm. Để đo tải thật, ghi CPU/RAM của HA Core trước khi bật tích hợp, sau 5 phút idle và trong lúc bấm liên tiếp với các dịch vụ HA khác giữ cùng trạng thái.

Nếu **Pulsar connected** tắt, kiểm tra DNS và outbound TLS tới cổng `8285` của vùng đã chọn, region, kênh và quyền Message Service. Nếu kết nối bật nhưng **Rejected frames** tăng, tải **Chẩn đoán** và gửi thống kê cùng mã lỗi. Nếu **Verified frames** tăng mà **Switch test reports** đứng yên, kiểm tra Device ID, danh sách test devices và code `switch`, `switch_led`, `switch_1` đến `switch_3`. Diagnostic có số đếm, loại lỗi và thời gian xử lý trước ACK tính bằng ms. Secret nằm trong config entry, vì vậy giữ kín backup và thư mục `.storage`.

## Thêm khóa sau khi công tắc đạt

1. Kiểm tra app Tuya có nhận lịch sử mở và pin của khóa. Nếu dùng kênh Test, kiểm tra khóa đã nằm trong danh sách test devices.
2. Vào **Cấu hình** của tích hợp để sửa danh sách JSON. Mỗi khóa có một ID nội bộ ngoài cùng. Có thể tự đặt cho mục mới, ví dụ `cua_chinh`. Với khóa đã thêm, giữ nguyên ID nội bộ và đánh dấu **Xác nhận thay Device ID** khi thay `device_id`. Các entity ID giữ nguyên và giá trị cảm biến của thiết bị cũ sẽ được xóa trong runtime.

```json
{
  "cua_chinh": {
    "device_id": "DEVICE_ID_MOI",
    "name": "Cửa chính",
    "people": {"fingerprint:7": "Lan", "card:3": "Phương"}
  }
}
```

3. Thử cùng một vân tay vài lần, sau đó thử hai người khác nhau, chuông và mở từ trong nếu khóa có hỗ trợ. Đối chiếu với lịch sử app, timestamp và entity. Nếu gửi mẫu để hoàn thiện, dùng JSON đã giải mã và chỉ giữ DP/code, kiểu giá trị, ID người đã thay bằng ID mẫu và timestamp. Bỏ thông tin nhận dạng thiết bị thật, raw DP và thông tin xác thực.
4. Pin mặc định ở chế độ `raw`. Đối chiếu giá trị với app rồi chọn `percent` nếu DP đã là %, hoặc `scale_1` nếu dữ liệu cần chia 10. Chế độ đã chọn áp dụng cho mọi khóa trong entry đó.
5. Chỉ chuyển Production sau khi đã đối chiếu Push thực tế. Bỏ khóa khỏi danh sách test ở Tuya, đặt rule Production theo phạm vi thiết bị cần nhận rồi thêm entry Production riêng. Tắt entry Test nếu đã thử xong. Vì HA cấp entity riêng theo entry, kiểm tra lại các automation khi chuyển môi trường. Xóa khóa khỏi danh sách cấu hình có thể để lại entity cũ trong registry. Có thể xóa chúng ở giao diện HA sau khi xác nhận đã bỏ khóa.

## Entity và ví dụ automation

| Entity | Dữ liệu |
| --- | --- |
| Event Unlock / Doorbell / Alarm | Mở khóa, chuông, cảnh báo. Hai bản tin thực có ID riêng vẫn phát hai sự kiện với cùng người. |
| Sensor Battery report / Last unlock method / Last credential ID / Last person / Last unlock | Số pin đọc lại, lần mở gần nhất và ánh xạ ID người. |
| Sensor Last report received / Cloud publish delay / Publish to HA delay | Dữ liệu chẩn đoán theo khóa. |
| Binary sensor Pulsar connected / Reported online | Kết nối Cloud và online/offline do thiết bị báo. Offline hoặc online không biểu thị cửa vật lý đóng hay mở. |

Các ví dụ sau chỉ dùng sau khi DP tương ứng đã được kiểm tra trên khóa thật. Đổi entity ID và đối tượng nhận theo HA của anh. Event entity có thuộc tính `event_id` để phân biệt hai sự kiện tới cùng mili giây.

```yaml
- alias: "Cửa chính mở thì bật đèn"
  triggers:
    - trigger: state
      entity_id: event.cua_chinh_unlock
  conditions:
    - condition: template
      value_template: >-
        {{ trigger.to_state is not none
           and trigger.to_state.attributes.event_id is defined
           and (trigger.from_state is none or
                trigger.to_state.attributes.event_id != trigger.from_state.attributes.get('event_id')) }}
  actions:
    - action: light.turn_on
      target:
        entity_id: light.hanh_lang

- alias: "Loa chào người mở cửa"
  triggers:
    - trigger: state
      entity_id: event.cua_chinh_unlock
  conditions:
    - condition: template
      value_template: >-
        {{ trigger.to_state is not none
           and trigger.to_state.attributes.get('person_name') is not none }}
  actions:
    - action: tts.speak
      target:
        entity_id: tts.google_translate_vi_com
      data:
        media_player_entity_id: media_player.loa_nha_tam
        message: "Chào {{ trigger.to_state.attributes.person_name }}"

- alias: "Telegram báo pin khóa thấp"
  mode: single
  triggers:
    - trigger: numeric_state
      entity_id: sensor.cua_chinh_battery_report
      below: 20
  actions:
    - action: telegram_bot.send_message
      data:
        message: "Pin khóa cửa chính dưới 20%."
    - delay: "24:00:00"

- alias: "Telegram báo cạy khóa"
  triggers:
    - trigger: state
      entity_id: event.cua_chinh_alarm
  conditions:
    - condition: template
      value_template: >-
        {{ trigger.to_state is not none
           and trigger.to_state.attributes.get('event_type') == 'pry' }}
  actions:
    - action: telegram_bot.send_message
      data:
        message: "Khóa cửa chính vừa báo cảnh báo cạy khóa."
```

Mẫu Telegram pin báo khi giá trị vượt xuống dưới 20% và giới hạn gửi lại trong vòng 24 giờ trong phiên HA hiện tại. Mẫu dùng bot mặc định. Nếu HA có nhiều bot, dùng cấu hình Telegram của anh để chọn bot và chat nhận.

## Ánh xạ người mở khóa

Mở **Cài đặt → Thiết bị & dịch vụ → VietPhuong Tuya Lock Monitor → Cấu hình**. Trong JSON, tìm khóa đang dùng và thêm mục `"password:12": "Tên người dùng"` vào đối tượng `people` của khóa đó. Giữ nguyên các ánh xạ khác, khóa ngoài cùng, `device_id` và tên thiết bị. Lưu Options để tích hợp tự tải lại. Số 12 là ID credential, không nhập mã PIN vào đây.

Nếu bản tin có `person_name` dạng tên hợp lệ, tích hợp dùng tên đó trước. Nếu thiếu tên, tích hợp tìm đúng cặp phương thức và credential ID của đúng khóa. Khi chưa có ánh xạ, `person_name` là null. Các lần mở đã lưu giữ tên tại thời điểm ghi.

| `event_type` và `method` | `method_label` |
| --- | --- |
| `app` | Ứng dụng |
| `card` | Thẻ từ |
| `face` | Nhận diện khuôn mặt |
| `fingerprint` | Vân tay |
| `hand` | Bàn tay |
| `inside` | Mở từ bên trong |
| `key` | Chìa cơ |
| `password` | Mã PIN |
| `temporary` | Mật khẩu tạm thời |

## Xem sự kiện và lịch sử

Trong **Công cụ dành cho nhà phát triển → Trạng thái**, chọn entity Unlock hiện có, ví dụ `event.khoa_tuya_unlock`. Sau khi mở khóa, đối chiếu `method`, `credential_id`, `person_name` và `event_id`. `timestamp` giữ giờ xảy ra sự kiện ở UTC, còn `timestamp_local` hiển thị giờ theo cấu hình HA, ví dụ `+07:00` cho `Asia/Bangkok`.

Trong **Công cụ dành cho nhà phát triển → Hành động**, tài khoản quản trị có thể chạy:

```yaml
action: vietphuong_tuya_lock_monitor.get_unlock_history
data:
  limit: 20
```

Kết quả trả về theo từng khóa, mới nhận nhất trước. Tích hợp giữ tối đa 100 lần mở hợp lệ mỗi khóa từ khi cài alpha.6. Lịch sử lưu cục bộ vào kho riêng của integration, ghi theo lô khoảng 10 giây và lưu khi tải lại entry. Mất nguồn đột ngột có thể mất dữ liệu chưa ghi. Việc đọc hoặc phục hồi lịch sử không phát sự kiện Unlock. Khi thay Device ID của một slot, lịch sử thiết bị cũ không được gán cho thiết bị mới.

Event ID nguồn hợp lệ, nếu có, được băm thành ID của integration. Với dữ liệu đã thấy ở Tuya, khóa chống trùng vẫn lấy từ `dataId` hoặc ID broker, thiết bị, vị trí DP và mã DP. Hai sự kiện có ID khác nhau vẫn được lưu khi trùng thời điểm. Các ID trong lịch sử tiếp tục chống trùng sau khi ra khỏi bộ nhớ đệm 2.048 ID gần nhất. Lịch sử chỉ giữ dữ liệu đã chuẩn hóa, không giữ payload thô hay thông tin xác thực.

## Nâng cấp từ alpha.5 và rollback

1. Sao lưu Home Assistant và giữ lại ZIP alpha.5 đã dùng. Dùng ZIP alpha.7 thay thư mục `/config/custom_components/vietphuong_tuya_lock_monitor`, rồi khởi động lại HA. Giữ config entry và toàn bộ `.storage`. Nếu cài bằng HACS, chọn bản pre-release tương ứng rồi khởi động lại.
2. Kiểm tra **Pulsar connected**, **Verified frames**, pin và entity Unlock cũ. Thêm ánh xạ trong Options nếu còn thiếu, mở khóa bằng credential đã biết và kiểm tra cả event lẫn kết quả đọc lịch sử. Khởi động lại để kiểm tra lịch sử được giữ và không phát Unlock cũ.
3. Khi rollback, thay thư mục integration bằng bản alpha.5 và khởi động lại. Config entry và định dạng dữ liệu cũ tương thích. Sao lưu trước khi rollback nếu cần giữ lịch sử alpha.6 vì alpha.5 có thể ghi lại kho dữ liệu theo định dạng cũ.

Các nguồn giao thức được ghi trong `KIEM_THU.md`. Toàn bộ dependency runtime lấy từ HA Core. ZIP kèm mã nguồn và bài kiểm thử.
