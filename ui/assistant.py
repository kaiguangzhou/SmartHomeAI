from datetime import datetime
from html import escape
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QLabel
from PyQt5.QtGui import QPixmap,QPainter,QColor
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QHBoxLayout,QVBoxLayout,QTextBrowser,QLineEdit
from core.sky import VN
from ui.panels import caption, layout
from widgets.buttons import Button
from widgets.glass_card import GlassCard
from widgets.theme import ThemeManager


class Chat(GlassCard):
    def __init__(self,ctrl,mobile=False):
        self.mobile = mobile
        super().__init__(ctrl)
        self.engine = ctrl.assistant
        self.messages = self.engine.messages
        col = layout(QVBoxLayout,self,3,(9,5,9,7))
        top = layout(QHBoxLayout,gap=5)
        col.addLayout(top)
        self.avatar = QLabel()
        top.addWidget(self.avatar)
        self.title = caption("",15)
        top.addWidget(self.title,1)
        for symbol in ("refresh","off"):
            b = Button(ctrl,"",symbol,"tool",28)
            b.setFixedWidth(32)
            b.clicked.connect(self.reset if symbol=="refresh" else self.clear)
            top.addWidget(b)
        self.tools = [top.itemAt(i).widget() for i in (2,3)]
        self.history = QTextBrowser()
        self.history.setMinimumSize(0,0)
        self.history.setStyleSheet("background:transparent;border:none;font-size:13px")
        col.addWidget(self.history,1)
        bar = layout(QHBoxLayout,gap=3)
        col.addLayout(bar)
        self.quick = []
        for i in range(4):
            b = Button(ctrl,"","","glass",27)
            b.clicked.connect(lambda _,k=i:self.send(self.quick[k].text()))
            self.quick.append(b)
            bar.addWidget(b,1)
        row = layout(QHBoxLayout,gap=4)
        col.addLayout(row)
        self.entry = QLineEdit()
        self.entry.setMaxLength(250)
        self.entry.setFixedHeight(34)
        self.entry.returnPressed.connect(self.submit)
        row.addWidget(self.entry,1)
        self.go = Button(ctrl,"","arrow","main",34)
        self.go.setFixedWidth(44)
        self.go.clicked.connect(self.submit)
        row.addWidget(self.go)
        self.timer = QTimer(self,singleShot=True)
        self.timer.timeout.connect(self.respond)
        self.engine.notice.connect(self.receive)
        if not self.messages:
            self.reset()
        else:
            self.render()

    def showEvent(self,event):
        self.render()

    def receive(self,text):
        if getattr(self.window(),"phone",False)==self.mobile:
            self.alert(text)

    def clear(self):
        self.timer.stop()
        self.messages.clear()
        self.engine.context.clear()
        self.entry.clear()
        self.render()

    def reset(self):
        self.clear()
        self.messages.append((False,self.ctrl.room.tr_text("Hello! How can I help?","Xin chào! Bạn cần mình giúp gì?")))
        self.render()

    def alert(self,text):
        self.messages.append((False,text))
        self.render()
        if not self.isVisible() and self.ctrl.notifications:
            from PyQt5.QtWidgets import QMessageBox
            from PyQt5.QtCore import Qt
            box = QMessageBox(QMessageBox.Information,self.title.text(),"",parent=self.window())
            box.setTextFormat(Qt.PlainText)
            box.setText(text)
            box.setAttribute(Qt.WA_DeleteOnClose)
            box.show()

    def submit(self):
        self.send(self.entry.text().strip())

    def send(self,text):
        if text and not self.timer.isActive():
            self.entry.clear()
            self.pending = text
            self.messages.append((True,text))
            self.timer.start(230)
            self.render()

    def respond(self):
        self.alert(self.engine.reply(self.pending,datetime.now(VN)))

    def render(self):
        tr = self.ctrl.room.tr_text
        face = QPixmap(24,24)
        face.fill(Qt.transparent)
        painter = QPainter(face)
        for y,row in enumerate(("   ##   ","  ####  "," ###### ","########","## ## ##"," ###### ","  #  #  ")):
            for x,cell in enumerate(row):
                if cell == "#":
                    painter.fillRect(x*3,y*3+2,3,3,QColor(ThemeManager.current.chart_temperature))
        painter.end()
        self.avatar.setPixmap(face)
        self.title.setText(tr("AI Assistant","Trợ lý AI")+("  •••" if self.timer.isActive() else ""))
        for b,t in zip(self.tools,tr(["New chat","Clear"],["Trò chuyện mới","Xóa lịch sử"])):
            b.setToolTip(t)
        for b,t in zip(self.quick,tr(["Food","Weather","Reminder","Close window"],["Ăn gì","Thời tiết","Nhắc nhở","Đóng cửa sổ"])):
            b.setText(t)
        self.entry.setPlaceholderText(tr("Type a request…","Nhập yêu cầu…"))
        p = ThemeManager.current
        del self.messages[:-100]
        html = ""
        for user,text in self.messages:
            align,bg = ("right",p.chat_user) if user else ("left",p.chat_assistant)
            html += f'<table align="{align}" bgcolor="{bg}" cellpadding="4"><tr><td>{escape(text).replace(chr(10), "<br>")}</td></tr></table><br clear="all">' 
        self.history.setHtml(html)
        scroll = self.history.verticalScrollBar()
        scroll.setValue(scroll.maximum())
