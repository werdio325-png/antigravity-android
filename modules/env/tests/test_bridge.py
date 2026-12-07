#!/usr/bin/env python3
"""
test_bridge.py - Unit tests for System Gateway client and command formatting.
"""
import unittest
import os
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_ROOT = os.path.dirname(TESTS_DIR)
sys.path.insert(0, os.path.join(ENV_ROOT, "bridge"))

import client
import commands

class TestBridge(unittest.TestCase):
    def test_01_command_fallback(self):
        # Sending command to offline gateway returns fallback dictionary without raising exception
        offline_url = "http://127.0.0.1:59998/gateway"
        res = client.send_command("notify", {"title": "Title", "progress": 50}, gateway_url=offline_url)
        self.assertIn("fallback", res)
        self.assertEqual(res["packet"]["command"], "notify")
        self.assertEqual(res["packet"]["payload"]["title"], "Title")
        self.assertEqual(res["packet"]["payload"]["progress"], 50)

    def test_02_open_url_format(self):
        offline_url = "http://127.0.0.1:59998/gateway"
        res = client.send_command("open_url", {"url": "https://antigravity.google/auth"}, gateway_url=offline_url)
        self.assertEqual(res["packet"]["command"], "open_url")
        self.assertEqual(res["packet"]["payload"]["url"], "https://antigravity.google/auth")

    def test_03_wakelock_format(self):
        offline_url = "http://127.0.0.1:59998/gateway"
        res = client.send_command("wakelock", {"action": "acquire", "tag": "build_apk"}, gateway_url=offline_url)
        self.assertEqual(res["packet"]["command"], "wakelock")
        self.assertEqual(res["packet"]["payload"]["action"], "acquire")

    def test_04_commands_type_hints(self):
        import typing
        hints = typing.get_type_hints(commands.notify)
        self.assertIn("title", hints)
        self.assertIn("return", hints)

    def test_05_commands_methods_callable(self):
        # All command methods should construct valid packets
        self.assertTrue(callable(commands.notify))
        self.assertTrue(callable(commands.cancel_notify))
        self.assertTrue(callable(commands.open_url))
        self.assertTrue(callable(commands.wakelock))
        self.assertTrue(callable(commands.clipboard_set))
        self.assertTrue(callable(commands.clipboard_get))
        self.assertTrue(callable(commands.system_info))

    def test_06_resolve_gateway_token_env_and_file(self):
        import tempfile
        orig_env = os.environ.get("AGY_GATEWAY_TOKEN")
        orig_home = os.environ.get("HOME")
        try:
            os.environ["AGY_GATEWAY_TOKEN"] = "env-secret-token"
            self.assertEqual(client.resolve_gateway_token(), "env-secret-token")

            os.environ.pop("AGY_GATEWAY_TOKEN", None)
            with tempfile.TemporaryDirectory() as tmpdir:
                logs_dir = os.path.join(tmpdir, "logs")
                os.makedirs(logs_dir, exist_ok=True)
                with open(os.path.join(logs_dir, "gateway.token"), "w", encoding="utf-8") as f:
                    f.write("file-secret-token\n")
                os.environ["HOME"] = tmpdir
                self.assertEqual(client.resolve_gateway_token(), "file-secret-token")
        finally:
            if orig_env is None:
                os.environ.pop("AGY_GATEWAY_TOKEN", None)
            else:
                os.environ["AGY_GATEWAY_TOKEN"] = orig_env
            if orig_home is None:
                os.environ.pop("HOME", None)
            else:
                os.environ["HOME"] = orig_home

    def test_07_send_command_sends_auth_token_header(self):
        import http.server
        import json
        import threading

        expected_token = "test-gateway-token-0123456789abcdef"
        received = {}

        class AuthGatewayHandler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                tok = self.headers.get("X-AGY-Token")
                received["token"] = tok
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length) if length > 0 else b"{}"
                received["body"] = json.loads(body.decode("utf-8"))
                if tok != expected_token:
                    resp = json.dumps({"ok": False, "error": "unauthorized"}).encode("utf-8")
                    self.send_response(401)
                else:
                    resp = json.dumps({"ok": True, "echo": received["body"]["command"]}).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(resp)))
                self.end_headers()
                self.wfile.write(resp)

            def log_message(self, format, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), AuthGatewayHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{port}/gateway"
            res_ok = client.send_command("system_info", {}, gateway_url=url, token=expected_token)
            self.assertTrue(res_ok.get("ok"))
            self.assertEqual(received.get("token"), expected_token)

            res_bad = client.send_command("system_info", {}, gateway_url=url, token="wrong-token")
            self.assertFalse(res_bad.get("ok"))
        finally:
            server.shutdown()
            server.server_close()

if __name__ == "__main__":
    unittest.main()
