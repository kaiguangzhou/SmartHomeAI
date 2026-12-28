"""Strict local intents. No network access, hardware or generated telemetry."""
from datetime import timedelta
import re
import sqlite3
from PyQt5.QtCore import QObject, pyqtSignal
from core.pixel_room import normalize
from core.climate import stamp
from core.sky import VN, local_time, group
from ai.assistant_nlp import AssistantNLP


class Assistant(QObject):
    notice = pyqtSignal(str)

    def __init__(self, ctrl):
        super().__init__(ctrl)
        self.ctrl = ctrl
        self.jobs = []
        self.messages = []
        self.intent_model = AssistantNLP()
        self.context = {}
        self.response_positions = {}
        self.action_registry = {
            "greeting": self._greeting,
            "food": self._chat,
            **dict.fromkeys(("thanks", "farewell", "check_in", "casual", "tired",
                             "emotion", "study", "rest", "entertainment"), self._chat),
            "device_control": self._device_control,
            "multi_control": self._device_control,
            "device_state": self._device_state,
            "weather_current": lambda text, now, info: self._weather("current", now, text),
            "weather_today": lambda text, now, info: self._weather("today", now, text),
            "weather_tomorrow": lambda text, now, info: self._weather("tomorrow", now, text),
            "rain_timing": lambda text, now, info: self._weather("rain", now, text),
            "umbrella_advice": lambda text, now, info: self._weather("umbrella", now, text),
            "laundry_advice": lambda text, now, info: self._weather("laundry", now, text),
            "lstm_forecast": lambda text, now, info: self._weather("lstm", now, text),
            "scene": self._scene,
            "room_mode": self._room_mode,
            "automation": self._automation,
            "reminder": self._reminder,
            "explanation": self._explanation,
            "settings": self._settings,
            "navigation": self._navigation,
            "history": self._history,
        }
        self.last_rain = None
        ctrl.climate.weatherUpdated.connect(self.rain_alert)
        ctrl.tick.connect(self.check)

    def rain_alert(self):
        from datetime import datetime
        now = datetime.now(VN)
        for row in self.ctrl.climate.weather.get("forecast",[]):
            when = local_time(row.get("Timestamp"))
            if when and now<when<=now+timedelta(hours=3) and group(row.get("WeatherCode")) in ("rain","storm"):
                key = self.ctrl.climate.city,when
                if self.last_rain!=key and self.ctrl.notifications:
                    self.last_rain = key
                    self.notice.emit(self.ctrl.room.tr_text("Rain expected · ","Dự báo mưa · ")+when.strftime("%H:%M"))
                break

    def check(self, now):
        while self.jobs and self.jobs[0][0] <= now:
            _, command, text = self.jobs.pop(0)
            if not command:
                self.notice.emit("⏰ " + text)
                continue
            tr = self.ctrl.room.tr_text
            self.notice.emit(tr("Scheduled action completed.", "Đã thực hiện lệnh hẹn giờ.")
                             if self.ctrl.room.command(text)
                             else tr("Scheduled action failed.", "Lệnh hẹn giờ chưa thực hiện được."))

    def classify(self, text):
        result = self.intent_model.predict(text)
        words = normalize(text)
        entities = result["entities"]
        if re.search(r"\b(?:in|sau)\s+\d{1,4}\s+(?:minutes?|hours?|phut|gio)\b", words) or re.search(
                r"\b(?:at|luc)\s+(?:[01]?\d|2[0-3]):[0-5]\d\b", words):
            result.update(intent="reminder", confidence=1.0)
        elif re.search(r"(?:dat nguong|set thresholds)\b", words) or (
                ("mua" in words or "rain" in words) and
                any(term in words for term in ("dong cua", "close window", "rain rule"))):
            result.update(intent="automation", confidence=1.0)
        elif entities["devices"] and self._explicit(words) and re.search(
                r"(?:\b(?:va|roi|then|and|nhung|but)\b|[,;])", words):
            result.update(intent="multi_control", confidence=1.0)
        elif re.search(
                r"\b(?:powershell|cmd|shell|hack|xam nhap|arbitrary code|python script|"
                r"purchase|mua do truc tuyen|delete all|xoa toan bo du lieu)\b", words):
            result.update(intent="out_of_scope", confidence=1.0)
        elif any(term in words for term in ("chart", "graph", "bieudo", "do thi")):
            result.update(intent="navigation", confidence=1.0)
        elif any(term in words for term in ("lich su", "nhat ky", "history", "activity log")) and not any(
                term in words for term in ("why", "tai sao", "vi sao", "ly do")):
            result.update(intent="history", confidence=1.0)
        elif any(term in words for term in ("background", "room image", "hinh nen", "anh phong")):
            result.update(intent="room_mode", confidence=1.0)
        elif re.search(r"\b(?:notifications?|thong bao|language|ngon ngu|tieng anh|tieng viet|"
                       r"desktop|mobile|animation|chuyen dong|hieu ung|theme|city|thanh pho)\b", words):
            result.update(intent="settings", confidence=1.0)
        elif any(term in words for term in ("umbrella", "brolly", "mang o", "mang du", "ao mua")):
            result.update(intent="umbrella_advice", confidence=1.0)
        elif any(term in words for term in ("laundry", "phoi do", "phoi quan ao", "quan ao ngoai troi")):
            result.update(intent="laundry_advice", confidence=1.0)
        elif re.search(r"\b(?:mua|rain)\b", words) and (
                "mưa" in text.casefold() or re.search(
                    r"\b(?:rain|gio|chieu|toi nay|hom nay|mai|co mua|du bao)\b", words)):
            result.update(intent="rain_timing", confidence=1.0)
        elif re.search(r"\b(?:lstm|mo hinh)\b", words) and not self._page_request(words):
            result.update(intent="lstm_forecast", confidence=1.0)
        elif re.search(r"\b(?:weather|thoi tiet|du bao|forecast|nhiet do|do am|humidity|temperature)\b", words):
            if self._page_request(words):
                result.update(intent="navigation", confidence=1.0)
            elif re.search(r"\b(?:tomorrow|ngay mai|mai)\b", words):
                result.update(intent="weather_tomorrow", confidence=1.0)
            elif re.search(r"\b(?:today|hom nay|chieu|toi nay|tonight)\b", words):
                result.update(intent="weather_today", confidence=1.0)
            else:
                result.update(intent="weather_current", confidence=1.0)
        if result["intent"] == "out_of_scope" and result["confidence"] == 1.0:
            return result
        if self._page_request(words):
            result.update(intent="navigation", confidence=1.0)
        elif entities["city"] and re.match(r"^(?:doi|chuyen|change|set|switch)\b", words):
            result.update(intent="settings", confidence=1.0)
        elif re.search(r"\b(?:pixel room|phong pixel|phong tu dong|phong tuy chinh)\b", words):
            result.update(intent="room_mode", confidence=1.0)
        elif re.search(r"\b(?:automation|tu dong hoa|goi y ai|ai recommendation|rain rule|luat mua|quy tac mua)\b", words):
            result.update(intent="automation", confidence=1.0)
        elif self._explicit(words) and (entities["scenes"] or re.search(r"\b(?:scene|ngu canh)\b", words)):
            result.update(intent="scene", confidence=1.0)
        elif self.ctrl.room.command(text, validate=True):
            result.update(intent="device_control", confidence=1.0)
        return result

    @staticmethod
    def _page_request(words):
        return bool(re.match(r"^(?:mo trang|mo muc|vao trang|open (?:the )?page|go to|show (?:the )?page)\b", words))

    @staticmethod
    def _explicit(words):
        return bool(re.match(
            r"^(?:(?:hay|lam on|giup toi|please|could you|can you|ban oi) )*"
            r"(?:bat|tat|mo|dong|chuyen|doi|dat|kich hoat|dung|dung lai|tu dong|ngat|khoi dong|huy|stop|start|"
            r"enable|disable|activate|turn|switch|open|close|set|change|use)\b", words))

    def _varied(self, topic, *options):
        position = self.response_positions.get(topic, 0)
        self.response_positions[topic] = (position + 1) % len(options)
        return self.ctrl.room.tr_text(*options[position])

    def _greeting(self, text, now, info):
        return self._varied("greeting", ("Hi! How's your day going?", "Chào bạn! Hôm nay bạn thế nào?"),
                            ("Hey! What’s on your mind?", "Chào bạn! Bạn đang nghĩ gì thế?"))

    def _chat(self, text, now, info):
        intent = info["intent"]
        if intent in ("tired", "rest"):
            self.context["offer"] = "Thư giãn"
            return self._varied("rest",
                ("Sounds like you could use a break. Want me to turn on the Relax scene?",
                 "Có vẻ bạn cần nghỉ một chút. Mình bật ngữ cảnh Thư giãn cho bạn nhé?"),
                ("Take a moment to breathe or drink some water. Shall I switch to Relax?",
                 "Bạn thử hít thở chậm hoặc uống chút nước nhé. Mình chuyển sang Thư giãn chứ?"))
        replies = {
            "thanks": (("Glad I could help!", "Mình vui vì giúp được bạn!"),
                       ("Anytime!", "Có gì cứ gọi mình nhé!")),
            "farewell": (("See you later!", "Hẹn gặp lại bạn!"),
                         ("Take care!", "Chúc bạn một ngày vui nhé!")),
            "check_in": (("I'm ready to help. How are you doing?", "Mình sẵn sàng giúp bạn. Bạn dạo này thế nào?"),
                         ("I'm here with you. How has your day been?", "Mình đây. Hôm nay của bạn thế nào?")),
            "casual": (("Tell me a little more about that.", "Bạn kể thêm chút được không?"),
                       ("I'm listening. What happened next?", "Mình nghe đây. Rồi sao nữa?")),
            "emotion": (("Want to talk about what happened?", "Bạn muốn kể thêm về chuyện vừa xảy ra không?"),
                        ("How are you feeling about it now?", "Bây giờ bạn thấy thế nào về chuyện đó?")),
            "food": (("How about chicken rice or noodle soup? Want something light?",
                      "Cơm gà hoặc phở thì sao? Bạn muốn ăn nhẹ hơn không?"),
                     ("Soup or a bánh mì could work. What do you have on hand?",
                      "Cháo hoặc bánh mì cũng được. Bạn đang có nguyên liệu gì?")),
            "study": (("Try one 25-minute study block, then take a short break. What are you studying?",
                       "Thử học tập trung 25 phút rồi nghỉ ngắn nhé. Bạn đang học môn gì?"),
                      ("Pick one task and write down the first step.", "Chọn một việc và viết ra bước đầu tiên nhé.")),
            "entertainment": (("Want a short comedy or a quick puzzle?", "Bạn thích xem hài ngắn hay chơi giải đố?"),
                              ("A short walk or a favorite podcast might be fun.",
                               "Đi dạo một chút hoặc nghe podcast yêu thích cũng vui đấy.")),
        }
        return self._varied(intent, *replies[intent])

    def _device_control(self, text, now, info):
        return self._apply_commands(text)

    def _apply_commands(self, text):
        tr, room = self.ctrl.room.tr_text, self.ctrl.room
        commands = []
        prefix = ""
        for part in re.split(r"[,;]\s*|\s+(?:va|roi|then|and|nhung|but)\s+", normalize(text)):
            words = normalize(part).strip(" .!?")
            if not words or AssistantNLP.entities(part)["negated"]:
                continue
            words = re.sub(r"^(?:khoi dong|start) ", "turn on ", words)
            words = re.sub(r"^(?:ngat|stop) ", "turn off ", words)
            if not room.command(words, validate=True):
                words = prefix + words
                if not prefix or not room.command(words, validate=True):
                    return tr("Which device should I control, and should I turn it on or off?",
                              "Bạn muốn mình bật hay tắt thiết bị nào?")
            match = re.search(r"\b((?:(?:turn|switch) )?(?:on|off)|bat|tat|mo|dong|open|close) ", words)
            prefix = match.group(1) + " " if match else ""
            commands.append(words)
        if not commands:
            return tr("I've left the devices as requested.", "Mình giữ nguyên trạng thái thiết bị nhé.")
        for command in commands:
            if not room.command(command):
                return tr("A device command failed. Check the device states.",
                          "Có lệnh chưa thực hiện được. Bạn kiểm tra trạng thái thiết bị nhé.")
        self.context["devices"] = list(dict.fromkeys(
            device for command in commands for device in AssistantNLP.entities(command)["devices"]))
        return tr("Done.", "Đã thực hiện.")

    def _device_state(self, text, now, info):
        tr, manager = self.ctrl.room.tr_text, self.ctrl.manager
        requested = info["entities"]["devices"]
        devices = [manager.devices[i] for i in manager.devices
                   if not requested or manager.devices[i].icon in requested]
        if not devices:
            return tr("No matching device.", "Không tìm thấy thiết bị phù hợp.")
        return " · ".join(f"{tr(d.name, {'Smart Fan':'Quạt','Air Conditioner':'Máy lạnh','Smart Light':'Đèn','Smart Window':'Cửa sổ'}.get(d.name,d.name))}: "
                         f"{tr(d.status, {'ON':'BẬT','OFF':'TẮT','OPEN':'MỞ','CLOSED':'ĐÓNG'}[d.status])}"
                         for d in devices)

    def _weather_rows(self, day, now, daypart=None):
        rows = self.ctrl.climate.weather.get("forecast", [])
        result = []
        for row in rows:
            timestamp = local_time(row.get("Timestamp"))
            in_period = (daypart is None or
                         (12 <= timestamp.hour < 18 if daypart == "afternoon" else
                          18 <= timestamp.hour < 24)) if timestamp else False
            if timestamp and timestamp.date() == day and timestamp + timedelta(hours=1) > now and in_period:
                result.append((timestamp, row))
        return sorted(result, key=lambda item: item[0])

    def _weather(self, kind, now, text=""):
        from datetime import timedelta
        from core.climate import stamp

        from core.climate import CITIES, CITY_NAMES_VI
        tr, climate = self.ctrl.room.tr_text, self.ctrl.climate
        city = tr(climate.city[0], CITY_NAMES_VI[CITIES.index(climate.city)]) if climate.city in CITIES else climate.city[0]
        requested_city = AssistantNLP.entities(text)["city"]
        if requested_city and requested_city != climate.city[0]:
            return tr(f"The weather view is set to {climate.city[0]}. Switch the weather city to see {requested_city}.",
                      f"Ứng dụng đang xem thời tiết {climate.city[0]}. Bạn có thể đổi vị trí sang {requested_city}.")
        cached = climate.api_state != "Online" or climate.source_label == "Cached weather"
        update = climate.weather.get("updated")
        suffix = (tr(" Cached data updated ", " Dữ liệu lưu, cập nhật lúc ") +
                  stamp(update, "%d/%m %H:%M") if cached and update else
                  tr(" Cached data", " Dữ liệu lưu") if cached else "")
        if kind == "lstm":
            prediction = climate.prediction
            if not prediction or prediction.get("Temperature") is None:
                return tr("LSTM forecast is unavailable.",
                          "Chưa có dự báo LSTM.")
            return (f"LSTM · {stamp(prediction.get('target_time'))} · "
                    f"{prediction['Temperature']:.1f} °C · {prediction.get('Humidity', '—')} %")
        day = now.date()
        words = normalize(text)
        if kind == "tomorrow" or "tomorrow" in words or "ngay mai" in words or re.search(r"\bmai\b", words):
            day += timedelta(days=1)
        daypart = ("afternoon" if any(word in words for word in ("afternoon", "chieu")) else
                   "evening" if any(word in words for word in ("evening", "tonight", "toi nay", "dem nay")) else None)
        if kind == "current":
            row = climate.source_row
            if not row or row.get("Temperature") is None:
                return tr("No weather data is available.", "Chưa có dữ liệu thời tiết.")
            humidity, wind = row.get("Humidity"), row.get("WindSpeed")
            current_code = row.get("WeatherCode")
            current_kind = group(current_code)
            current_text = {
                "clear": tr("Clear", "Trời quang"),
                "cloudy": tr("Cloudy", "Có mây"),
                "rain": tr("Rain", "Mưa"),
                "storm": tr("Storm", "Giông"),
                "unknown": tr("Unknown", "Chưa rõ"),
            }[current_kind]
            return (f"{city} · {current_text} · {row['Temperature']:.1f} °C"
                    f" · {humidity if humidity is not None else '—'} %RH"
                    f" · {wind if wind is not None else '—'} km/h"
                    f" · {stamp(row.get('Timestamp'))}{suffix}")
        rows = self._weather_rows(day, now, daypart)
        if not rows:
            return tr("No hourly forecast is cached for that period.",
                      "Không có dự báo theo giờ cho khoảng thời gian này.")
        temps = [row["Temperature"] for _, row in rows if row.get("Temperature") is not None]
        chances = [row["RainProbability"] for _, row in rows
                   if row.get("RainProbability") is not None]
        wet = [(time, row) for time, row in rows
               if ((row.get("RainProbability") is not None and row["RainProbability"] >= 35)
                   or ((row.get("Rain") or 0) + (row.get("Showers") or 0) > 0)
                   or group(row.get("WeatherCode")) in ("rain", "storm"))]
        source = " · Open-Meteo" + suffix
        peak_text = (f" · {tr('Peak rain chance ', 'Xác suất mưa cao nhất ')}{max(chances):.0f}%"
                     if chances else "")
        if not chances and not wet and not any(
                row.get("Rain") is not None or group(row.get("WeatherCode")) != "unknown"
                for _, row in rows):
            if kind in ("rain", "umbrella", "laundry"):
                return tr("Rain data is unavailable for that period.",
                          "Khoảng thời gian này chưa có dữ liệu mưa.") + source
        if kind == "rain":
            if not wet:
                return (f"{city} · " + tr("The hourly forecast shows no rain signal in the available period.",
                           "Dự báo theo giờ chưa ghi nhận tín hiệu mưa trong khoảng có dữ liệu.")
                        + peak_text + source)
            windows = []
            for hour, _ in wet:
                if windows and hour - windows[-1][1] == timedelta(hours=1):
                    windows[-1] = (windows[-1][0], hour)
                else:
                    windows.append((hour, hour))
            times = ", ".join(f"{start:%H:%M}–{end:%H:%M}" if start != end else f"{start:%H:%M}"
                              for start, end in windows)
            return (f"{city} · {tr('Rain expected around ', 'Dự kiến mưa khoảng ')}"
                    f"{times} ({day:%d/%m}){peak_text}{source}")
        if kind == "umbrella":
            if not chances:
                return tr("Rain probability isn't available, so I can't assess the umbrella.",
                          "Chưa có xác suất mưa để đánh giá việc mang ô.") + suffix
            peak = max(chances)
            recommendation = tr("Bring an umbrella.", "Nên mang ô.") if peak >= 40 or wet else tr(
                "An umbrella is probably unnecessary.", "Có lẽ chưa cần mang ô.")
            return f"{city} · {recommendation} {tr('Peak rain chance ', 'Xác suất mưa cao nhất ')}{peak:.0f}%{source}"
        if kind == "laundry":
            if not chances:
                return tr("Rain probability isn't available for this forecast.",
                          "Dự báo chưa có xác suất mưa để xem xét phơi đồ.") + suffix
            peak = max(chances)
            advice = tr("Avoid leaving laundry outside.", "Không nên để đồ phơi ngoài trời.") if peak >= 40 or wet else tr(
                "The forecast looks suitable for drying laundry.", "Dự báo khá phù hợp để phơi đồ.")
            return f"{city} · {advice} {tr('Peak rain chance ', 'Xác suất mưa cao nhất ')}{peak:.0f}%{source}"
        if not temps:
            return tr("Temperature forecast isn't available.", "Chưa có dự báo nhiệt độ.") + suffix
        period = tr("Tomorrow", "Ngày mai") if day != now.date() else tr("Today", "Hôm nay")
        result = f"{city} · {period} · {min(temps):.1f}–{max(temps):.1f} °C"
        if chances:
            result += f" · {tr('Peak rain chance ', 'Xác suất mưa cao nhất ')}{max(chances):.0f}%"
        if wet:
            result += f" · {tr('Rain around ', 'Có thể mưa khoảng ')}{wet[0][0]:%H:%M}"
        return result + source

    def _scene(self, text, now, info):
        from core.scenes import NAMES
        words = normalize(text)
        tr = self.ctrl.room.tr_text
        names_en = ("Study", "Sleep", "Relax", "Away", "Custom")
        for index, name in enumerate(NAMES):
            aliases = (normalize(name), names_en[index].lower())
            if any(re.search(r"\b" + re.escape(alias) + r"\b", words) for alias in aliases):
                ok = self.ctrl.scenes.activate(index)
                return (tr(f"{names_en[index]} scene is on.", f"Đã bật ngữ cảnh {name}.")
                        if ok else tr("Scene action failed. Check the device states.",
                                      "Ngữ cảnh chưa áp dụng xong. Bạn kiểm tra trạng thái thiết bị nhé."))
        return self.ctrl.room.tr_text("Which scene should I use?",
                                      "Bạn muốn dùng ngữ cảnh nào?")

    def _room_mode(self, text, now, info):
        words = normalize(text)
        room, tr = self.ctrl.room, self.ctrl.room.tr_text
        aliases = {
            "rain_night": ("rain night", "rainy night", "mua dem", "mua ban dem"),
            "day": ("day", "ban ngay"), "sunny": ("sunny", "nang"),
            "rain": ("rain", "mua"), "night": ("night", "ban dem", "dem"),
            "fog": ("fog", "suong mu"), "sunrise": ("sunrise", "binh minh"),
            "sunset": ("sunset", "hoang hon"),
        }
        selected = next((scene for scene, terms in aliases.items() if any(
            re.search(r"\b" + re.escape(term) + r"\b", words) for term in terms)), None)
        if not self._explicit(words):
            return tr(f"Pixel Room is in {room.mode} mode.",
                      "Phòng Pixel đang " + ("theo thời tiết." if room.mode == "auto" else "ở chế độ tùy chỉnh."))
        if re.search(r"\b(?:auto|tu dong|weather)\b", words):
            ok = room.select_auto()
            message = tr("Pixel Room now follows the weather.", "Phòng Pixel đã chuyển sang tự động theo thời tiết.")
        elif selected or re.search(r"\b(?:custom|tuy chinh)\b", words):
            ok = room.select_custom(selected)
            message = tr("Custom room scene saved.", "Đã lưu cảnh phòng tùy chỉnh.")
        else:
            return tr("Which room scene would you like?", "Bạn muốn chọn cảnh phòng nào?")
        return message if ok else tr("The room setting could not be saved.", "Chưa lưu được cài đặt phòng.")

    def _automation(self, text, now, info):
        words = normalize(text)
        tr, automation = self.ctrl.room.tr_text, self.ctrl.automation
        if (("mua" in words or "rain" in words) and
                any(k in words for k in ("cua so", "window")) and
                any(k in words for k in ("co nen", "should i", "can i"))):
            forecast = self._weather("rain", now, text)
            return tr("Forecast: ", "Theo dự báo: ") + forecast
        if re.search(r"\b(?:tat|disable|turn off) (?:che do )?(?:automation|tu dong hoa)\b", words):
            automation.select(0)
            return tr("Manual control is on.", "Đã chuyển sang điều khiển thủ công.")
        if any(k in words for k in ("goi y ai", "ai recommendation")) and self._explicit(words):
            automation.select(1)
            return tr("AI recommendations are on.", "Đã bật chế độ gợi ý AI.")
        if any(k in words for k in ("huy luat mua", "cancel rain rule", "disable rain rule")):
            automation.rain_rule = False
            automation.changed.emit()
            return tr("Rain rule cancelled.", "Đã hủy quy tắc mưa.")
        if (("mua" in words or "rain" in words) and
                any(k in words for k in ("cua", "window")) and
                (any(k in words for k in ("bat", "enable", "turn on", "tu dong", "automatically"))
                 or words in ("dong cua khi mua", "dong cua so khi mua",
                              "close window when it rains"))):
            automation.rain_rule = True
            automation.check_rain()
            automation.changed.emit()
            return tr("Rain rule enabled for this session.",
                      "Đã bật quy tắc đóng cửa khi mưa trong phiên này.")
        threshold = re.search(
            r"(?:dat nguong|set thresholds|nguong)\s+(?:quat|fan)\s+(\d{2})\s+(?:may lanh|dieu hoa|ac)\s+(\d{2})",
            words)
        if threshold:
            fan, ac = map(int, threshold.groups())
            if not 10 <= fan < ac <= 50:
                return tr("Set 10 ≤ fan < AC ≤ 50 °C.",
                          "Ngưỡng cần thỏa 10 ≤ quạt < máy lạnh ≤ 50 °C.")
            try:
                self.ctrl.log.put_many({"fan_limit": fan, "ac_limit": ac})
            except sqlite3.Error as error:
                return str(error)
            automation.rules = (fan, ac, automation.rules[2])
            automation.changed.emit()
            return tr("Thresholds saved; automation mode is unchanged.",
                      "Đã lưu ngưỡng; chế độ tự động được giữ nguyên.")
        if any(k in words for k in ("bat automation", "enable automation", "tu dong hoa")) and any(
                k in words for k in ("bat", "enable", "turn on", "auto control")):
            automation.select(2)
            return tr("Automatic control enabled.", "Đã bật điều khiển tự động.")
        self.ctrl.navigate(7)
        return tr("Opened automation rules.", "Đã mở trang quy tắc tự động.")

    def _reminder(self, text, now, info):
        words = normalize(text).strip(" .!?")
        tr = self.ctrl.room.tr_text
        after = re.fullmatch(
            r"(?:(?:nhac(?: toi)?|remind me) )?(?:sau|in) (\d{1,4}) (phut|minutes?|gio|hours?) (.+)",
            words)
        at = re.fullmatch(
            r"(?:(?:nhac(?: toi)?|remind me) )?(?:luc|at) ([01]?\d|2[0-3]):([0-5]\d) (.+)",
            words)
        if info["entities"]["negated"]:
            return tr("Okay, I won't schedule that.", "Ừ, mình sẽ không đặt lịch đó.")
        if not after and not at:
            return tr("Try: remind me in 5 minutes to drink water, or at 21:00 turn off the light.",
                      "Thử: nhắc sau 5 phút uống nước, hoặc lúc 21:00 tắt đèn.")
        if after:
            amount, unit, task = after.groups()
            due = now + timedelta(minutes=int(amount) * (60 if unit.startswith(("g", "h")) else 1))
        else:
            hour, minute, task = at.groups()
            due = now.replace(hour=int(hour), minute=int(minute), second=0, microsecond=0)
            if due <= now:
                due += timedelta(days=1)
        raw_task = re.search(
            r"(?:sau|in)\s+\d{1,4}\s+\S+\s+(.+)$|(?:lúc|luc|at)\s+\d{1,2}:\d{2}\s+(.+)$",
            text, re.IGNORECASE)
        if raw_task:
            task = next((part for part in raw_task.groups() if part), task)
        command = self.ctrl.room.command(task, validate=True)
        if not command and not any(k in words for k in ("nhac", "remind", "water", "uong nuoc")):
            return tr("I couldn't validate that scheduled device command.",
                      "Mình chưa xác thực được lệnh thiết bị đã hẹn.")
        self.jobs.append((due, command, task))
        self.jobs.sort(key=lambda job: job[0])
        return tr("Reminder saved for ", "Đã lưu nhắc nhở lúc ") + due.strftime("%d/%m %H:%M")

    def _explanation(self, text, now, info):
        words = normalize(text)
        for event in self.ctrl.log.recent(limit=100, source="Auto"):
            if any(k in words for k in (normalize(event.name),
                                        ("quat", "may lanh", "den", "cua")[event.device_id-1])):
                return event.name + " · " + event.reason
        return self.ctrl.room.tr_text("No matching automatic action.",
                                      "Chưa có thao tác tự động tương ứng.")

    def _settings(self, text, now, info):
        tr, ctrl = self.ctrl.room.tr_text, self.ctrl
        words = normalize(text)
        failed = tr("The setting could not be saved.", "Chưa lưu được cài đặt.")
        if not self._explicit(words) and not re.match(r"^(?:refresh|cap nhat|lam moi)\b", words):
            ctrl.navigate(5)
            return tr("Opened settings.", "Đã mở cài đặt.")
        if re.search(r"\b(?:tieng anh|english)\b", words):
            return "Language changed to English." if ctrl.room.save("language", "en") else failed
        if re.search(r"\b(?:tieng viet|vietnamese)\b", words):
            return "Đã chuyển sang tiếng Việt." if ctrl.room.save("language", "vi") else failed
        enabled = not bool(re.search(r"\b(?:tat|off|disable)\b", words))
        if "thong bao" in words or "notification" in words:
            return tr("Notification setting saved.", "Đã lưu cài đặt thông báo.") if ctrl.prefer(
                "notifications", enabled) else failed
        if any(k in words for k in ("animation", "chuyen dong", "hieu ung")):
            return tr("Animation setting saved.", "Đã lưu cài đặt chuyển động.") if ctrl.room.save(
                "animation", "on" if enabled else "off") else failed
        if any(k in words for k in ("mobile", "phone", "dien thoai")):
            ctrl.requestMode.emit(True)
            return tr("Switched to the phone layout.", "Đã chuyển sang giao diện điện thoại.")
        if any(k in words for k in ("desktop", "computer", "may tinh")):
            ctrl.requestMode.emit(False)
            return tr("Switched to the desktop layout.", "Đã chuyển sang giao diện máy tính.")
        if any(k in words for k in ("refresh", "lam moi", "cap nhat")) and any(
                k in words for k in ("weather", "thoi tiet", "forecast", "du bao")):
            if ctrl.climate.busy:
                return tr("A weather update is already running.", "Đang có một lần cập nhật thời tiết.")
            ctrl.climate.refresh()
            return tr("Weather refresh started.", "Đã bắt đầu cập nhật thời tiết.")
        if info["entities"]["city"]:
            from core.climate import CITIES
            city = next((item for item in CITIES if item[0] == info["entities"]["city"]), None)
            if city and not ctrl.climate.busy:
                ctrl.climate.configure(city, ctrl.climate.interval)
                return tr("Weather city updated.", "Đã đổi thành phố thời tiết.") if ctrl.climate.city == city else failed
        ctrl.navigate(5)
        return tr("Opened settings.", "Đã mở cài đặt.")

    def _navigation(self, text, now, info):
        words = normalize(text)
        pages = {
            "dashboard": 0, "tong quan": 0, "home": 0,
            "device": 1, "thiet bi": 1,
            "weather": 2, "thoi tiet": 2, "du bao": 2,
            "ai forecast": 3, "du bao ai": 3, "lstm": 3,
            "data": 4, "du lieu": 4,
            "settings": 5, "cai dat": 5,
            "history": 6, "lich su": 6,
            "automation": 7, "tu dong hoa": 7,
            "about": 8, "gioi thieu": 8,
            "chart": 2, "graph": 2, "bieudo": 2, "do thi": 2, "temperature graph": 2,
            "scene": 9, "ngu canh": 9, "simulation lab": 10, "phong thu": 10,
            "advanced": 11, "nang cao": 11,
        }
        page = next((pages[term] for term in sorted(pages, key=len, reverse=True)
                     if re.search(r"\b" + re.escape(term) + r"\b", words)), None)
        if page is None:
            return self.ctrl.room.tr_text("Which page should I open?",
                                          "Bạn muốn mở trang nào?")
        self.ctrl.navigate(page)
        return self.ctrl.room.tr_text("Page opened.", "Đã mở trang.")

    def _history(self, text, now, info):
        events = self.ctrl.log.recent(limit=5)
        if events:
            tr = self.ctrl.room.tr_text
            return "\n".join(
                f"{event.time:%d/%m %H:%M} · {event.name} · "
                f"{tr('ON' if event.enabled else 'OFF', 'BẬT' if event.enabled else 'TẮT')} · {event.source}"
                for event in events)
        self.ctrl.navigate(6)
        return self.ctrl.room.tr_text("Opened activity history.",
                                      "Đã mở lịch sử hoạt động.")

    def reply(self, raw, now):
        now = now.astimezone(VN)
        if not self.context.get("time") or not timedelta(0) <= now - self.context["time"] <= timedelta(minutes=5):
            self.context.clear()
        self.context["time"] = now
        offer = self.context.pop("offer", None)
        words = normalize(raw).strip(" .!?")
        if offer and re.fullmatch(
                r"(?:(?:u|uh|vang|ok|duoc|yes|sure)(?:[, ]+|$))?"
                r"(?:(?:bat|mo|kich hoat|turn on|activate)(?: (?:giup (?:toi|minh)|nhe|it|please))?)?", words
        ) and words:
            return self._scene(offer, now, {})
        previous = self.context.pop("devices", [])
        follow = re.fullmatch(r"(?:turn|switch) (?:it|them) (on|off)|"
                              r"(bat|tat|mo|dong) (?:no|cai do)(?: giup (?:toi|minh))?", words)
        if previous and follow:
            action = next(part for part in follow.groups() if part)
            return self._apply_commands(" and ".join(f"{action} {device}" for device in previous))
        result = self.classify(raw)
        intent, entities = result["intent"], result["entities"]
        previous_weather = self.context.pop("weather", None)
        weather_handlers = ("weather_current", "weather_today", "weather_tomorrow",
                            "rain_timing", "umbrella_advice", "laundry_advice")
        if previous_weather and re.fullmatch(
                r"(?:con |and |what about )?(?:ngay mai|mai|tomorrow|chieu nay|toi nay|tonight)(?: thi sao)?",
                words):
            intent = "weather_today" if previous_weather == "weather_current" else previous_weather
            if intent == "weather_tomorrow":
                intent = "weather_today"
            result.update(intent=intent, confidence=1.0)
        if intent in weather_handlers:
            self.context["weather"] = intent
        handler = self.action_registry.get(intent)
        control = intent in ("device_control", "multi_control")
        mutating = intent in ("scene", "room_mode", "settings", "automation")
        if (mutating or intent == "navigation") and entities["negated"]:
            return self.ctrl.room.tr_text("Okay, I'll leave that as it is.", "Ừ, mình giữ nguyên nhé.")
        if handler and result["confidence"] >= (0.34 if not control and not mutating else 0.42):
            if control and (self._explicit(words) or self.ctrl.room.command(raw, validate=True)
                            or entities["negated"]):
                return handler(raw, now, result)
            if intent == "scene" and not self._explicit(words):
                return self._chat(raw, now, {"intent": "rest"}) if entities["scenes"] == ["Thư giãn"] else self.ctrl.room.tr_text(
                    "Which scene would you like to turn on?", "Bạn muốn bật ngữ cảnh nào?")
            if not control:
                return handler(raw, now, result)
        return self._varied("unknown",
            ("I’m not sure I understood. Could you tell me a little more?",
             "Mình chưa hiểu ý bạn lắm. Bạn nói rõ hơn một chút nhé?"),
            ("Could you say that another way?", "Bạn thử diễn đạt theo cách khác được không?"))
