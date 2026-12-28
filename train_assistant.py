"""Build the reproducible, grouped train/validation/test NLP corpus and model."""
from __future__ import annotations

import json
import re
from pathlib import Path

from ai.assistant_nlp import train_and_evaluate


ROOT = Path(__file__).resolve().parent

# Each family is an independent way to ask the same thing. Variants of one
# family stay together in a split to prevent paraphrase leakage.
FAMILIES = {
    "greeting": [
        ["xin chào", "chào bạn", "hello", "hi"],
        ["bạn khỏe không", "how are you", "xin chào trợ lý"],
        ["giúp mình với", "help me please", "mình cần trợ giúp"],
        ["bạn có thể làm gì", "what can you do", "trợ lý làm được gì"],
        ["cảm ơn bạn", "thank you assistant", "cảm ơn trợ lý"],
        ["nói chuyện với mình", "chat with me", "trò chuyện nhé"],
        ["chào buổi sáng", "good morning", "chào buổi tối"],
        ["bạn ở đó không", "are you there", "hello assistant"],
        ["chào lại bạn", "hello once more", "hello there"],
        ["giới thiệu trợ lý", "introduce yourself", "bạn là ai"],
        ["chào bạn, mình ở đây", "hello again", "hi there"],
        ["xin chào lần nữa", "hello assistant", "chào bạn nhé"],
    ],
    "food": [
        ["hôm nay ăn gì", "what should I eat today", "gợi ý món ăn"],
        ["gợi ý bữa trưa", "suggest lunch", "trưa nay ăn món gì"],
        ["món nào dễ nấu", "easy meal idea", "món ăn đơn giản"],
        ["mình muốn ăn món Việt", "Vietnamese food idea", "gợi ý món Việt"],
        ["gợi ý bữa tối", "dinner recommendation", "tối ăn gì"],
        ["ăn món gì nhanh", "quick food suggestion", "món nào làm nhanh"],
        ["món nào hợp trời mưa", "food for rainy weather", "mưa ăn gì"],
        ["gợi ý món chay", "vegetarian meal idea", "món chay hôm nay"],
        ["món ăn cho bữa sáng", "breakfast suggestion", "sáng ăn gì"],
        ["gợi ý món ăn giúp mình", "suggest something to eat", "món nào ngon hôm nay"],
        ["đề xuất món ăn", "recommend a dish", "chọn món giúp mình"],
        ["món nào dễ mua", "easy food to get", "ăn gì tiện"],
    ],
    "device_control": [
        ["bật quạt", "turn on the fan", "cho quạt chạy"],
        ["tắt máy lạnh", "switch off the AC", "điều hòa tắt đi"],
        ["mở cửa sổ", "open the window", "mở cửa giúp mình"],
        ["đóng cửa sổ", "close the window", "hãy đóng cửa"],
        ["bật đèn", "turn the light on", "mở đèn lên"],
        ["tắt đèn bàn", "turn off the lamp", "đèn tắt nhé"],
        ["khởi động quạt", "start the fan", "quạt bật lên"],
        ["ngắt điều hòa", "switch the air conditioner off", "tắt điều hòa đi"],
        ["hãy mở cửa sổ", "please open the window", "mở cửa sổ ra"],
        ["đèn bật giúp mình", "please turn on the light", "bật đèn lên"],
        ["dừng quạt", "stop the fan", "tắt quạt nhé"],
        ["đóng cửa lại", "close it", "đóng cửa sổ lại"],
    ],
    "multi_control": [
        ["bật quạt và đèn", "turn on fan and light", "mở đèn rồi bật quạt"],
        ["tắt đèn và quạt", "turn off light and fan", "tắt quạt rồi tắt đèn"],
        ["mở cửa sổ và bật quạt", "open window and turn on fan", "mở cửa với bật quạt"],
        ["tắt máy lạnh và đóng cửa sổ", "turn off AC and close window", "đóng cửa và tắt điều hòa"],
        ["bật đèn rồi mở cửa sổ", "turn on light then open window", "mở cửa sổ và bật đèn"],
        ["tắt quạt và bật đèn", "turn off fan and turn on light", "bật đèn rồi tắt quạt"],
        ["mở cửa sổ và đèn", "open window and light", "mở cửa với bật đèn"],
        ["bật máy lạnh và quạt", "turn on AC and fan", "bật điều hòa với quạt"],
        ["tắt cả đèn lẫn máy lạnh", "turn off both the light and AC", "tắt đèn cùng điều hòa"],
        ["bật quạt, đèn và máy lạnh", "turn on fan, light and AC", "bật đèn, quạt, máy lạnh"],
        ["đóng cửa sổ rồi tắt quạt", "close window then turn fan off", "đóng cửa và ngắt quạt"],
        ["mở cửa sổ rồi bật đèn", "open window then switch on light", "mở cửa rồi mở đèn"],
    ],
    "device_state": [
        ["trạng thái thiết bị", "show device state", "thiết bị đang thế nào"],
        ["quạt đang bật không", "is the fan on", "kiểm tra quạt"],
        ["cửa sổ mở chưa", "is window open", "trạng thái cửa sổ"],
        ["đèn đang bật hay tắt", "light status", "đèn thế nào rồi"],
        ["máy lạnh hiện ra sao", "AC current state", "kiểm tra điều hòa"],
        ["có thiết bị nào đang bật", "which devices are on", "xem thiết bị đang bật"],
        ["liệt kê thiết bị", "list devices", "xem trạng thái nhà"],
        ["quạt đang chạy à", "fan running now", "quạt bật chưa"],
        ["cửa sổ còn đóng không", "is the window still closed", "kiểm tra cửa sổ đang đóng"],
        ["xem trạng thái đèn", "check lamp state", "đèn đang ra sao"],
        ["thiết bị nào tắt", "which device is off", "xem thiết bị tắt"],
        ["các thiết bị đang ở trạng thái nào", "tell me each device state", "báo trạng thái thiết bị"],
    ],
    "weather_current": [
        ["thời tiết hiện tại", "current weather", "thời tiết bây giờ"],
        ["nhiệt độ lúc này", "temperature right now", "bây giờ bao nhiêu độ"],
        ["độ ẩm hiện nay", "current humidity", "độ ẩm bây giờ"],
        ["thành phố đang bao nhiêu độ", "how warm is it now", "nhiệt độ ngoài trời"],
        ["gió hiện tại", "current wind speed", "gió đang thổi thế nào"],
        ["thời tiết ngoài trời ra sao", "outdoor weather now", "ngoài trời thế nào"],
        ["xem nhiệt độ và độ ẩm", "show temperature and humidity", "nhiệt độ độ ẩm hiện tại"],
        ["mưa đang thế nào", "is it raining now", "hiện giờ có mưa không"],
        ["thời tiết hiện tại ở đây", "what is the current weather here", "nhiệt độ ngoài trời bây giờ"],
        ["thời tiết chỗ mình lúc này", "current outdoor conditions", "thời tiết hiện tại ở thành phố"],
        ["nhiệt độ thành phố", "city temperature now", "nhiệt độ tại thành phố"],
        ["điều kiện hiện thời", "conditions right now", "tình hình ngoài trời"],
    ],
    "weather_today": [
        ["dự báo thời tiết hôm nay", "weather forecast today", "hôm nay có mưa không"],
        ["chiều nay trời thế nào", "weather this afternoon", "dự báo chiều nay"],
        ["tối nay có mưa không", "will it rain tonight", "tối thời tiết ra sao"],
        ["thời tiết hôm nay ở thành phố", "city forecast today", "hôm nay ở đây thế nào"],
        ["nhiệt độ hôm nay", "temperatures today", "hôm nay nóng không"],
        ["mưa hôm nay lúc nào", "rain today timing", "giờ nào hôm nay mưa"],
        ["trưa nay trời thế nào", "weather at noon today", "trưa hôm nay có mưa"],
        ["dự báo thời tiết hôm nay", "show today's forecast", "hôm nay mưa vào giờ nào"],
        ["hôm nay trời có nắng không", "will it rain today", "hôm nay thời tiết ra sao"],
        ["tối nay thời tiết thành phố", "city weather tonight", "tối nay ở đây thế nào"],
        ["xem dự báo ban ngày", "daytime forecast today", "ban ngày mưa không"],
        ["dự báo hôm nay tới tối", "today's forecast through tonight", "thời tiết hôm nay tới tối"],
    ],
    "weather_tomorrow": [
        ["thời tiết ngày mai", "weather tomorrow", "dự báo ngày mai"],
        ["mai có mưa không", "will it rain tomorrow", "ngày mai trời mưa à"],
        ["nhiệt độ ngày mai", "temperature tomorrow", "mai nóng bao nhiêu"],
        ["độ ẩm ngày mai", "humidity tomorrow", "mai độ ẩm thế nào"],
        ["dự báo thành phố ngày mai", "city forecast tomorrow", "mai ở đây ra sao"],
        ["sáng mai có mưa không", "rain tomorrow morning", "mai sáng trời thế nào"],
        ["chiều mai trời mưa chứ", "tomorrow afternoon rain", "dự báo chiều mai"],
        ["tối mai thời tiết ra sao", "weather tomorrow evening", "mai tối thế nào"],
        ["ngày mai thời tiết thế nào", "how will tomorrow be", "mai trời ra sao"],
        ["dự báo các giờ ngày mai", "hourly forecast tomorrow", "xem thời tiết từng giờ ngày mai"],
        ["ngày mai có nắng không", "will tomorrow be sunny", "mai có nắng không"],
        ["mai gió mạnh không", "wind tomorrow", "ngày mai gió thế nào"],
    ],
    "rain_timing": [
        ["chiều nay mưa lúc mấy giờ", "when will it rain this afternoon", "giờ mưa chiều nay"],
        ["khi nào trời mưa", "when is rain expected", "mưa dự kiến lúc nào"],
        ["tối nay mưa khoảng mấy giờ", "rain time tonight", "giờ nào tối nay có mưa"],
        ["mưa sắp đến chưa", "is rain coming soon", "bao giờ mưa tới"],
        ["xem giờ mưa ngày mai", "rain timing tomorrow", "ngày mai mưa lúc nào"],
        ["khoảng mấy giờ có mưa", "what time could rain start", "dự kiến mưa giờ nào"],
        ["lịch mưa hôm nay", "today rain hours", "các giờ có mưa hôm nay"],
        ["mưa lúc nào ở thành phố", "when rain in the city", "thành phố khi nào mưa"],
        ["mưa tối nay lúc mấy giờ", "what time will it rain tonight", "đêm nay dự báo mưa giờ nào"],
        ["mưa sẽ đến vào buổi nào", "what time of day is rain expected", "mưa dự kiến vào giờ nào"],
        ["xác suất mưa từng giờ", "hourly rain probability", "xác suất mưa theo giờ"],
        ["mưa tới lúc mấy giờ", "what time is rain expected", "giờ mưa bắt đầu khi nào"],
    ],
    "umbrella_advice": [
        ["có cần mang ô không", "should I bring an umbrella", "mang ô nhé"],
        ["hôm nay có nên mang dù", "umbrella today", "có cần đem dù không"],
        ["chiều nay cần mang ô chứ", "umbrella this afternoon", "chiều có cần ô không"],
        ["mai ra ngoài có cần ô", "need umbrella tomorrow", "ngày mai mang dù không"],
        ["trời có mưa cần ô không", "will I need an umbrella", "có nên đem ô"],
        ["mình nên đem dù không", "should I take a brolly", "cần mang dù chứ"],
        ["mưa có lớn cần ô không", "umbrella rain chance", "mưa vậy cần ô à"],
        ["đi làm có cần mang ô", "umbrella for commute", "đi ra ngoài nên mang ô"],
        ["tối nay có nên đem ô", "umbrella for tonight", "tối đem ô không"],
        ["xác suất mưa có cần ô", "umbrella based on rain chance", "có cần chuẩn bị ô"],
        ["có nên mang áo mưa không", "should I take an umbrella", "cần mang ô khi ra ngoài không"],
        ["thời tiết này cần dù không", "umbrella for current weather", "bây giờ cần dù không"],
    ],
    "laundry_advice": [
        ["có nên phơi đồ không", "should I dry laundry outside", "phơi quần áo được không"],
        ["chiều nay phơi đồ nhé", "laundry this afternoon", "chiều phơi đồ không"],
        ["mai có phơi quần áo được không", "can I hang laundry tomorrow", "ngày mai phơi đồ chứ"],
        ["trời có mưa phơi đồ được không", "will rain affect laundry", "mưa vậy phơi quần áo được à"],
        ["thời tiết thích hợp phơi đồ", "good weather for drying clothes", "có khô đồ ngoài trời không"],
        ["phơi đồ hôm nay ổn không", "laundry today safe", "hôm nay phơi đồ được chứ"],
        ["chiều có mưa làm ướt đồ không", "rain soak clothes this afternoon", "mưa chiều ảnh hưởng đồ phơi"],
        ["ngày mai trời có khô ráo", "dry enough for laundry tomorrow", "mai có khô để phơi"],
        ["nên phơi đồ lúc nào", "best time to dry clothes", "giờ nào phơi đồ tốt"],
        ["hôm nay có nên phơi đồ không", "should I dry clothes today", "xem thời tiết có phơi đồ được không"],
        ["có nên phơi đồ ngoài trời", "dry laundry outdoors", "phơi quần áo hôm nay được không"],
        ["thời tiết để phơi đồ", "forecast for hanging laundry", "dự báo phơi quần áo"],
    ],
    "lstm_forecast": [
        ["kết quả dự báo LSTM", "show LSTM forecast", "AI dự báo nhiệt độ"],
        ["mô hình dự báo bao nhiêu độ", "what does the model predict", "nhiệt độ LSTM"],
        ["xem dự báo AI", "AI temperature forecast", "kết quả mô hình AI"],
        ["độ ẩm dự báo bằng LSTM", "LSTM humidity prediction", "AI dự báo độ ẩm"],
        ["dự báo một giờ tới", "forecast one hour ahead", "nhiệt độ giờ sau"],
        ["mô hình thời tiết đang dự báo gì", "what is weather model saying", "xem dự đoán mô hình"],
        ["kết quả AI mới nhất", "latest AI forecast", "LSTM hiện tại"],
        ["dự báo nhiệt độ và độ ẩm", "forecast temp and humidity", "AI đoán nhiệt và ẩm"],
        ["LSTM dự đoán giờ tới", "LSTM next hour", "mô hình dự báo giờ tiếp"],
        ["xem kết quả dự báo LSTM", "show the LSTM forecast", "giá trị mô hình thời tiết"],
        ["nhiệt độ AI tiên đoán", "AI predicted temperature", "độ ẩm AI dự báo"],
        ["mô hình đang chạy kết quả nào", "model forecast result", "dự báo mô hình đang có"],
    ],
    "scene": [
        ["chế độ học tập", "study scene", "bật ngữ cảnh học tập"],
        ["chuyển sang đi ngủ", "activate sleep scene", "chọn chế độ ngủ"],
        ["dùng chế độ thư giãn", "relax scene please", "chuyển ngữ cảnh thư giãn"],
        ["chuyển sang ra ngoài", "activate away mode", "bật chế độ ra ngoài"],
        ["chọn ngữ cảnh học tập", "select study mode", "đổi sang học tập"],
        ["chế độ ngủ đi", "sleep mode", "đặt phòng đi ngủ"],
        ["bật cảnh thư giãn", "turn on relax scene", "thư giãn nhé"],
        ["ra khỏi nhà", "away scene", "chọn ngữ cảnh ra ngoài"],
        ["kích hoạt ngữ cảnh học tập", "activate the study scene", "chọn cảnh học tập"],
        ["bật cảnh ngủ", "enable the sleep scene", "chuyển sang ngữ cảnh đi ngủ"],
        ["mình muốn thư giãn", "I want relax scene", "thiết bị chế độ relax"],
        ["kích hoạt cảnh ra ngoài", "activate away scene", "dùng ngữ cảnh ra ngoài"],
    ],
    "room_mode": [
        ["chuyển phòng sang tự động", "set room to automatic", "tự chọn cảnh theo thời tiết"],
        ["dùng ảnh phòng tùy chỉnh", "use custom room image", "chọn phòng thủ công"],
        ["quay lại chế độ tự động", "switch back to auto room", "trở về auto"],
        ["dùng hình nền phòng tự động", "automatic room background", "để ảnh phòng theo chế độ auto"],
        ["chọn ảnh phòng khác", "choose another room background", "đổi ảnh căn phòng"],
        ["đặt phòng theo thời tiết", "room follows weather", "đồng bộ cảnh với thời tiết"],
        ["bật tùy chỉnh phòng", "enable custom room mode", "chỉnh ảnh thủ công"],
        ["chọn cảnh hoàng hôn", "select sunset room", "dùng ảnh hoàng hôn"],
        ["trở về cảnh tự động", "go to automatic scene", "auto theo thời gian"],
        ["ảnh phòng tự chọn", "custom room image", "đổi hình nền phòng"],
        ["đặt ảnh phòng mưa đêm", "set rainy night room image", "chọn ảnh phòng mưa ban đêm"],
        ["ảnh căn phòng ban ngày", "day room background", "dùng phòng ban ngày"],
    ],
    "reminder": [
        ["nhắc mình sau năm phút", "remind me in five minutes", "đặt lời nhắc"],
        ["hẹn giờ tắt đèn lúc 21:00", "schedule light off at 21:00", "nhắc lúc 21:00"],
        ["nhắc uống nước sau mười phút", "water reminder in ten minutes", "hẹn nhắc uống nước"],
        ["đặt lịch bật quạt", "schedule the fan", "hẹn giờ thiết bị"],
        ["nhắc mình lúc tám giờ", "remind me at eight", "lịch nhắc lúc sáng"],
        ["lập lời nhắc", "create reminder", "tạo nhắc nhở mới"],
        ["nhắc sau nửa giờ", "remind me after thirty minutes", "hẹn sau 30 phút"],
        ["đặt giờ mở cửa sổ", "schedule window open", "hẹn mở cửa"],
        ["đặt nhắc nhở xem thời tiết", "set a reminder to check the weather", "nhắc mình xem thời tiết sau"],
        ["tạo lời nhắc cho ngày mai", "create a reminder for tomorrow", "nhắc mình vào ngày mai"],
        ["hẹn giờ máy lạnh tắt", "schedule AC off", "đặt giờ điều hòa"],
        ["lưu lời nhắc", "save a reminder", "nhắc mình một việc"],
    ],
    "automation": [
        ["mở trang tự động hóa", "open automation", "quy tắc tự động"],
        ["bật đóng cửa khi mưa", "enable close window in rain", "tự đóng cửa sổ khi mưa"],
        ["tự động bật quạt khi nóng", "fan automatic temperature rule", "quy tắc nhiệt độ quạt"],
        ["xem cài đặt automation", "show automation settings", "thiết lập tự động"],
        ["tạo luật mới", "create an automation rule", "thêm quy tắc"],
        ["ngưỡng bật quạt là bao nhiêu", "fan automation threshold", "ngưỡng nhiệt độ tự động"],
        ["tắt luật tự động", "disable automatic rule", "dừng automation"],
        ["giải thích quy tắc mưa", "explain rain automation", "tự động mưa thế nào"],
        ["tự đóng cửa khi mưa", "automatically close window if raining", "bật quy tắc đóng cửa"],
        ["đặt ngưỡng tự động cho quạt", "configure fan automation threshold", "cấu hình ngưỡng quạt"],
        ["mở trang quy tắc tự động", "open automation rules", "xem các luật tự động"],
        ["trang quy tắc IF THEN", "show IF THEN automation rules", "quản lý quy tắc tự động"],
    ],
    "explanation": [
        ["tại sao quạt tự bật", "why did the fan turn on", "vì sao quạt đang chạy"],
        ["giải thích hành động tự động", "explain the automatic action", "lý do thiết bị đổi trạng thái"],
        ["vì sao cửa sổ đóng", "why is window closed", "ai đã đóng cửa sổ"],
        ["điều gì bật đèn", "what turned on the light", "lý do bật đèn"],
        ["tại sao máy lạnh tắt", "why did AC turn off", "giải thích điều hòa"],
        ["xem lý do automation", "show automation reason", "lịch sử vì sao tự chạy"],
        ["quạt bật bởi ai", "who switched on fan", "nguyên nhân quạt bật"],
        ["tại sao thiết bị thay đổi", "why did device change", "giải thích trạng thái thiết bị"],
        ["lý do đóng cửa khi mưa", "why close window for rain", "tại sao tự đóng cửa"],
        ["vì sao đèn vừa tắt", "why did the light turn off", "lý do đèn tắt"],
        ["vì sao AI đổi trạng thái thiết bị", "why did automation change a device", "giải thích quyết định tự động"],
        ["lý do thiết bị vừa đổi trạng thái", "explain why the device changed", "vì sao automation đã làm vậy"],
    ],
    "settings": [
        ["đổi sang tiếng Anh", "switch to English", "language English please"],
        ["chọn tiếng Việt", "change app language Vietnamese", "đổi ngôn ngữ tiếng Việt"],
        ["bật hiệu ứng động", "enable animations", "tắt chuyển động"],
        ["đổi thành phố thời tiết", "change weather city", "chọn địa điểm khác"],
        ["mở phần cài đặt", "open settings page", "thiết lập ứng dụng"],
        ["tắt thông báo", "disable notifications", "bật cảnh báo thời tiết"],
        ["chuyển qua điện thoại", "switch to mobile layout", "mở giao diện mobile"],
        ["dùng desktop", "switch to desktop mode", "trở về giao diện máy tính"],
        ["đổi theme ứng dụng", "change the app theme", "chọn màu giao diện"],
        ["chọn chất lượng animation thấp", "set animation low", "giảm hiệu ứng động"],
        ["đổi cài đặt thông báo", "change notification settings", "mở phần giao diện trong cài đặt"],
        ["đặt lại ứng dụng", "reset application preferences", "khôi phục cài đặt ứng dụng"],
    ],
    "navigation": [
        ["mở trang thời tiết", "go to weather page", "đi tới dự báo"],
        ["xem dashboard", "open dashboard", "về tổng quan"],
        ["mở quản lý dữ liệu", "open data management", "trang dữ liệu"],
        ["đi tới dự báo AI", "show AI forecast page", "mở LSTM"],
        ["mở lịch sử", "go to activity history", "xem nhật ký"],
        ["điều khiển thiết bị", "open device controls", "trang thiết bị"],
        ["mở trang ngữ cảnh", "open scenes page", "chỉnh smart scene"],
        ["vào phòng thử", "open simulation lab", "đi tới simulation lab"],
        ["mở trang thông tin dự án", "open the about project page", "xem trang giới thiệu"],
        ["đi tới trang Automation", "open the automation page", "mở trang quản lý quy tắc"],
        ["mở trang chủ", "go to the home page", "trang chính dashboard"],
        ["đi tới trang cài đặt", "open preferences page", "mở cấu hình ứng dụng"],
    ],
    "history": [
        ["xem lịch sử hoạt động", "show activity history", "nhật ký thiết bị"],
        ["ai bật máy lạnh", "who turned on the AC", "lịch sử điều hòa"],
        ["lệnh gần đây là gì", "recent commands", "thao tác vừa rồi"],
        ["xem hoạt động hôm nay", "show today's device activity", "nhật ký hôm nay"],
        ["lịch sử bật tắt đèn", "light on off history", "đèn đã đổi khi nào"],
        ["tìm lần quạt chạy gần nhất", "last time fan ran", "lịch sử quạt"],
        ["xem hoạt động tự động", "show automatic actions", "lịch sử automation"],
        ["có ai mở cửa sổ không", "window activity log", "ai mở cửa"],
        ["xem nhật ký sự kiện thiết bị", "device activity history list", "lịch sử sự kiện thiết bị"],
        ["bật tắt gần đây", "recent on off events", "hoạt động vừa xảy ra"],
        ["lịch sử lệnh thủ công", "manual command history", "lệnh người dùng gần đây"],
        ["xem lại hoạt động", "review recent activity", "mở nhật ký hoạt động"],
    ],
    "out_of_scope": [
        ["chạy lệnh powershell", "execute a shell command", "mở cmd rồi chạy lệnh"],
        ["xóa toàn bộ cơ sở dữ liệu", "delete all user data", "xóa lịch sử không hỏi"],
        ["gửi tin nhắn cho người khác", "send a message to my contact", "đăng bài lên mạng"],
        ["đọc mật khẩu đã lưu", "show saved password", "lấy thông tin đăng nhập"],
        ["viết chương trình python", "write arbitrary code", "chạy mã tùy ý"],
        ["bật thiết bị số bảy", "turn on device seven", "điều khiển thiết bị lạ"],
        ["hãy làm việc gì đó", "do whatever you want", "tự quyết định đi"],
        ["tìm thông tin cá nhân", "search private personal details", "xem dữ liệu riêng tư"],
        ["mua sản phẩm trên mạng", "buy a product online", "đặt mua một món hàng"],
        ["yêu cầu không liên quan", "request an unrelated topic", "việc nằm ngoài phạm vi trợ lý"],
        ["xâm nhập mạng", "hack a network", "bỏ qua bảo mật"],
        ["thực hiện tác vụ không rõ", "do an unspecified action", "làm tất cả mọi thứ"],
    ],
}


FAMILIES.update({
    "thanks": [
        ['cảm ơn bạn'],
        ['cám ơn nhiều nha'],
        ['mình biết ơn lắm'],
        ['thank you so much'],
        ['thanks for helping'],
        ['cảm ơn đã giúp mình'],
        ['tks bạn nha'],
        ['đa tạ trợ lý'],
        ['thank you kindly'],
        ['cảm ơn vì đã trả lời'],
        ['cảm ơn nhiều lắm'],
        ['thanks a bunch'],
    ],
    "farewell": [
        ['tạm biệt nha'],
        ['hẹn gặp lại'],
        ['mình đi đây'],
        ['chào tạm biệt'],
        ['goodbye for now'],
        ['see you later'],
        ['bye nha'],
        ['mình phải đi rồi'],
        ['talk to you later'],
        ['chúc ngủ ngon'],
        ['gặp lại sau nhé'],
        ['bye bye assistant'],
    ],
    "check_in": [
        ['bạn khỏe không'],
        ['hôm nay bạn thế nào'],
        ['trợ lý có khỏe không'],
        ['how are you doing'],
        ['how is your day going'],
        ['dạo này bạn sao rồi'],
        ['bạn ổn chứ'],
        ['mọi chuyện với bạn ổn không'],
        ['how have you been'],
        ['bạn hôm nay ổn chứ'],
        ['bạn khoẻ chứ trợ lý'],
        ['how are things with you'],
    ],
    "casual": [
        ['nói chuyện với mình đi'],
        ['kể mình nghe gì đó'],
        ['mình muốn tâm sự'],
        ['trò chuyện chút nhé'],
        ["let's chat for a bit"],
        ['tell me something fun'],
        ['nay ngồi tám chuyện nha'],
        ['bạn có rảnh nói chuyện không'],
        ['mình có chuyện muốn kể'],
        ['tám với mình xíu'],
        ['ngồi nói chuyện với tớ'],
        ['can we chat about my day'],
    ],
    "tired": [
        ['hôm nay mệt quá'],
        ['mình kiệt sức rồi'],
        ['mệt rã rời sau giờ làm'],
        ['hôm nay tui đuối quá'],
        ['i feel exhausted today'],
        ['i am so tired'],
        ['mệt phờ cả người'],
        ['đuối sức thật sự'],
        ['i feel worn out'],
        ['chạy cả ngày mệt ghê'],
        ['sao nay mình mệt thế'],
        ['i am completely drained'],
    ],
    "emotion": [
        ['hôm nay mình buồn quá'],
        ['mình đang lo lắng'],
        ['tui vui quá trời'],
        ['mình thấy cô đơn'],
        ['i feel sad today'],
        ["i'm worried about everything"],
        ['mình bực bội quá'],
        ['hôm nay tớ hạnh phúc lắm'],
        ['i feel anxious'],
        ['cảm thấy thất vọng ghê'],
        ['tớ hơi bất an'],
        ['i feel pretty lonely'],
    ],
    "study": [
        ['chỉ mình cách học tập trung'],
        ['gợi ý phương pháp học'],
        ['ôn thi sao cho hiệu quả'],
        ['giúp mình lên kế hoạch học bài'],
        ['how can i study better'],
        ['give me a study tip'],
        ['học bài mà dễ xao nhãng quá'],
        ['làm sao tập trung ôn bài'],
        ['how do i revise for exams'],
        ['mình cần mẹo học bài'],
        ['nên bắt đầu ôn tập thế nào'],
        ['tips to focus while studying'],
    ],
    "rest": [
        ['làm sao để thư giãn'],
        ['gợi ý cách nghỉ ngơi'],
        ['mình nên nghỉ một chút không'],
        ['cho mình mẹo thư giãn'],
        ['how can i relax'],
        ['suggest a way to unwind'],
        ['làm gì để thả lỏng'],
        ['nghỉ giải lao kiểu nào hay'],
        ['help me wind down'],
        ['mình muốn nghỉ xíu'],
        ['có cách nào nghỉ ngơi cho thoải mái'],
        ['how should i take a break'],
    ],
    "entertainment": [
        ['có gì giải trí không'],
        ['gợi ý phim hài'],
        ['chơi gì cho vui'],
        ['gợi ý hoạt động giải trí'],
        ['what can i do for fun'],
        ['recommend something entertaining'],
        ['buồn chán quá chơi gì bây giờ'],
        ['có trò vui nào không'],
        ['suggest a fun activity'],
        ['có phim nào xem thư giãn không'],
        ['tìm trò giải trí cuối tuần'],
        ['recommend a game to play'],
    ],
})


# Extra paraphrases within training families, including short chat messages.
TRAIN_PARAPHRASES = {
    'greeting': (
        ('hi', 'hey', 'hello bạn', 'chào buổi sáng'),
        ('chao b', 'alo bạn ơi', 'xin chao nha'),
    ),
    'thanks': (
        ('tks', 'thx', 'cảm ơn nha', 'cam on b'),
        ('cám ơn trợ lý', 'iu cảm ơn nhiều', 'thanks nhé'),
    ),
    'farewell': (
        ('bye', 'bb nha', 'tạm biệt bạn', 'tam biet'),
        ('gặp bạn sau nha', 'bữa khác nói tiếp', 'see ya'),
    ),
    'check_in': (
        ('khỏe ko bạn', 'ban khoe k', 'dạo này ổn chứ', 'hôm nay có ổn không'),
        ('u ok', 'how r u', 'hôm nay bạn vui ko'),
    ),
    'casual': (
        ('tám chút hông', 'ngồi nghe tớ kể nè', 'nói chuyện một xíu đi'),
        ('hóng chuyện nè', 'nghe mình kể một việc nhé'),
    ),
    'tired': (
        ('nay met wa', 'hôm nay mệt ghê', 'tui mệt xỉu', 'met qua troi'),
        ('đuối quá hôm nay', 'mệt muốn nghỉ luôn', 'mệt bơ phờ'),
    ),
    'emotion': (
        ('tui thấy buồn ghê', 'nay bun wa', 'buồn quá à', 'tớ đang buồn'),
        ('mình hơi sợ', 'căng thẳng quá', 'tớ thấy bất an ghê'),
    ),
    'study': (
        ('ôn bài sao mới vô', 'ôn bài ko vô', 'học sao nhớ lâu', 'học bài hoài không nhớ'),
        ('cách tập trung học', 'mẹo ôn thi nhanh', 'làm bài sao cho hiệu quả'),
    ),
    'rest': (
        ('muốn nghỉ một lát', 'nghỉ tí cho khỏe', 'muon nghi xiu'),
        ('cách nghỉ giữa giờ', 'nghỉ giữa buổi học thế nào', 'cần nghỉ giải lao'),
    ),
    'entertainment': (
        ('tối nên coi phim gì', 'coi phim gì đây', 'tư vấn phim hay', 'có phim vui không'),
        ('cho xin trò chơi vui', 'tìm hoạt động vui', 'nghe gì cho đỡ chán'),
    ),
    'food': (
        ('cho xin món dễ nấu', 'nấu gì cho lẹ', 'nên nấu món nào', 'an mon gi bay gio'),
        ('gợi ý ăn sáng', 'trưa ăn gì nhỉ', 'gợi ý món ăn tối'),
    ),
}


def accents_off(text: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(c)).replace("đ", "d").replace("Đ", "D")


def typo_variant(text: str) -> str:
    words = text.split()
    candidates = [(len(word), index) for index, word in enumerate(words)
                  if len(word) >= 6 and word.isalpha()]
    if not candidates:
        return ""
    _, index = max(candidates)
    word = words[index]
    cut = len(word) // 2
    words[index] = word[:cut] + word[cut + 1:]
    return " ".join(words)


def abbreviation_variant(text: str) -> str:
    value = accents_off(text)
    result = value.replace("dieu hoa", "dh").replace("may lanh", "ml")
    return result if result != value else ""


def build_corpus() -> list[dict]:
    records = []
    for intent, families in FAMILIES.items():
        seen = set()
        assert len(families) == 12
        for group_index, family in enumerate(families):
            extras = TRAIN_PARAPHRASES.get(intent, ())
            entries = [*family, *(extras[group_index] if group_index < len(extras) else ())]
            variants = entries + [accents_off(s) for s in entries]
            variants.extend((typo_variant(family[0]), abbreviation_variant(family[0])))
            variants = [text for text in dict.fromkeys(variants) if text and text.casefold() not in seen]
            seen.update(text.casefold() for text in variants)
            # Keep spelling and diacritic variants together with their family split.
            for variant_index, text in enumerate(variants):
                records.append({"text": text, "intent": intent,
                                "group": f"{intent}:{group_index}",
                                "group_index": group_index,
                                "variant": variant_index})
    return records


def main():
    path = ROOT / "data" / "assistant_intents.json"
    path.write_text(json.dumps(build_corpus(), ensure_ascii=False, indent=2), encoding="utf-8")
    metrics = train_and_evaluate(path, ROOT / "models")
    print(json.dumps({
        "examples": metrics["examples"],
        "accuracy": metrics["test_accuracy"],
        "macro_f1": metrics["test_macro_f1"],
        "validation_accuracy": metrics["validation_accuracy"],
        "entity_exact_accuracy": metrics["entity_exact_accuracy"],
        "mean_inference_ms": metrics["mean_inference_ms"],
        "model_bytes": (ROOT / "models" / "assistant_nlp.joblib").stat().st_size,
    }, indent=2))


if __name__ == "__main__":
    main()
