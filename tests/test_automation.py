"""Exercise the public CLI, local HTTP, ADB ownership and USB framing without a phone."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import plistlib
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from automation import agent, _adb, _ios

ROOT = Path(__file__).resolve().parents[1]
REPLY = {"stop": True, "truncated": False, "tokens_predicted": 2, "content": "private answer"}


def invoke(*args, ok=True, **env):
    result = subprocess.run(
        [sys.executable, "-B", "-m", "automation", *args], cwd=ROOT, timeout=10,
        env={**os.environ, "ANDROID_SERIAL": "", "IOS_UDID": "", "PALMBENCH_PORT": "8080", **env},
        text=True, capture_output=True,
    )
    assert result.returncode == (0 if ok else 1), result
    assert not result.stderr
    reply = json.loads(result.stdout)
    assert reply["ok"] is ok and reply["version"] == 1
    return reply


@contextmanager
def serving(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=2)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        self.server.calls.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        time.sleep(0.015)
        body = json.dumps(self.server.replies.pop(0)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class AgentTests(unittest.TestCase):
    def test_first_turn_repeated_without_text_in_reply(self):
        first = json.loads(agent.QUESTIONS.read_text(encoding="utf-8").splitlines()[0])
        self.assertIn(first["question_id"], invoke("cases")["question_ids"])
        with serving(HTTPServer(("127.0.0.1", 0), Handler)) as server:
            server.calls, server.replies = [], [REPLY, REPLY]
            reply = invoke("run", "host", "--question-id", str(first["question_id"]),
                           "--repeat", "2", "--max-tokens", "8", PALMBENCH_PORT=str(server.server_port))
        self.assertEqual(server.calls, [("/completion", {
            "prompt": first["turns"][0], "n_predict": 8, "stream": False,
            "cache_prompt": False, "temperature": 0,
        })] * 2)
        self.assertEqual(len(reply["samples"]), 2)
        for sample in reply["samples"]:
            self.assertGreaterEqual(sample["host_round_trip_ms"], 12)
            self.assertEqual(sample["reported_tokens"], 2)
        self.assertNotIn("private answer", json.dumps(reply))
        self.assertNotIn(first["turns"][0], json.dumps(reply, ensure_ascii=False))

    def test_failed_second_sample_discards_the_batch(self):
        with serving(HTTPServer(("127.0.0.1", 0), Handler)) as server:
            server.calls = []
            for change in ({"truncated": True}, {"tokens_predicted": True}, {"stop": False}):
                server.replies = [REPLY, REPLY | change]
                result = invoke("run", "host", "--question-id", "81", "--repeat", "2",
                                ok=False, PALMBENCH_PORT=str(server.server_port))
                self.assertEqual(result, {"version": 1, "ok": False, "error": "invalid_completion"})
            self.assertEqual(len(server.calls), 6)

    def test_invalid_input_and_missing_binding_do_not_select_a_default(self):
        self.assertEqual(invoke("probe", "ios", ok=False)["error"], "missing_device")
        self.assertEqual(invoke("run", "android", "--question-id", "-1", ok=False)["error"], "unknown_question")
        self.assertEqual(invoke("run", "android", "--question-id", "81", "--repeat", "0", ok=False)["error"],
                         "invalid_limits")
        self.assertEqual(invoke("probe", "private-identifier", ok=False)["error"], "invalid_arguments")

    def test_duplicate_id_does_not_replace_first_question(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = Path(folder) / "questions.jsonl"
            rows.write_text('{"question_id":1,"turns":["one"]}\n{"question_id":1,"turns":["two"]}\n')
            with patch.object(agent, "QUESTIONS", rows), self.assertRaisesRegex(agent.ExperimentError, "invalid_dataset"):
                agent.cases()


class TransportTests(unittest.TestCase):
    def test_android_cancellation_preserves_unrelated_forward(self):
        entries = {"tcp:1": ("other", "tcp:8080")}

        def adb(argv, **kwargs):
            self.assertEqual(argv[:3], ["adb", "-s", "selected"])
            self.assertIs(kwargs["stdin"], subprocess.DEVNULL)
            if argv[3:] == ["get-state"]:
                output = "device\n"
            elif argv[3:] == ["forward", "--list"]:
                output = "".join(f"{owner} {local} {port}\n" for local, (owner, port) in entries.items())
            elif argv[3:5] == ["forward", "--remove"]:
                del entries[argv[5]]
                output = ""
            else:
                self.assertEqual(argv[3:5], ["forward", "--no-rebind"])
                entries[argv[5]] = ("selected", argv[6])
                output = ""
            return subprocess.CompletedProcess(argv, 0, output, "")

        with (patch.dict(os.environ, ANDROID_SERIAL="selected", PALMBENCH_PORT="8080"),
              patch.object(_adb.subprocess, "run", side_effect=adb),
              self.assertRaises(KeyboardInterrupt)):
            with agent._endpoint("android"):
                self.assertEqual(len(entries), 2)
                raise KeyboardInterrupt
        self.assertEqual(entries, {"tcp:1": ("other", "tcp:8080")})

    def test_reported_port_is_not_proof_of_the_selected_phone(self):
        def rebound(argv, **kwargs):
            self.assertNotIn("--remove", argv)
            if "--no-rebind" in argv:
                self.local = argv[-2]
                output = self.local.removeprefix("tcp:")
            else:
                self.assertEqual(argv[-1], "--list")
                output = f"other {self.local} tcp:8080\n"
            return subprocess.CompletedProcess(argv, 0, output, "")

        with patch.object(_adb.subprocess, "run", side_effect=rebound):
            with self.assertRaisesRegex(_adb.AdbError, "ownership"):
                _adb.Adb("selected").forward(8080)

    @unittest.skipUnless(hasattr(socketserver, "UnixStreamServer"), "requires a Unix socket")
    def test_ios_http_uses_the_selected_usb_stream(self):
        requests = []

        class Mux(socketserver.StreamRequestHandler):
            def handle(self):
                size, _, _, tag = struct.unpack("<4I", self.rfile.read(16))
                packet = plistlib.loads(self.rfile.read(size - 16))
                requests.append(packet)
                listing = packet["MessageType"] == "ListDevices"
                response = {"DeviceList": [
                    {"DeviceID": 2, "Properties": {"SerialNumber": "test", "ConnectionType": "Network"}},
                    {"DeviceID": 7, "Properties": {"SerialNumber": "test", "ConnectionType": "USB"}},
                ]} if listing else {"MessageType": "Result", "Number": 0}
                data = plistlib.dumps(response)
                self.wfile.write(struct.pack("<4I", 16 + len(data), 1, 8, tag) + data)
                if not listing:
                    requests.append(self.rfile.readline())
                    while self.rfile.readline() not in (b"", b"\r\n"):
                        pass
                    self.wfile.write(b'HTTP/1.1 200 OK\r\nContent-Length: 15\r\n\r\n{"status":"ok"}')

        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "mux")
            with (serving(socketserver.UnixStreamServer(path, Mux)), patch.object(_ios, "_USBMUXD", path),
                  patch.dict(os.environ, IOS_UDID="test", PALMBENCH_PORT="8080")):
                self.assertEqual(agent.probe("ios"), {"target": "ios", "ready": True})
        self.assertEqual(requests[1]["DeviceID"], 7)
        self.assertEqual(requests[1]["PortNumber"], socket.htons(8080))
        self.assertEqual(requests[2], b"GET /health HTTP/1.1\r\n")
