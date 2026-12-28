"""Serialize CPU trials off the GUI thread, including across compare panes."""

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

from app.core.benchmark import measure_sort

_pool = QThreadPool()
_pool.setMaxThreadCount(1)


class _Result(QObject):
    ready = pyqtSignal(int, object)


class _Task(QRunnable):
    def __init__(self, run, algorithm, source, steps):
        super().__init__()
        self.run_id = run
        self.algorithm = algorithm
        self.source = source
        self.steps = steps
        self.result = _Result()

    def run(self):
        result = measure_sort(self.algorithm, self.source, self.steps)
        self.result.ready.emit(self.run_id, result)


def submit(snapshot, algorithm, receive):
    task = _Task(snapshot["run"], algorithm, tuple(snapshot["dataset"]), snapshot["steps"])
    task.result.ready.connect(receive)
    _pool.start(task)
