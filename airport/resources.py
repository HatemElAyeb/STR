"""Gate monitor and counting semaphore for passenger buses."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time


class Resources:
    def __init__(self, gates=('G15', 'G18', 'G20'), buses=2):
        self.condition = threading.Condition()
        self.gates = dict.fromkeys(gates)
        self.buses = threading.BoundedSemaphore(buses)
        self.active_buses = 0
        self.peak_buses = 0

    def reserve(self, flight, timeout=.1):
        end = time.monotonic()+timeout
        with self.condition:
            if flight in self.gates.values():
                return next(g for g, owner in self.gates.items() if owner == flight)
            while True:
                for gate, owner in self.gates.items():
                    if owner is None:
                        self.gates[gate] = flight
                        return gate
                remaining = end-time.monotonic()
                if remaining <= 0:
                    return None
                self.condition.wait(remaining)

    def release(self, flight):
        with self.condition:
            for gate in self.gates:
                if self.gates[gate] == flight:
                    self.gates[gate] = None
            self.condition.notify_all()

    def transport(self):
        if not self.buses.acquire(timeout=1):
            raise TimeoutError('No bus')
        try:
            with self.condition:
                self.active_buses += 1
                self.peak_buses = max(self.peak_buses, self.active_buses)
            time.sleep(.002)  # simulated transport, excluded from CPU execution budget
        finally:
            with self.condition:
                self.active_buses -= 1
            self.buses.release()


def race_experiment():
    # A deliberately separated read/check/commit reproduces a logical race
    # deterministically, without relying on sleep or the Python GIL.
    barrier = threading.Barrier(2)
    state = {'G15': None}
    def unsafe(flight):
        free = state['G15'] is None
        barrier.wait(timeout=2)
        if free:
            state['G15'] = flight
            return 'G15'
    with ThreadPoolExecutor(2) as pool:
        unsafe_result = list(pool.map(unsafe, ['TU701', 'TU702']))
    safe = Resources(('G15', 'G18'))
    with ThreadPoolExecutor(2) as pool:
        safe_result = list(pool.map(safe.reserve, ['TU701', 'TU702']))
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: safe.transport(), range(20)))
    return dict(unsafe_claims=unsafe_result, unsafe_double_allocation=len(set(unsafe_result)) < 2,
                safe_claims=safe_result, safe_double_allocation=len(set(safe_result)) < 2,
                peak_buses=safe.peak_buses, bus_capacity=2)
