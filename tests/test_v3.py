import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from datetime import datetime
import unittest
from PyQt5.QtCore import Qt,QPoint
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
from core.sky import VN
from core.scenes import DEFAULT,plan,Scenes
from main import make_app,Window,Controller,ActivityLog


class V3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app([])

    def setUp(self):
        self.c = Controller(ActivityLog(":memory:"))
        self.addCleanup(self.c.log.close)
        self.addCleanup(self.c.timer.stop)
        self.now = datetime.now(VN).replace(hour=22,minute=0)

    def test_rules(self):
        rules = dict(DEFAULT,heat=True,rain=True,sleep=True,clock=True,start="21:00",end="06:00")
        before = [False,False,True,True]
        result = plan(rules,before,self.now,31,True,1)
        self.assertEqual(set(result),{1,3,4})
        self.assertEqual(plan(rules,before,self.now.replace(hour=12),32,True),{})
        self.assertEqual(plan(dict(rules,clock=False),[True]*4,self.now,29.5),{})
        self.assertEqual(set(plan(rules,before,self.now)),{3})

    def test_save_and_recall(self):
        self.c.scenes.save(4,[True]*4,dict(DEFAULT,rain=True))
        copy = Scenes(self.c)
        self.assertTrue(copy.rules["rain"])
        self.assertTrue(copy.activate(4))
        self.assertEqual(self.c.manager.counts,(4,4))
        self.assertIn(4,self.c.scenes.paused)

    def test_combined(self):
        for text in ("bật đèn và quạt","tắt đèn và mở cửa sổ"):
            self.c.assistant.reply(text,self.now)
        self.assertEqual([d.enabled for d in self.c.manager.devices.values()],[True,False,False,True])
        self.c.assistant.reply("tắt quạt và đừng đóng cửa sổ",self.now)
        self.assertFalse(self.c.manager.devices[1].enabled)
        self.assertTrue(self.c.manager.devices[4].enabled)

    def test_about_switches_languages_in_both_shells(self):
        from PyQt5.QtWidgets import QLabel
        w = Window(self.c)
        self.addCleanup(w.close)
        w.show()
        for shell in (w.desktop, w.mobile):
            page = shell.pages.ensure(8)
            self.c.room.save("language", "vi")
            vietnamese = {label.text() for label in page.findChildren(QLabel)}
            self.assertIn("Sinh viên thực hiện", vietnamese)
            self.assertIn("Mã số sinh viên: Không công khai", vietnamese)
            self.c.room.save("language", "en")
            english = {label.text() for label in page.findChildren(QLabel)}
            self.assertIn("Student project by", english)
            self.assertIn("Full name: Not published", english)

    def test_lab_and_layout(self):
        self.c.motion = False
        w = Window(self.c)
        self.addCleanup(w.close)
        self.assertEqual(w._desktop is None,w.phone)
        self.assertEqual(w._mobile is None,not w.phone)
        w.show()
        for width,height in ((1366,768),(1920,1080),(390,844)):
            w.resize(width,height)
            self.c.navigate(0)
            self.app.processEvents()
            pages = (w.mobile if width==390 else w.desktop).pages
            room = pages.dashboard.room.canvas
            self.c.manager.set_all(False)
            scale = min(room.width()/590,room.height()/332)
            for x,y in [(529,220),(501,28),(47,189),(300,100)]:
                QTest.mouseClick(room,Qt.LeftButton,pos=QPoint(int(room.width()/2+(x-295)*scale),int(room.height()/2+(y-166)*scale)))
            self.assertTrue(all(room.states))
            self.c.navigate(9)
            editor = pages.loaded[9]
            editor.checks["rain"].setChecked(True)
            editor.save()
            self.c.navigate(11)
            pages.ensure(11)
            self.assertEqual(set(pages.advanced_links),{3,4,10})
            pages.advanced_links[10].click()
            self.app.processEvents()
            self.assertEqual(self.c.page,10)
            pages.ensure(10)
            lab = pages.loaded[10]
            lab.rain.setChecked(True)
            lab.sim.manager.set_device(4,True)
            lab.offline.setChecked(True)
            lab.run()
            self.assertTrue(lab.sim.manager.devices[4].enabled)
            lab.offline.setChecked(False)
            lab.run()
            self.assertFalse(lab.sim.manager.devices[4].enabled)
            self.assertTrue(all(room.states))
            lab.reset()
