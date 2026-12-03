"""Prioritized, bounded background image loading; widgets stay on the GUI thread."""
from collections import OrderedDict
from PySide6.QtCore import QObject, Signal, Slot, QRunnable, QThreadPool
from PySide6.QtGui import QImage
from utils.preview_cache import preview_cache


class _Signals(QObject):
    finished = Signal(str, object, object, str)


class _ReadPreview(QRunnable):
    def __init__(self, spec, cache):
        super().__init__()
        self.spec, self.cache = spec, cache
        self.signals = _Signals()

    def run(self):
        try:
            full, face = self.cache.resolve(self.spec)
            self.signals.finished.emit(self.spec.key, full, face, '')
        except Exception as exc:
            self.signals.finished.emit(self.spec.key, QImage(), QImage(), str(exc))


_pool = None


def preview_pool():
    global _pool
    if _pool is None:
        _pool = QThreadPool()
        _pool.setMaxThreadCount(2)
    return _pool


class PreviewLoader(QObject):
    ready = Signal(str, object, object, str)

    def __init__(self, parent=None, cache=None):
        super().__init__(parent)
        self.cache = cache or preview_cache
        self._pending = OrderedDict()
        self._running = {}
        self._wanted = set()
        self._failed = set()
        self._closed = False

    def set_wanted(self, specs):
        # Replace the queue on every view change: obsolete work never builds up.
        if self._closed:
            return
        self._wanted = {s.key for s in specs}
        self._pending = OrderedDict((s.key, s) for s in specs
                                    if s.key not in self._running and s.key not in self._failed and self.cache.peek(s) is None)
        self._pump()

    def begin_view(self):
        self._failed.clear()
        self.set_wanted([])

    def _pump(self):
        while not self._closed and len(self._running) < 2 and self._pending:
            key, spec = self._pending.popitem(last=False)
            job = _ReadPreview(spec, self.cache)
            job.signals.finished.connect(self._finished)
            self._running[key] = job
            preview_pool().start(job)

    @Slot(str, object, object, str)
    def _finished(self, key, full, face, error):
        self._running.pop(key, None)
        if error:
            self._failed.add(key)
        if not self._closed and key in self._wanted:
            self.ready.emit(key, full, face, error)
        self._pump()

    def close(self):
        self._closed = True
        self._pending.clear()
        self._wanted.clear()
