"""Compare decode and allowlist processing on a fixed switch vector."""

import tracemalloc
from statistics import median
from time import perf_counter_ns, process_time

from test_monitor import NOW, SECRET, SETTINGS, wire

from custom_components.vietphuong_tuya_lock_monitor.model import Reports
from custom_components.vietphuong_tuya_lock_monitor.protocol import Decoder

RUNS = 10_000


def sample(track_time):
    decoder = Decoder(SECRET)
    reports = Reports(SETTINGS, {}, NOW - 1000)
    frame = wire()
    timings = []
    for index in range(RUNS):
        start = perf_counter_ns() if track_time else 0
        protocol, data = decoder.decode(frame)
        data["dataId"] = str(index)
        reports.feed("bench", protocol, data, frame["publishTime"], NOW)
        if track_time:
            timings.append((perf_counter_ns() - start) / 1_000)
    assert reports.stats["test_reports"] == RUNS
    return timings, len(reports.seen)


if __name__ == "__main__":
    cpu_start = process_time()
    times, seen = sample(True)
    cpu_seconds = process_time() - cpu_start
    p95 = sorted(times)[int(0.95 * len(times)) - 1]
    tracemalloc.start()
    sample(False)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(
        f"frames={RUNS} p50_us={median(times):.1f} p95_us={p95:.1f} "
        f"cpu_s={cpu_seconds:.3f} python_peak_kib={peak / 1024:.1f} dedupe_slots={seen}"
    )
