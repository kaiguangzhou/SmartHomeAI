# Kiểm tra gói mã nguồn phát hành

Gói này được tách từ SmartHomeAI_Source(1).zip (27/12/2026). Không huấn luyện lại model, không thay đổi thuật toán, thiết bị, luồng GUI hay automation. Chỉ thay dữ liệu nhận dạng cá nhân trong About bằng nhãn không công khai và cập nhật assertion liên quan; giữ thương hiệu trường và chuyên ngành. Hai ảnh demo được giữ nguyên byte từ ảnh người dùng cung cấp.

## Kết quả kiểm tra lần đóng gói

| Hạng mục | Kết quả |
|---|---|
| Phân tích cú pháp Python/PYW | 79/79 file hợp lệ |
| Unittest độc lập | 11/11 ca PASS (scene thời tiết, launcher mock, fixture V2) |
| SQLite integrity_check | OK |
| Dữ liệu CSV và SQLite | 17.544 hàng giống nhau; bộ cache trống |
| Hash CSV | Khớp SHA-256 công bố trong data/SOURCE.md |
| Split theo giờ đích | 12.264 train, 2.628 validation, 2.628 test |
| Model LSTM NPZ, scaler, report | Hash model + scaler khớp report; report hợp lệ |
| Tái tính chỉ số từ predictions.csv | MAE, RMSE, baseline khớp report; R² nhiệt độ 0.947327, độ ẩm 0.949312 |
| Suy luận đối chiếu bằng NumPy | Tính lại trên 2.628 mẫu từ trọng số LSTM/Dense gốc; chênh lệch tuyệt đối cực đại với kết quả lưu tại nhiệt độ 0.0000007933 °C, độ ẩm 0.000002587 điểm phần trăm |
| Ảnh demo | Hai file khớp nguyên gốc |
| File dư thừa / thông tin nhạy cảm | Đã bỏ cache, bản sao thiết kế, tài liệu/log cũ, shortcut và .spec gắn đường dẫn máy cá nhân; rà soát mẫu khóa bí mật trong văn bản. Rà soát thủ công bổ sung trước khi công khai. |

Lệnh chạy lại đúng 11 ca đã kiểm tra:
```bash
python -B -m unittest tests.test_scenes tests.test_windows_launcher tests.test_v2.SkyTests.test_kit -v
```

## Giới hạn

Môi trường đóng gói là Linux, không có PyQt5, PyTorch, pyqtgraph và Requests. Chưa chạy toàn bộ unittest, GUI, gọi API thật hoặc kiểm thử model NLP trong môi trường này. Tái tạo LSTM bằng NumPy là đối chiếu số học độc lập, không thay thế kiểm thử runtime PyTorch. Không có dist hoặc EXE trong ZIP đầu vào; chưa tạo/kiểm thử bộ cài Windows.

Muốn phát hành EXE, build bằng hướng dẫn README trên Windows, kiểm tra mã thoát của `SmartHomeAI.exe --verify-package` và `SmartHomeAI_Setup.exe /verify`, rồi mở GUI thật, kiểm thử trạng thái thiết bị và shortcut sau cài. Chỉ công bố bộ cài sau khi kiểm tra thành công.
