"""Measure independent paths and correlate freeze reports with recent samples."""
import math
import platform
import re
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor


def gateway_ping(ip):
    windows = platform.system() == "Windows"
    args = ["-n", "1", "-w", "1000"] if windows else ["-c", "1"]
    try:
        result = subprocess.run(["ping", *args, ip], capture_output=True, timeout=1.6)
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(rb"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", result.stdout, re.I)
    if result.returncode or not match:
        return None
    return float(match[1].replace(b",", b"."))


def connect(ip, port=443):
    start = time.perf_counter()
    try:
        with socket.create_connection((ip, port), timeout=1.5):
            return round((time.perf_counter() - start) * 1000, 2)
    except OSError:
        return None


def collect(db, gateway, stop):
    with ThreadPoolExecutor(max_workers=3) as pool:
        while not stop.is_set():
            start = time.monotonic()
            local = pool.submit(gateway_ping, gateway) if gateway else None
            paths = [pool.submit(connect, ip) for ip in ("1.1.1.1", "8.8.8.8")]
            row = (int(time.time()), local.result() if local else None,
                   *(job.result() for job in paths))
            with db:
                db.execute("INSERT OR REPLACE INTO samples VALUES (?,?,?,?)", row)
                db.execute("DELETE FROM samples WHERE t < ?", (row[0] - 604800,))
                db.execute("DELETE FROM marks WHERE t < ?", (row[0] - 604800,))
            stop.wait(max(0, 3 - (time.monotonic() - start)))


def percentile(values, p):
    good = sorted(v for v in values if v is not None)
    return good[math.ceil(len(good) * p) - 1] if good else None


def diagnose(rows, at):
    # Keep the preceding baseline separate from the last 15 seconds.
    prior = [r for r in rows if at - 135 < r[0] <= at - 15]
    recent = [r for r in rows if at - 15 < r[0] <= at]
    if len(recent) < 3:
        return "Insufficient recent samples"

    def degraded(i):
        base = [r[i] for r in prior if r[i] is not None]
        if len(base) < 10:
            return None
        median = percentile(base, .5)
        limit = max(median * 3, median + (25 if i == 1 else 80))
        return sum(r[i] is None or r[i] > limit for r in recent) >= 2

    lan, a, b = map(degraded, (1, 2, 3))
    if a and b:
        if lan is None:
            return "Both external paths degraded · gateway unknown"
        if lan:
            return "Gateway and both external paths degraded · check local link"
        return "Both external paths degraded · gateway stable"
    if a or b:
        return "One external path degraded · check the other path’s coverage"
    if a is None or b is None:
        return "External baseline unavailable · check connectivity"
    return "Gateway anomaly only" if lan else "No shared slowdown detected"


def setup(db):
    db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS samples(
            t INTEGER PRIMARY KEY, gateway REAL, cloudflare REAL, google REAL);
        CREATE TABLE IF NOT EXISTS marks(t INTEGER PRIMARY KEY);
    """)
