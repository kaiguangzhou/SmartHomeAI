"""Editors for persistent rules and an isolated, disposable test home."""
from datetime import datetime
from PyQt5.QtCore import Qt,QTime
from PyQt5.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QCheckBox,QComboBox,
                             QTimeEdit,QSlider,QSpinBox,QLabel)
from core.scenes import NAMES,PRESETS,plan
from core.sky import VN
from core.pixel_room import ROOMS,choose_room
from widgets.pixel_room import PixelRoom
from widgets.buttons import Button
from ui.panels import layout,caption
from ui.room_panel import scenes


class Studio(QWidget):
    def __init__(self,ctrl,phone):
        super().__init__()
        self.ctrl = ctrl
        self.col = layout(QVBoxLayout,self,9,(12,10,12,20))
        self.labels = []
        ctrl.room.changed.connect(self.translate)

    def add(self,w,en=None,vi=None):
        self.col.addWidget(w)
        if en:
            self.labels.append((w,en,vi))
        return w

    def translate(self):
        for w,en,vi in self.labels:
            w.setText(self.ctrl.room.tr_text(en,vi))

    def action(self,en,vi,callback):
        b = self.add(Button(self.ctrl,"","","main",38),en,vi)
        b.clicked.connect(callback)

    def combo(self,items):
        combo = self.add(QComboBox())
        combo.addItems(items)
        combo.setMinimumHeight(34)
        return combo


class SceneEditor(Studio):
    def __init__(self,ctrl,phone):
        super().__init__(ctrl,phone)
        self.book = ctrl.scenes
        self.add(caption(""),"Smart Scenes","Ngữ cảnh thông minh")
        modes = layout(QVBoxLayout if phone else QHBoxLayout, gap=6)
        self.col.addLayout(modes)
        self.presets = []
        for index in range(4):
            button = Button(ctrl, "", "home", "glass", 42)
            button.clicked.connect(lambda _, i=index: self.activate(i))
            modes.addWidget(button)
            self.presets.append(button)
        gear = self.add(Button(ctrl, "", "settings", "glass", 38))
        gear.setFixedWidth(44)
        gear.setCheckable(True)
        self.details = self.add(QWidget())
        self.details.hide()
        gear.toggled.connect(self.details.setVisible)
        self.gear = gear
        self.feedback = self.add(QLabel())
        self.feedback.setWordWrap(True)
        outer = self.col
        self.col = layout(QVBoxLayout, self.details, 8)
        self.choice = self.combo(NAMES)
        self.states = [self.add(QCheckBox(d.name)) for d in ctrl.manager.devices.values()]
        self.choice.currentIndexChanged.connect(self.restore)
        self.action("Apply selection","Áp dụng lựa chọn",self.apply)
        self.action("Restore saved","Nạp lại cấu hình đã lưu",self.restore)
        self.add(caption(""),"IF → THEN","Nếu → Thì")
        self.checks = {}
        for key,en,vi in (
            ("heat","Above threshold → fan on","Vượt ngưỡng → bật quạt"),
            ("rain","Rain → close window","Mưa → đóng cửa sổ"),
            ("sleep","Sleep → light off","Đi ngủ → tắt đèn"),
            ("clock","Daily schedule","Hẹn giờ hằng ngày")):
            self.checks[key] = self.add(QCheckBox(),en,vi)
        self.add(caption("",13),"Fan threshold","Ngưỡng nhiệt độ bật quạt")
        self.threshold = self.add(QSpinBox())
        self.threshold.setRange(10,50)
        self.threshold.setSuffix(" °C")
        self.add(caption("",13),"Daily time · device · action","Giờ hẹn · thiết bị · hành động")
        self.at = self.add(QTimeEdit())
        self.target = self.combo([d.name for d in ctrl.manager.devices.values()])
        self.on = self.combo(["OFF","ON"])
        self.add(caption("",13),"Active hours · equal times = 24h","Khung giờ · trùng giờ = cả ngày")
        self.start,self.end = self.add(QTimeEdit()),self.add(QTimeEdit())
        for w in (self.start,self.end,self.at):
            w.setDisplayFormat("HH:mm")
            w.setMinimumHeight(32)
        self.action("Save preset and rules","Lưu ngữ cảnh và quy tắc",self.save)
        self.status = self.add(QLabel())
        self.status.setWordWrap(True)
        self.add(QLabel(),"Manual control pauses these rules for 15 min. Fan releases 1 °C below threshold.",
                 "Lệnh thủ công tạm dừng các quy tắc này 15 phút. Quạt tắt khi thấp hơn ngưỡng 1 °C.").setWordWrap(True)
        outer.addStretch()
        self.book.changed.connect(self.restore)
        self.restore()
        self.translate()

    def translate(self):
        super().translate()
        tr = self.ctrl.room.tr_text
        self.gear.setToolTip(tr("Configure scenes", "Cấu hình ngữ cảnh"))
        self.gear.setAccessibleName(self.gear.toolTip())
        names = tr(("Study", "Sleep", "Relax", "Away", "Custom"), NAMES)
        for index, name in enumerate(names):
            self.choice.setItemText(index, name)
            if index < len(self.presets):
                self.presets[index].setText(name)
        for i, state in enumerate(self.states, 1):
            name = self.ctrl.manager.devices[i].name
            state.setText(tr(name, {"Smart Fan": "Quạt", "Air Conditioner": "Máy lạnh",
                                    "Smart Light": "Đèn", "Smart Window": "Cửa sổ"}.get(name, name)))
            self.target.setItemText(i - 1, state.text())
        for index, label in enumerate(tr(("OFF", "ON"), ("Tắt", "Bật"))):
            self.on.setItemText(index, label)

    def activate(self, index):
        tr = self.ctrl.room.tr_text
        self.feedback.setText(tr("Scene applied.", "Đã áp dụng ngữ cảnh.") if self.book.activate(index)
                              else tr("Check the device states.", "Bạn kiểm tra trạng thái thiết bị nhé."))

    def restore(self,*_):
        for w,state in zip(self.states,self.book.presets[self.choice.currentIndex()]):
            w.setChecked(state)
        r = self.book.rules
        for k,w in self.checks.items():
            w.setChecked(r[k])
        self.threshold.setValue(r["threshold"])
        for k in ("at","start","end"):
            getattr(self,k).setTime(QTime.fromString(r[k],"HH:mm"))
        self.target.setCurrentIndex(r["target"]-1)
        self.on.setCurrentIndex(int(r["on"]))
        self.status.clear()

    def save(self):
        r = {k:w.isChecked() for k,w in self.checks.items()}
        r.update(threshold=self.threshold.value(),target=self.target.currentIndex()+1,on=bool(self.on.currentIndex()))
        for k in ("at","start","end"):
            r[k] = getattr(self,k).time().toString("HH:mm")
        self.book.save(self.choice.currentIndex(),[w.isChecked() for w in self.states],r)
        self.status.setText(self.ctrl.room.tr_text("Saved","Đã lưu"))

    def apply(self):
        self.save()
        if self.book.activate(self.choice.currentIndex()):
            self.status.setText(self.ctrl.room.tr_text("Applied","Đã áp dụng"))


class Lab(Studio):
    def __init__(self,ctrl,phone):
        super().__init__(ctrl,phone)
        from core.controller import Controller
        from services.logger import ActivityLog
        self.sim = Controller(ActivityLog(":memory:"))
        self.sim.timer.stop()
        self.destroyed.connect(self.sim.log.close)
        self.add(caption(""),"Simulation Lab · Test data","Phòng thử · Dữ liệu mô phỏng")
        self.add(QLabel(),"Isolated from API, training and home devices.","Không ghi vào API, tập huấn luyện hay thiết bị chính.").setWordWrap(True)
        self.room = self.add(PixelRoom(self.sim))
        self.room.setFixedHeight(175 if phone else 310)
        self.scene = self.combo(scenes(ctrl.room))
        self.add(caption("",13),"Temperature · °C","Nhiệt độ · °C")
        self.temp = self.slider(-10,50)
        self.add(caption("",13),"Humidity · %","Độ ẩm · %")
        self.rh = self.slider(0,100)
        self.values = self.add(caption("",14))
        self.clock = self.add(QTimeEdit())
        self.clock.setDisplayFormat("HH:mm")
        self.clock.setMinimumHeight(34)
        self.rain = self.add(QCheckBox(),"Rain","Mưa")
        self.offline = self.add(QCheckBox(),"Offline","Mất Internet")
        self.sleep = self.add(QCheckBox(),"Sleep scene","Ngữ cảnh đi ngủ")
        self.action("Run saved rules","Chạy quy tắc đã lưu",self.run)
        self.output = self.add(QLabel())
        self.output.setWordWrap(True)
        self.output.setMinimumHeight(126)
        self.action("Reset lab","Đặt lại phòng thử",self.reset)
        self.col.addStretch()
        for signal in (self.temp.valueChanged,self.rh.valueChanged,self.clock.timeChanged,
                       self.rain.toggled,self.offline.toggled,self.scene.currentIndexChanged,ctrl.room.changed):
            signal.connect(self.preview)
        ctrl.preferencesChanged.connect(self.preview)
        self.reset()
        self.translate()

    def slider(self,lo,hi):
        w = self.add(QSlider(Qt.Horizontal))
        w.setRange(lo,hi)
        return w

    def reset(self):
        self.temp.setValue(26)
        self.rh.setValue(65)
        self.clock.setTime(QTime(12,0))
        self.scene.setCurrentIndex(0)
        for w in (self.rain,self.offline,self.sleep):
            w.setChecked(False)
        self.sim.manager.set_all(False)
        self.output.clear()
        self.preview()

    def preview(self,*_):
        self.now = datetime.now(VN).replace(hour=self.clock.time().hour(),minute=self.clock.time().minute())
        scene = choose_room({},self.now,self.ctrl.climate.city[1:])
        if self.rain.isChecked():
            scene = "rain_night" if scene=="night" else "rain"
        if self.scene.currentIndex():
            scene = ROOMS[self.scene.currentIndex()-1]
        self.sim.room.scene = scene
        self.sim.room.animation = self.ctrl.room.animation
        self.sim.motion = self.ctrl.motion
        self.room.sync()
        self.values.setText(f"LAB · {self.temp.value()} °C   {self.rh.value()} %   {scene}")

    def run(self):
        m = self.sim.manager
        before = [d.enabled for d in m.devices.values()]
        online = not self.offline.isChecked()
        actions = plan(self.ctrl.scenes.rules,before,self.now,self.temp.value() if online else None,
                       online and (self.rain.isChecked() or self.room.scene in ("rain","rain_night")),
                       1 if self.sleep.isChecked() else None)
        for i,(state,_) in actions.items():
            m.set_device(i,state)
        self.output.setText(chr(10).join(f"{d.name}   {int(before[i-1])} → {int(d.enabled)}   {actions.get(i,(0,''))[1]}"
                                      for i,d in m.devices.items()))
