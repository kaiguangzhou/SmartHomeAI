"""Shared visual tokens in logical pixels. QSS also styles native Qt controls."""
from pathlib import Path

INK = "#F3F8FF"
SOFT = "#C2D2E6"
MUTED = "#9FB4CB"
BLUE = "#78CFFF"
MINT = "#54E3BD"
VIOLET = "#A4BBFF"
WARN = "#FFCA85"
ERROR = "#FFABA9"
NAVY = "#0A192C"
PANEL = "#12213F"
EDGE = "#A6CDEA"
PRIMARY = "#106BA0"
ACTIVE = "#087F72"
RADIUS = 8
BUTTON_RADIUS = 5
GAP = 7
PAD = 18
TITLE = 22
BODY = 14
CAPTION = 12
TOUCH = 44
SHADOW = (16, 4, 0.20)
ACCENTS = {"light": "#FFD381", "fan": MINT, "ac": "#81C8FF", "window": "#A0B9FF"}



from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    background: str
    sidebar: str
    surface: str
    border: str
    text_primary: str
    text_secondary: str
    accent: str
    chart_temperature: str
    chart_humidity: str
    button_hover: str
    header = property(lambda self: self.background)
    chat_user = property(lambda self: self.button_hover)
    chat_assistant = property(lambda self: self.background)
    switch_on = property(lambda self: self.chart_humidity)
    switch_off = property(lambda self: self.border)


class ThemeManager:
    palettes = {
        key: Palette(*('#'+v for v in row.split())) for key,row in {
        'day':'dfd9bd 434b30 fff6df 8b805e 322717 604f36 486524 b55112 267040 e0e6b9',
        'sunny':'f8d790 633918 fff0ce a36a30 402310 73491c a84a08 b94209 397020 ffd391',
        'rain':'b7cdd0 203d49 e5eff0 537480 162e38 355363 116463 b24d13 14684e b5dcdb',
        'night':'17192e 12132a 30304f 817596 fff4dd dbcee9 ffc368 ffa65a 8be1ab 594361',
        'fog':'bacdc4 284640 e4eee6 617f77 173731 385d54 18605d a8481a 216449 b2d8cc',
        'sunrise':'f3cbbb 70434f fff0e3 ac7268 472336 764654 9e3943 b44019 39704a ffc8b5',
        'sunset':'391f2c 281422 502c36 ab705c fff1d4 f0cbb8 ffb465 ff9d59 b2df95 80443f',
        'rain_night':'101c30 0c1529 213552 647e99 fff3d8 c6d8ea 94d9ff ffc16a 81dfc0 395578'
        }.items()}
    current = palettes['day']
    language = 'en'
    translations = {
        'Student project by': 'Sinh viên thực hiện',
        'Full name: Not published': 'Họ và tên: Không công khai',
        'Student ID: Not published': 'Mã số sinh viên: Không công khai',
        'Cohort: K24': 'Khóa: K24',
        'Major: Computer Engineering': 'Ngành: Kỹ thuật máy tính',
        'Project overview': 'Tổng quan dự án',
        'Four simulated devices share one state across Desktop and Mobile.': 'Bốn thiết bị mô phỏng dùng chung trạng thái trên giao diện máy tính và điện thoại.',
        'Open-Meteo provides outdoor weather. LSTM forecasts temperature and humidity one hour ahead.': 'Open-Meteo cung cấp thời tiết ngoài trời. LSTM dự báo nhiệt độ và độ ẩm sau một giờ.',
        'Advanced Tools': 'Công cụ nâng cao',
        'Advanced': 'Nâng cao',
        'Dataset & Training': 'Dữ liệu và huấn luyện',
        'Model forecasts, training data and the isolated simulation lab.': 'Dự báo mô hình, dữ liệu huấn luyện và phòng mô phỏng riêng.',
        'View the trained weather model and its latest prediction.': 'Xem mô hình thời tiết và dự báo gần nhất.',
        'Review weather data and run LSTM training or evaluation.': 'Xem dữ liệu thời tiết, huấn luyện hoặc đánh giá LSTM.',
        'Try weather scenarios without changing live device state.': 'Thử kịch bản thời tiết mà không đổi trạng thái thiết bị hiện tại.',
        'Desktop Mode': 'Máy tính',
        'Weather background': 'Giao diện thời tiết',
        'Collapse / Expand': 'Thu gọn / Mở rộng',
        'Apply settings': 'Áp dụng cài đặt',
        'Manual refresh': 'Làm mới thủ công',
        'Every 10 minutes': 'Mỗi 10 phút',
        'Every 15 minutes': 'Mỗi 15 phút',
        'Every 30 minutes': 'Mỗi 30 phút',
        'Every hour': 'Mỗi giờ',
        'Every 3 hours': 'Mỗi 3 giờ',
        'Filter commands by device, source and time.': 'Lọc lệnh theo thiết bị, nguồn và thời gian.',
        'Device': 'Thiết bị',
        'Source': 'Nguồn',
        'AI suggestion': 'Gợi ý AI',
        'Suggested': 'Gợi ý',
        'All time': 'Mọi thời điểm',
        'No matching activity': 'Không có hoạt động phù hợp',
        'Load older events': 'Xem hoạt động cũ hơn',
        'All records': 'Tất cả bản ghi',
        'Latest 24 hours': '24 giờ gần nhất',
        'Latest 7 days': '7 ngày gần nhất',
        'Latest 30 days': '30 ngày gần nhất',
        'All test': 'Toàn bộ tập kiểm thử',
        'Date · YYYY, YYYY-MM or YYYY-MM-DD': 'Ngày · YYYY, YYYY-MM hoặc YYYY-MM-DD',
        'Use a date in UTC+7, for example 2025-02-28': 'Nhập ngày theo UTC+7, ví dụ 2025-02-28',
        'Filters affect this table only. Export CSV includes the full city history in UTC.': 'Bộ lọc chỉ áp dụng cho bảng này. Tệp CSV chứa toàn bộ lịch sử của thành phố theo UTC.',
        'No stored records.': 'Chưa có bản ghi.',
        'No matching records.': 'Không có bản ghi phù hợp.',
        'Ready': 'Sẵn sàng',
        'Settings saved': 'Đã lưu cài đặt',
        'No gaps': 'Không có khoảng trống',
        '1–32 characters. Use a unique name.': 'Từ 1 đến 32 ký tự. Dùng tên riêng cho từng thiết bị.',
        'Light': 'Đèn',
        'AC': 'Máy lạnh',
        '7 days': '7 ngày',
        '30 days': '30 ngày',
        'Student': 'Sinh viên',
        'Training   ·   CPU': 'Đang huấn luyện   ·   CPU',
        "Scenes":"Ngữ cảnh", "Simulation Lab":"Phòng thử", "Notifications":"Thông báo", "Reset settings":"Đặt lại cài đặt",
        "Collect Data":"Thu thập dữ liệu","Import Dataset":"Nhập dữ liệu","Export CSV":"Xuất CSV",
        "Fill largest gap":"Bù dữ liệu thiếu","Newer":"Mới hơn","Older":"Cũ hơn",
        "Train Model":"Huấn luyện","Stop Training":"Dừng huấn luyện","Load Model":"Tải mô hình",
        "Predict Weather":"Dự báo thời tiết","Evaluate Model":"Đánh giá","Export Results":"Xuất kết quả",
        "Current weather":"Thời tiết hiện tại","Cached weather":"Dữ liệu đã lưu","Historical data":"Dữ liệu lịch sử",
        "Offline":"Ngoại tuyến","Online":"Trực tuyến","Cached":"Đã lưu","Connecting":"Đang kết nối",
        "Manual":"Thủ công","Recommendation":"Gợi ý","Auto":"Tự động","Manual control":"Điều khiển thủ công",
        "Smart Fan":"Quạt","Smart Light":"Đèn","Smart Window":"Cửa sổ","Air Conditioner":"Máy lạnh",
        "ON":"BẬT","OFF":"TẮT","OPEN":"MỞ","CLOSED":"ĐÓNG",
        "LSTM +1 h   ·   Fan below the AC threshold. Both release 1 °C below their start point. Open-Meteo   ·   Rain or a storm closes the window. Night lighting is optional.":"LSTM +1 giờ · Ngưỡng quạt thấp hơn máy lạnh. Cả hai tắt khi nhiệt độ giảm 1 °C dưới ngưỡng bật. Open-Meteo · Đóng cửa khi mưa hoặc giông. Có thể bật đèn ban đêm.",
        "Commands control virtual devices only. Names, activity and preferences are saved locally. Every new session starts with all devices off.":"Chỉ điều khiển thiết bị mô phỏng. Tên, hoạt động và cài đặt được lưu trên máy. Thiết bị đều tắt khi mở ứng dụng.",
        "Activity Log":"Nhật ký","Temperature":"Nhiệt độ","Fan":"Quạt","Window":"Cửa sổ",
        "Manage four simulated devices. A manual command stops Auto.":"Điều khiển bốn thiết bị mô phỏng. Lệnh thủ công sẽ dừng chế độ tự động.",
        "Appearance, weather location and display preferences":"Giao diện, vị trí thời tiết và tùy chọn hiển thị",
        "Outdoor simulation   /   Choose who controls the devices.":"Mô phỏng ngoài trời  /  Chọn chế độ điều khiển thiết bị.",
        "Outdoor weather":"Thời tiết ngoài trời","Weather location & refresh":"Vị trí và chu kỳ cập nhật",
        "Apply suggestions":"Áp dụng gợi ý","Return to Manual":"Về thủ công","Cooling thresholds":"Ngưỡng làm mát","Save rules":"Lưu quy tắc",
        "Data quality":"Chất lượng dữ liệu","Stored records  ·  UTC+7":"Dữ liệu đã lưu  ·  UTC+7",
        "Training  ·  Max epochs":"Huấn luyện  ·  Số vòng tối đa","Test predictions":"Dự báo trên tập kiểm thử",
        "Test error  ·  LSTM vs persistence":"Sai số kiểm thử  ·  LSTM và mô hình cơ sở",
        "API Forecast  ·  48 hours":"Dự báo API  ·  48 giờ",
        "Open-Meteo   /   Outdoor observations and hourly forecasts   ·   UTC+7":"Open-Meteo   /   Quan trắc và dự báo theo giờ   ·   UTC+7",
        "SQLite   /   Hourly records for the selected location. Import and export CSV in UTC.":"SQLite   /   Dữ liệu theo giờ ở vị trí đã chọn. Nhập và xuất CSV theo UTC.",
        "LSTM   /   Outdoor temperature and humidity one hour after the latest complete input.":"LSTM   /   Dự báo nhiệt độ và độ ẩm ngoài trời sau mốc dữ liệu cuối một giờ.",
        "No forecast available":"Chưa có dự báo","No data":"Chưa có dữ liệu","Model not ready · Train or load":"Cần huấn luyện hoặc tải mô hình",
        "Check model and input data":"Kiểm tra mô hình và dữ liệu","Rain showers":"Mưa rào","Drizzle":"Mưa phùn","Unknown":"Chưa rõ",
        "Home":"Trang chủ","Dashboard":"Tổng quan","Device Control":"Thiết bị","Devices":"Thiết bị",
        "Weather":"Thời tiết","AI Forecast":"Dự báo AI","Data Management":"Dữ liệu","Data":"Dữ liệu",
        "Settings":"Cài đặt","Activity History":"Lịch sử","Smart Automation":"Tự động hóa","About Project":"Giới thiệu",
        "Mobile Mode":"Điện thoại","Mobile mode":"Điện thoại","Desktop mode":"Máy tính",
        "Weather trends":"Lịch sử môi trường","Recent activity":"Hoạt động gần đây","View all":"Xem tất cả",
        "Temperature  ·  °C":"Nhiệt độ  ·  °C","Humidity  ·  %":"Độ ẩm  ·  %","History":"Lịch sử",
        "Turn All ON":"Bật hết","Turn All OFF":"Tắt hết","Humidity":"Độ ẩm",
        "Waiting for data":"Đang chờ dữ liệu","No weather data":"Chưa có dữ liệu","Clear sky":"Trời quang",
        "Partly cloudy":"Có mây","Overcast":"Âm u","Rain":"Mưa","Fog":"Sương mù","Thunderstorm":"Giông",
        "No activity yet. Toggle a device to start.":"Chưa có hoạt động. Hãy bật một thiết bị.",
        "Animations":"Chuyển động","24-hour clock":"Đồng hồ 24 giờ","Simulation mode":"Chế độ mô phỏng",
        "Refresh":"Làm mới","Rename":"Đổi tên","Save":"Lưu","Cancel":"Hủy","Apply":"Áp dụng",
        "Manual Control":"Thủ công","Auto Control":"Tự động","AI Recommendation":"Gợi ý AI",
        "Total Devices":"Tổng thiết bị","Active Devices":"Đang bật","Inactive Devices":"Đang tắt",
        "Computer Engineering · IoT & Smart Systems":"Kỹ thuật máy tính · IoT & Hệ thống thông minh",
    }

    @classmethod
    def translate(cls,text):
        return cls.translations.get(text,text) if cls.language == "vi" else text

    cream = '#fff5db'

    @classmethod
    def resolve(cls, value):
        if not isinstance(value,str):
            return value
        p = cls.current
        return {INK:p.text_primary, SOFT:p.text_secondary, MUTED:p.text_secondary,
                BLUE:p.accent, VIOLET:p.accent, MINT:p.chart_humidity, WARN:p.chart_temperature,
                ERROR:p.chart_temperature, PANEL:p.surface, NAVY:p.background, PRIMARY:p.accent,
                ACTIVE:p.switch_on}.get(value,value)


def stylesheet():
    text = (Path(__file__).resolve().parents[1] / "ui/styles.qss").read_text(encoding="utf8")
    for key in ("INK","SOFT","MUTED","BLUE","MINT","WARN","NAVY","PANEL","PRIMARY"):
        text = text.replace("@" + key, ThemeManager.resolve(globals()[key]))
    return text
