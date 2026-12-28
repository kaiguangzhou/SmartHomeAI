# Dữ liệu thời tiết TP.HCM năm 2024 và 2025

**Dữ liệu từ [Open-Meteo](https://open-meteo.com/)**, theo giấy phép [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Ứng dụng sử dụng [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) để lấy lịch sử, với chế độ chọn mô hình mặc định. Dữ liệu ngoài trời là ước tính trên lưới khí tượng, có thể khác nhiệt độ và độ ẩm tại từng nhà hay trạm đo.

## Bản dữ liệu kèm ứng dụng

Ngày tải là 15/12/2026. [Mở lại truy vấn gốc](https://archive-api.open-meteo.com/v1/archive?latitude=10.8231&longitude=106.6297&start_date=2024-01-01&end_date=2025-12-31&hourly=temperature_2m,relative_humidity_2m,pressure_msl,wind_speed_10m,rain,cloud_cover&timezone=UTC). Ứng dụng yêu cầu tọa độ 10,8231° Bắc và 106,6297° Đông. API trả về tâm ô lưới 10,790861° Bắc và 106,6313° Đông, cao độ 6 m.

Hai tệp `hcm.csv` và `weather.sqlite3` có cùng **17.544 giờ liên tục**, từ 00:00 ngày 01/01/2024 đến 23:00 ngày 31/12/2025 theo UTC, gồm cả ngày 29/02/2024. Ở Việt Nam, các mốc này tương ứng 07:00 ngày 01/01/2024 và 06:00 ngày 01/01/2026. Không có giờ trùng, giờ thiếu hay ô trống trong sáu biến. Bản đóng gói không chứa bản tin dự báo.

| Cột trong tệp | Trường Open-Meteo | Đại lượng | Nhỏ nhất | Lớn nhất |
| --- | --- | --- | ---: | ---: |
| Temperature | temperature_2m | Nhiệt độ ở độ cao 2 m (°C) | 19,5 | 39,2 |
| Humidity | relative_humidity_2m | Độ ẩm tương đối ở độ cao 2 m (%) | 23 | 100 |
| Pressure | pressure_msl | Áp suất quy về mực nước biển (hPa) | 1.000,2 | 1.019,1 |
| WindSpeed | wind_speed_10m | Tốc độ gió ở độ cao 10 m (km/h) | 0 | 30,1 |
| Rain | rain | Lượng mưa lỏng trong giờ vừa qua (mm) | 0 | 20,1 |
| CloudCover | cloud_cover | Tỷ lệ mây che phủ (%) | 0 | 100 |

Khi chuyển từ JSON sang CSV, nhóm đổi tên cột và ghi `Timestamp` theo ISO 8601 kèm múi giờ UTC. Nhóm giữ nguyên các giá trị số do API trả về, không nội suy hay tạo thêm số đo. Open-Meteo có thể điều chỉnh dữ liệu lịch sử sau thời điểm tải. Khi đối chiếu mô hình đi kèm, hãy dùng đúng tệp CSV gốc.

SHA-256 của `hcm.csv` là `f30c3e1f07f6c8586a12d97dae9fae139d3b3059a5c2efe47ac73f1bbf809418`.

## Cập nhật và sử dụng

- **Thu thập lịch sử** dùng ngày bắt đầu và ngày kết thúc theo UTC, gồm cả hai ngày. Nếu ngày kết thúc là hôm nay, chỉ các giờ đã qua tính đến lúc bắt đầu thu thập được lưu. Dữ liệu có thể xuất hiện muộn tuỳ mô hình của nhà cung cấp. Mỗi đợt truy vấn tối đa 90 ngày. Khi huỷ hoặc gặp lỗi kết nối, toàn bộ đợt thu thập giữ nguyên cơ sở dữ liệu cũ.
- **Cập nhật thời tiết** dùng [Forecast API](https://open-meteo.com/en/docs). Bản tin hiện tại có bước 15 phút. Với chuỗi giờ, ứng dụng yêu cầu thêm 96 giờ trước và hiển thị tối đa 48 giờ sau. Chỉ các mốc tròn giờ không muộn hơn cả thời gian máy và mốc hiện tại do API cung cấp được cập nhật vào bảng `weather`. Các giá trị này là ước tính từ mô hình dự báo tại những mốc đã qua. Cột `source` phân biệt chúng với nguồn lưu trữ dài hạn. Khi có cùng mốc thời gian, dữ liệu thu thập từ Archive có thể thay thế ước tính từ Forecast.
- **Dự báo của API** nằm trong `weather_cache` cùng bản tin hiện tại và thời điểm truy vấn. Các mốc tương lai không được đưa vào dữ liệu huấn luyện. Bản tin đã lưu có thể cũ nếu mất kết nối. Kiểm tra `current.Timestamp` để biết thời điểm dữ liệu và `updated` để biết lúc máy nhận phản hồi. Lượng mưa của Forecast cộng `rain` và `showers` theo bước thời gian từng bản tin. Xác suất có giáng thủy (`precipitation_probability`) được hiển thị theo phần trăm.
- **Sau lần cập nhật đầu tiên**, có thể có khoảng trống giữa hai năm mẫu và chuỗi giờ gần nhất. Hãy dùng chức năng thu thập lịch sử nếu cần bổ sung khoảng này. Ứng dụng giữ nguyên khoảng trống cho đến khi có dữ liệu hợp lệ.
- **Tệp CSV nhập** dùng UTF-8, dấu phẩy phân cách cột và dấu chấm thập phân. Ba cột bắt buộc là `Timestamp`, `Temperature` và `Humidity`. Ví dụ `2024-01-01T07:00:00+07:00` tương đương `2024-01-01T00:00:00Z`. Nếu bỏ múi giờ, ứng dụng hiểu là UTC. Dùng một địa điểm cho mỗi tệp và chọn đúng tọa độ trước khi nhập.
- **Kiểm tra chất lượng** loại các giờ tương lai, mốc không tròn giờ, nhiệt độ ngoài khoảng −100 đến 80 °C, độ ẩm ngoài 0–100% hoặc thiếu một trong ba trường bắt buộc. Các trường tuỳ chọn không hợp lệ để trống. Với nhiều dòng hợp lệ cho một giờ, ứng dụng giữ dòng đầu tiên. `rows` đếm giờ mới ghi, `duplicates` đếm giờ trùng trong đầu vào hoặc trùng với dữ liệu đã có tại cùng tọa độ. `missing` cộng số dòng lỗi với số giờ vắng mặt trong khoảng được yêu cầu hoặc khoảng thời gian của CSV. Giá trị trống ở bốn cột tuỳ chọn không làm tăng chỉ số này.

Xem [hướng dẫn ghi nguồn](https://open-meteo.com/en/licence) và [điều khoản sử dụng API](https://open-meteo.com/en/terms). Các địa chỉ API miễn phí trong mã nguồn phục vụ mục đích phi thương mại.
