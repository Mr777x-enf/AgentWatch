"""Fixed-size SDK counters, independent of trace delivery."""

from bisect import bisect_left
from threading import Lock

BOUNDS_US = (1000, 5000, 10000, 50000, 100000, 500000, 1000000, 5000000, 30000000)


class Metrics:
    def __init__(self) -> None:
        self.lock = Lock()
        self.buckets = [0] * (len(BOUNDS_US) + 1)
        self.failures = 0
        self.previous = [0] * len(self.buckets)
        self.previous_failures = 0

    def record(self, duration_us: int, failed: bool) -> None:
        with self.lock:
            self.buckets[bisect_left(BOUNDS_US, duration_us)] += 1
            self.failures += int(failed)

    def snapshot(self, *, delta: bool = False) -> dict:
        """Return cumulative values or take the pending interval for export."""
        with self.lock:
            counts = self.buckets.copy()
            errors = self.failures
            if delta:
                counts = [n - p for n, p in zip(counts, self.previous, strict=True)]
                errors -= self.previous_failures
                self.previous = self.buckets.copy()
                self.previous_failures = self.failures
            return {"requests": sum(counts), "failures": errors, "buckets": counts}
