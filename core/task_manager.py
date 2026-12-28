"""Run blocking work in Qt's thread pool. GUI objects stay in the main thread."""

import logging
from threading import Event

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, pyqtSignal, pyqtSlot


class Events(QObject):
    progress = pyqtSignal(object)
    finished = pyqtSignal(object, str)


class Job(QRunnable):
    def __init__(self, work):
        super().__init__()
        self.work = work
        self.events = Events()
        self.cancel = Event()

    @pyqtSlot()
    def run(self):
        try:
            result = self.work(self.events.progress.emit, self.cancel)
        except InterruptedError:
            self.events.finished.emit(None, "Stopped")
        except Exception as exc:  # noqa: BLE001 - deliver any worker failure to the GUI
            logging.exception("Background operation failed")
            self.events.finished.emit(None, str(exc) or type(exc).__name__)
        else:
            self.events.finished.emit(result, "")


class Tasks(QObject):
    changed = pyqtSignal()
    progress = pyqtSignal(object)
    done = pyqtSignal(str, object, str)

    def __init__(self):
        super().__init__()
        self.current = None
        self.name = ""

    def start(self, name, function):
        if self.current is not None:
            return False
        self.name = name
        self.current = job = Job(function)
        job.events.progress.connect(self.progress, Qt.QueuedConnection)
        job.events.finished.connect(self.finish, Qt.QueuedConnection)
        self.changed.emit()
        QThreadPool.globalInstance().start(job)
        return True

    @pyqtSlot(object, str)
    def finish(self, result, error):
        name = self.name
        self.name, self.current = "", None
        self.done.emit(name, result, error)
        self.changed.emit()

    def stop(self):
        if self.current is not None:
            self.current.cancel.set()
