from bisect import bisect_left
import argparse
import csv
import io
import ipaddress
import json
import random
import sqlite3
import threading
import time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from engine import collect, diagnose, percentile, setup


def seed(db, now):
    rng = random.Random(4)
    with db:
        db.execute("DELETE FROM samples")
        db.execute("DELETE FROM marks")
        for n in range(300):
            spike = 210 <= n <= 215 or 273 <= n <= 277
            t = now - (299 - n) * 3
            local = rng.randint(2, 7) + (90 if spike and n < 220 else 0)
            delay = rng.randint(160, 260) if spike else 0
            db.execute("INSERT INTO samples VALUES (?,?,?,?)",
                       (t, local, None if n == 214 else delay + rng.randint(16, 32),
                        delay + rng.randint(22, 45)))
            if n in (215, 277):
                db.execute("INSERT INTO marks VALUES (?)", (t,))


def report(db, now, window, demo):
    db.execute("BEGIN")
    rows = db.execute("SELECT * FROM samples WHERE t BETWEEN ? AND ? ORDER BY t",
                      (now - window - 135, now)).fetchall()
    marks = db.execute("SELECT t FROM marks WHERE t BETWEEN ? AND ? ORDER BY t DESC LIMIT 50",
                       (now - window, now)).fetchall()
    visible = [r for r in rows if r[0] >= now - window]
    stats = []
    for i in range(1, 4):
        values = [r[i] for r in visible]
        stats.append(dict(p95=percentile(values, .95), missing=values.count(None)))
    return dict(rows=visible, stats=stats, demo=demo, now=now,
                events=[(t, diagnose(rows[bisect_left(rows, (t - 135,)):bisect_left(rows, (t + 1,))], t)) for t, in marks])


class Handler(BaseHTTPRequestHandler):
    def reply(self, kind, body, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        path = urlsplit(self.path)
        assets = {"/": ("index.html", "text/html"), "/ui.js": ("ui.js", "text/javascript"),
                  "/style.css": ("style.css", "text/css")}
        if path.path in assets:
            name, kind = assets[path.path]
            return self.reply(kind, Path(__file__).with_name(name).read_bytes())
        if path.path not in ("/report", "/data.csv"):
            return self.send_error(404)
        window = {"m=15": 900, "m=60": 3600, "m=1440": 86400}.get(path.query)
        if not window:
            return self.send_error(400)
        with closing(sqlite3.connect(self.server.file)) as db:
            data = report(db, self.server.clock(), window, self.server.demo)
        if path.path == "/report":
            return self.reply("application/json", json.dumps(data).encode())
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["source", "unix_seconds", "gateway_ms", "cloudflare_ms", "google_ms"])
        for row in data["rows"]:
            writer.writerow(["demo" if self.server.demo else "live", *row])
        self.reply("text/csv", out.getvalue().encode())

    def do_POST(self):
        if (self.path != "/mark" or self.headers.get("Host") != self.server.host
                or self.headers.get("Origin") != "http://" + self.server.host
                or self.headers.get("X-CallTrace") != "1" or self.server.demo):
            return self.send_error(403)
        with closing(sqlite3.connect(self.server.file)) as db, db:
            db.execute("INSERT OR IGNORE INTO marks VALUES (?)", (self.server.clock(),))
        self.reply("application/json", b"{}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--gateway", type=ipaddress.IPv4Address)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.host = f"127.0.0.1:{server.server_port}"
    server.demo = args.demo
    server.file = "demo.sqlite" if args.demo else "calltrace.sqlite"
    now = int(time.time())
    server.clock = lambda: now if args.demo else int(time.time())
    stop = threading.Event()
    with closing(sqlite3.connect(server.file)) as db:
        setup(db)
        if args.demo:
            seed(db, now)

    def worker():
        with closing(sqlite3.connect(server.file)) as db:
            collect(db, str(args.gateway) if args.gateway else None, stop)

    if not args.demo:
        threading.Thread(target=worker).start()
    print("Open http://" + server.host, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()


if __name__ == "__main__":
    main()
