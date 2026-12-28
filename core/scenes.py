"""Persistent scene presets and opt-in simulation rules."""
import json
from datetime import datetime, timedelta
from PyQt5.QtCore import QObject, pyqtSignal
from core.sky import VN, fresh_observation, group

PRESETS = ((True,False,True,False),(False,True,False,False),
           (True,False,True,True),(False,False,False,False),(False,False,False,False))
NAMES = ("Học tập","Đi ngủ","Thư giãn","Ra ngoài","Tùy chỉnh")
DEFAULT = dict(heat=False,rain=False,sleep=False,clock=False,threshold=30,
               start="00:00",end="00:00",at="22:00",target=3,on=False)


def plan(rules,states,now,temp=None,rain=False,scene=None):
    hm = now.strftime("%H:%M")
    start,end = rules["start"],rules["end"]
    if start != end and not (start<=hm<end if start<end else hm>=start or hm<end):
        return {}
    result = {}
    threshold = rules["threshold"]
    if rules["heat"] and temp is not None:
        if temp>threshold or temp<=threshold-1:
            result[1] = (temp>threshold,f"Nhiệt độ {temp:g} °C · ngưỡng {threshold} °C")
    if rules["clock"] and hm==rules["at"]:
        result[rules["target"]] = (rules["on"],"Hẹn giờ "+hm)
    if rules["sleep"] and scene==1:
        result[3] = (False,"Ngữ cảnh đi ngủ")
    if rules["rain"] and rain:
        result[4] = (False,"Mưa · đóng cửa sổ")
    return {i:v for i,v in result.items() if states[i-1]!=v[0]}


class Scenes(QObject):
    changed = pyqtSignal()

    def __init__(self,ctrl):
        super().__init__(ctrl)
        self.ctrl = ctrl
        self.paused = {}
        self.minute = None
        self.presets = list(PRESETS)
        self.rules = DEFAULT.copy()
        try:
            data = json.loads(ctrl.log.get("scenes_v3","{}"))
            presets = data["presets"]
            rules = data["rules"]
            if len(presets)==5 and all(isinstance(s,list) and len(s)==4 and all(type(v)==bool for v in s) for s in presets):
                self.presets = presets
            if (all(type(rules[k])==type(v) for k,v in DEFAULT.items())
                    and 1<=rules["target"]<=4 and 10<=rules["threshold"]<=50):
                for key in ("start","end","at"):
                    datetime.strptime(rules[key],"%H:%M")
                self.rules = {k:rules[k] for k in DEFAULT}
        except (ValueError,TypeError,KeyError):
            pass
        ctrl.manager.manual.connect(self.pause)
        ctrl.climate.weatherUpdated.connect(self.evaluate)
        ctrl.tick.connect(self.tick)

    def save(self,index,states,rules):
        presets = self.presets.copy()
        presets[index] = list(states)
        self.ctrl.log.put("scenes_v3",json.dumps(dict(presets=presets,rules=rules)))
        self.presets,self.rules = presets,rules.copy()
        self.paused.clear()
        self.changed.emit()

    def pause(self,device):
        for i in ([device] if device else range(1,5)):
            self.paused[i] = datetime.now(VN)+timedelta(minutes=15)

    def activate(self,index):
        manager = self.ctrl.manager
        desired = list(self.presets[index])
        actions = plan({**self.rules,"clock":False},desired,datetime.now(VN),scene=index)
        for i,on in enumerate(desired,1):
            state,reason = actions.get(i,(on,NAMES[index]))
            if not manager._apply(i,state,"Manual",reason):
                return False
        return True

    def tick(self,now):
        key = now.replace(second=0,microsecond=0)
        if key!=self.minute:
            self.minute = key
            self.evaluate()

    def evaluate(self):
        now = datetime.now(VN)
        c,m = self.ctrl.climate,self.ctrl.manager
        row = c.weather.get("current") or {}
        live = c.api_state=="Online" and fresh_observation(c.weather,now)
        actions = plan(self.rules,[d.enabled for d in m.devices.values()],now,
                       row.get("Temperature") if live else None,
                       live and group(row.get("WeatherCode")) in ("rain","storm"))
        for i,(on,reason) in actions.items():
            if self.paused.get(i,now)<=now:
                m._apply(i,on,"Auto",reason)
