# SmartHomeAI — Pixel V3

**Đề tài học phần Cơ sở và ứng dụng IoT (ITFA436064)** · Kỹ thuật máy tính · HCM-UTE · K24

Ứng dụng mô phỏng nhà thông minh trên máy tính, tích hợp dữ liệu thời tiết Open-Meteo, mô hình LSTM dự báo nhiệt độ/độ ẩm trước một giờ, trợ lý AI và tự động hóa. Bản này chạy hoàn toàn bằng phần mềm, **không điều khiển phần cứng vật lý**.

## 1. Demo ứng dụng

![Dashboard SmartHomeAI](screenshots/dashboard.webp)

*Giao diện thực tế: Pixel Room, điều khiển thiết bị, thời tiết, biểu đồ và trợ lý.*

![Đánh giá LSTM](screenshots/lstm_evaluation.webp)

*Trang Nâng cao: sai số LSTM so với baseline, loss và dự báo trên tập kiểm thử. Ảnh chụp ngày 27/12/2026.*

## 2. Chức năng

- Điều khiển ON/OFF quạt, máy lạnh, đèn và OPEN/CLOSED cửa sổ; trạng thái thống nhất giữa hai bố cục Desktop và Mobile Mode.
- Pixel Room tự đổi một trong tám cảnh theo giờ và điều kiện thời tiết; hiệu ứng chuyển động có thể tắt.
- Dữ liệu ngoài trời, lịch sử và dự báo Open-Meteo; SQLite, biểu đồ và nhập/xuất CSV.
- Dự báo +1 giờ bằng LSTM chạy trên CPU; hỗ trợ huấn luyện, đánh giá, nạp mô hình và xuất kết quả.
- Trợ lý tiếng Việt: phân loại ý định NLP, lệnh thiết bị, truy vấn thời tiết, ngữ cảnh, hội thoại giới hạn và nhắc nhở trong phiên.
- Ngữ cảnh, Manual/AI Recommendation/Auto Control và các quy tắc Nếu → Thì, phòng thử RAM độc lập.
- Ghép nối trình duyệt điện thoại thật qua mạng LAN tin cậy; bật theo yêu cầu bằng Ctrl+M hoặc chế độ phone.

## 3. Kiến trúc

```mermaid
flowchart LR
    API[Open-Meteo] --> W[Weather API service]
    W --> DB[(SQLite)]
    DB --> AI[LSTM +1h]
    W --> C[Controller]
    AI --> C
    U[Người dùng / NLP Assistant] --> C
    C --> R[Automation rules]
    R --> M[DeviceManager]
    C --> M
    M --> G[Desktop / Mobile / LAN]
    C --> G
```

Công nghệ: Python 3.12 x64, PyQt5, PyQtGraph, SQLite, Requests, PyTorch CPU, NumPy/Pandas, scikit-learn, PyInstaller.

## 4. Cài đặt và chạy từ mã nguồn

Giải nén hoặc clone vào thư mục có quyền ghi. Giữ nguyên cấu trúc thư mục.

### Windows x64 (khuyến nghị)

Cài Python 3.12 x64 và Python Launcher (py). Chạy PowerShell tại thư mục dự án:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Hoặc nhấp đúp `run_windows.cmd` để dùng trình khởi động có sẵn. Lần đầu cần Internet để cài thư viện (PyTorch CPU có dung lượng lớn). Không cần GPU, tài khoản hay API key Open-Meteo cho mục đích học tập.

Dùng `SmartHomeAI.pyw` hoặc chạy `create_shortcut.py` bằng Python trong .venv để mở không kèm console. Shortcut được tạo mới trên máy sử dụng; không dùng shortcut cũ chứa đường dẫn máy khác.

### Linux x86-64 (có desktop)

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

### Điều khiển qua điện thoại

Kết nối máy tính và điện thoại vào cùng Wi-Fi riêng. Mở `run_phone.cmd` hoặc Ctrl+M trong ứng dụng, chọn IPv4 đúng và quét QR. Giữ ứng dụng chạy; ngừng chia sẻ khi dùng xong. Link ghép nối chứa khóa phiên: không công khai QR, không mở port ra Internet. Mobile Mode là bố cục GUI thu gọn; LAN web là chức năng riêng.

## 5. Dữ liệu thời tiết và AI

### Open-Meteo

- Current và forecast: `https://api.open-meteo.com/v1/forecast`.
- Dữ liệu lịch sử theo giờ: `https://archive-api.open-meteo.com/v1/archive`.
- Bộ dữ liệu đi kèm: **17.544 giờ** tại TP.HCM từ 2024-01-01 đến 2025-12-31 UTC, tọa độ yêu cầu 10.8231°N, 106.6297°E.
- Lưu timestamp UTC, hiển thị theo UTC+7. Tách dữ liệu quá khứ, cache bản tin và dự báo tương lai.
- Đây là dữ liệu khí tượng ngoài trời trên lưới, không phải số đo nhiệt độ trong phòng.

[Nguồn dữ liệu, đơn vị và giấy phép CC BY 4.0](data/SOURCE.md).

### LSTM

| Tham số | Giá trị trong mã nguồn/model |
|---|---|
| Input | 24 giờ liên tục × 8 đặc trưng |
| Đặc trưng | Nhiệt độ, độ ẩm chuẩn hóa; 2 sai phân; sin/cos chu kỳ 24h và 12h |
| Network | 1 tầng LSTM, 32 hidden units; Dense 40 → 32 → 2, SiLU |
| Output | Nhiệt độ (°C), độ ẩm (%RH) tại giờ đích +1h |
| Training | AdamW, learning rate 0.003, batch 128, MSE, seed 42 |
| Data split | Theo thời gian 70/15/15; scaler fit trên train |
| Epoch | 20, chọn epoch 16 có validation loss thấp nhất; patience 5 |

Mô hình học phần hiệu chỉnh so với dự báo giữ nguyên giá trị giờ trước. Không dùng dữ liệu tương lai khi tạo đầu vào. LSTM không dự báo mưa; thông tin mưa đến từ API. Rule engine dùng điều kiện để điều khiển thiết bị mô phỏng, tách khỏi mạng LSTM.

### Kết quả model đã lưu

Trên 2.628 giờ đích test, sử dụng bộ dữ liệu TP.HCM 2024–2025.

| Biến | MAE LSTM | RMSE LSTM | MAE baseline | RMSE baseline | R² LSTM |
|---|---:|---:|---:|---:|---:|
| Nhiệt độ (°C) | 0.370 | 0.610 | 0.698 | 0.990 | 0.947 |
| Độ ẩm (điểm phần trăm) | 2.100 | 3.241 | 3.350 | 4.930 | 0.949 |

MAE giảm lần lượt 47.0% và 37.3% so với persistence baseline. Đây là kết quả lịch sử của model kèm source, không phải xác nhận chất lượng dự báo trên mọi địa điểm hay mọi ngày. [Báo cáo đánh giá](evaluation/REPORT.md).

### Trợ lý NLP

Phân loại ý định từ câu lệnh người dùng; kết hợp chuẩn hóa văn bản, mô hình học máy và logic xác định hành động. Artifact assistant nằm ở `models/assistant_nlp.joblib`. Báo cáo lưu trong `models/assistant_nlp_metrics.json`: 1.122 mẫu train, 247 validation, 245 test; accuracy test 87.35%, macro-F1 83.55%. Đây là chỉ số phân loại intent, không phải độ chính xác chung của mọi câu trả lời.

### Tái đánh giá / huấn luyện

Sau khi kích hoạt môi trường đã cài requirements:

```bash
python -m training.train --evaluate-only --csv data/hcm.csv --folder models/hcm --evaluation evaluation/check
python -m training.train --csv data/hcm.csv --folder models/run --evaluation evaluation/run --epochs 20
python -m unittest discover -v
```

Lệnh huấn luyện LSTM ghi vào thư mục mới để giữ mô hình gốc. `python train_assistant.py` tái tạo dataset và huấn luyện assistant (ghi đè artifact/dataset của assistant, nên sao lưu trước). Có thể huấn luyện LSTM trong ứng dụng qua trang Nâng cao. Chỉ nạp artifact Joblib từ nguồn tin cậy.

## 6. Cấu trúc

| Thư mục/file | Vai trò |
|---|---|
| `main.py`, `phone.py` | Entry point GUI và ghép nối LAN |
| `core/` | Controller, trạng thái, tự động hóa, ngữ cảnh, trợ lý |
| `ui/`, `widgets/`, `assets/` | Giao diện, biểu đồ, theme và hình Pixel Room |
| `services/`, `database/` | API, thu thập dữ liệu, SQLite, ghi log, LAN |
| `ai/`, `training/`, `train_assistant.py` | Pipeline dự báo và huấn luyện AI |
| `data/`, `models/`, `evaluation/` | Dataset, model và kết quả kiểm thử gốc |
| `tests/` | Bộ kiểm thử tự động |
| `screenshots/` | Hai ảnh demo gốc |
| `SmartHomeAI_Codex_Kit_v2/design/weather_test_cases.json` | Fixture cho kiểm thử thời tiết |
| `build.py`, `build_v3.cmd`, `make_setup.py`, `Setup.cs` | Đóng gói Windows |
| `requirements.txt`, `.gitignore` | Phụ thuộc và loại trừ file |

## 7. Đóng gói và phát hành Windows

Bản source không chứa EXE. Build trên **Windows x64** có Python 3.12 và .NET Framework C# compiler. Tạo bản phân phối có sẵn Python runtime và shortcut bằng:

```powershell
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\build_v3.cmd
.\dist\SmartHomeAI\SmartHomeAI.exe --verify-package
.\dist\SmartHomeAI_Setup.exe /verify
```

Chạy thử GUI/điều khiển, offline, model và shortcut sau khi cài. Gói portable phải giữ nguyên **toàn bộ thư mục** `dist/SmartHomeAI/` (bao gồm `_internal/`). Khi phát hành, chỉ tải bộ cài hoặc ZIP portable lên GitHub Releases, không đưa `dist/` vào Repository Code. Bản cài nội bộ chưa ký số.

## 8. Phạm vi và kiểm thử

Xem [kết quả kiểm tra gói nguồn](docs/VERIFICATION.md). Ứng dụng lưu trạng thái cá nhân ở thư mục AppLocalDataLocation của Qt; các nhật ký người dùng không có trong repository. Dữ liệu, model và thư viện vẫn được áp dụng theo giấy phép gốc tương ứng. Các thông số tự động hóa dùng mô phỏng theo thời tiết ngoài trời, chưa tương đương bộ điều khiển HVAC thật.

Tài liệu: [Open-Meteo](https://open-meteo.com/en/docs) · [Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) · [PyTorch LSTM](https://docs.pytorch.org/docs/stable/generated/torch.nn.LSTM.html) · [PyInstaller](https://pyinstaller.org/en/stable/).
