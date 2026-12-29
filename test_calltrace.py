import socket
import sqlite3
import unittest
from unittest.mock import patch
from subprocess import CompletedProcess

from app import seed, report
from engine import connect, diagnose, gateway_ping, percentile, setup


class Analysis(unittest.TestCase):
    def setUp(self):
        self.base = [(i, 3, 20, 30) for i in range(0, 120, 3)]

    def classify(self, values):
        return diagnose(self.base + [(120 + 3*i, *v) for i, v in enumerate(values)], 132)

    def test_isolated_spike(self):
        self.assertIn("No shared", self.classify([(4, 20, 30)]*4 + [(100, 300, 300)]))

    def test_external_failures(self):
        self.assertIn("gateway stable", self.classify([(4, None, None)]*4))

    def test_unknown_gateway(self):
        self.base = [(t, None, a, b) for t, _, a, b in self.base]
        self.assertIn("unknown", self.classify([(None, 200, 200)]*3))

    def test_cold_start(self):
        self.assertIn("Insufficient", diagnose([], 1))

    def test_no_future_leak(self):
        self.assertEqual(diagnose(self.base, 117),
                         diagnose(self.base + [(120, None, None, None)]*4, 117))

    def test_percentile(self):
        self.assertEqual(percentile([None, *range(1, 21)], .95), 19)
        self.assertIsNone(percentile([None], .95))

    def test_demo(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        setup(db)
        seed(db, 1000)
        result = report(db, 1000, 900, True)
        self.assertEqual(len(result["rows"]), 300)
        self.assertIn("gateway stable", result["events"][0][1])
        self.assertIn("check local", result["events"][1][1])

    def test_loopback(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            self.assertIsNotNone(connect(*server.getsockname()))

    @patch("engine.subprocess.run")
    def test_ping(self, run):
        for output, ms in [(b"time<1ms", 1), (b"time=2.4 ms", 2.4), (b"", None)]:
            run.return_value = CompletedProcess([], 0, output)
            self.assertEqual(gateway_ping("127.0.0.1"), ms)
