from concurrent.futures import ThreadPoolExecutor

from agentwatch.metrics import Metrics


def test_histogram():
    metrics = Metrics()
    for n in (0, 1000, 1001, 30000001):
        metrics.record(n, n == 1001)
    first = metrics.snapshot(delta=True)
    assert first["buckets"] == [2, 1, 0, 0, 0, 0, 0, 0, 0, 1]
    assert first["failures"] == 1
    assert metrics.snapshot(delta=True)["requests"] == 0
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(metrics.record, [10] * 1000, [True] * 1000))
    assert metrics.snapshot()["requests"] == 1004
    assert metrics.snapshot(delta=True)["failures"] == 1000
