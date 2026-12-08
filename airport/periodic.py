"""Periodic observers with absolute monotonic releases and measured jitter."""
import threading
import time


class Observers:
    def __init__(self):
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.records = []
        self.state = {'snapshots_sent': 0}
        self.threads = []

    def _run(self, name, period):
        release = time.perf_counter()
        while not self.stop.is_set():
            start = time.perf_counter()
            with self.lock:
                snapshot = dict(self.state)
            finish = time.perf_counter()
            record = dict(task=name, period_ms=period*1000, deadline_ms=period*1000,
                          execution_ms=(finish-start)*1000, jitter_ms=(start-release)*1000,
                          response_ms=(finish-release)*1000,
                          deadline_missed=finish > release+period, state=snapshot)
            with self.lock:
                self.records.append(record)
            release += period
            self.stop.wait(max(0, release-time.perf_counter()))

    def __enter__(self):
        for name, period in [('FlightMonitor', .1), ('PassengerMonitor', .5)]:
            t = threading.Thread(target=self._run, args=(name, period), name=name)
            t.start(); self.threads.append(t)
        return self

    def sent(self):
        with self.lock:
            self.state['snapshots_sent'] += 1

    def __exit__(self, *args):
        self.stop.set()
        for t in self.threads:
            t.join()
