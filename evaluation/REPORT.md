# Dự báo nhiệt độ và độ ẩm ngoài trời sau 1 giờ

Trên **2.628 mốc kiểm thử**, sai số tuyệt đối trung bình của LSTM là **0,37 °C** và **2,10 điểm phần trăm độ ẩm**. Mỗi dự báo dựa trên 24 giờ đã biết gần nhất.

Bộ dữ liệu TP.HCM kèm ứng dụng gồm 17.544 dòng theo giờ từ [Open-Meteo](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Tệp `data/SOURCE.md` ghi nguồn và cách thu thập. Giá trị thực tế trong báo cáo là dữ liệu thời tiết lịch sử trên lưới của nhà cung cấp.

SHA-256 của CSV `f30c3e1f07f6c8586a12d97dae9fae139d3b3059a5c2efe47ac73f1bbf809418`.

## Đối chiếu với cách giữ nguyên giá trị giờ trước

| Đại lượng | MAE LSTM | MAE giờ trước | Mức giảm MAE | RMSE LSTM | RMSE giờ trước |
|---|---:|---:|---:|---:|---:|
| Nhiệt độ (°C) | 0,370 | 0,698 | 47,0% | 0,610 | 0,990 |
| Độ ẩm (điểm %) | 2,100 | 3,350 | 37,3% | 3,241 | 4,930 |

MAE là trung bình độ lớn sai số. RMSE là căn bậc hai của trung bình bình phương sai số nên nhạy hơn với các lần dự báo sai nhiều. Cả hai càng thấp càng tốt. Mức giảm MAE lấy cách giữ nguyên giá trị giờ trước làm mốc. Độ ẩm từ 70% lên 73% tương ứng chênh lệch 3 điểm phần trăm.

## Những lần dự báo sai nhiều

| Đại lượng | Phân vị 95% của sai số tuyệt đối | Sai số lớn nhất | Thời điểm sai lớn nhất (UTC+7) | Giờ trước | Dự báo | Thực tế |
|---|---:|---:|---|---:|---:|---:|
| Nhiệt độ (°C) | 1,20 | 5,35 | 25/12/2025 14:00 | 31,30 | 31,25 | 25,90 |
| Độ ẩm (điểm %) | 6,63 | 25,21 | 25/12/2025 14:00 | 62,00 | 61,79 | 87,00 |

Khoảng 95% sai số tuyệt đối trong tập kiểm thử nằm dưới hoặc bằng phân vị 95%. Mức này chỉ mô tả dữ liệu đã kiểm thử. Khi thời tiết thay đổi mạnh trong một giờ, diễn biến của 24 giờ trước có thể không đủ để dự báo chính xác.

![Nhiệt độ dự báo và thực tế, kèm MAE theo giờ](temperature.png)

![Độ ẩm dự báo và thực tế, kèm MAE theo giờ](humidity.png)

Đồ thị đường hiển thị phần đầu kỳ kiểm thử, tối đa bảy ngày. Các cột bên dưới dùng toàn bộ mốc kiểm thử, nhóm theo giờ Việt Nam. Màu cam biểu diễn cách giữ nguyên giá trị giờ trước.

## Cách kiểm thử

| Tập | Số giờ đích | Từ (UTC) | Đến (UTC) |
|---|---:|---|---|
| Huấn luyện | 12.264 | 02/01/2024 00:00 | 26/05/2025 23:00 |
| Xác thực | 2.628 | 27/05/2025 00:00 | 13/09/2025 11:00 |
| Kiểm thử | 2.628 | 13/09/2025 12:00 | 31/12/2025 23:00 |

1. Lấy 24 giờ liên tiếp trước mỗi giờ đích. Bỏ cửa sổ có giờ bị thiếu hay cặp giá trị không hợp lệ. Chia các giờ đích ban đầu theo thời gian với tỷ lệ 70% huấn luyện, 15% xác thực và 15% kiểm thử.
2. Tính trung bình và độ lệch chuẩn của hai biến từ phần huấn luyện, kể cả 24 giờ đầu vào ban đầu. Dùng các tham số này cho mọi tập. Không dùng dự báo tương lai từ API làm đặc trưng.
3. Huấn luyện LSTM một lớp, 32 đơn vị ẩn. Mỗi giờ có hai giá trị chuẩn hóa, hai mức thay đổi trong cửa sổ và bốn đặc trưng sin/cos theo chu kỳ 24 và 12 giờ. Kết hợp trạng thái cuối với đầu vào giờ gần nhất để học phần thay đổi so với giờ trước. Khi trả về đơn vị gốc, giới hạn độ ẩm trong khoảng 0–100%.
4. Chọn epoch có MSE xác thực thấp nhất trước khi chấm điểm kiểm thử. Mỗi bước kiểm thử dự báo đúng một giờ. Giá trị thực của giờ vừa qua được phép làm đầu vào cho bước kế tiếp. Các cửa sổ có thể dùng chung lịch sử, nhưng giờ đích của ba tập không giao nhau.
5. Khi đánh giá lại, giữ nguyên trọng số, tham số chuẩn hóa và mốc cuối tập xác thực. Dữ liệu mới sau mốc này có thể làm số giờ kiểm thử tăng lên.

## Quá trình học

Mô hình chạy trên CPU với AdamW, tốc độ học ban đầu 0,003, lô 128 mẫu và hạt giống ngẫu nhiên 42. Giảm một nửa tốc độ học sau hai epoch liên tiếp không cải thiện, dừng sớm nếu đạt 5 epoch như vậy. Trong 20 epoch đã chạy, **epoch 16** có MSE xác thực nhỏ nhất (0,041719). Đồ thị dùng thang chuẩn hóa chung, còn bảng sai số dùng đơn vị thực.

![Sai số huấn luyện và xác thực theo epoch](loss.png)

## Phạm vi sử dụng

- Đánh giá này chỉ phản ánh một giai đoạn lịch sử và một nguồn dữ liệu. Kết quả ở địa điểm, mùa hoặc nguồn khác cần được kiểm tra riêng.
- Dữ liệu thời tiết ngoài trời không đại diện trực tiếp cho cảm biến trong phòng. Mô hình không sử dụng mưa, gió hay áp suất và không tự điều khiển thiết bị.
- Kết quả theo từng giờ nằm trong [predictions.csv](predictions.csv). Cột Timestamp là giờ đích UTC. Cột có tiền tố `pred_` là dự báo LSTM, cột có tiền tố `baseline_` là giá trị của giờ trước. [metrics.json](metrics.json) lưu chỉ số, mốc chia tập và lịch sử học.
