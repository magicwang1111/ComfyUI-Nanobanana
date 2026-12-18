import asyncio
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from unittest.mock import patch

import httpx
from _loader import import_module

client = import_module("py.api.client")


class Interrupted(httpx.SyncByteStream, httpx.AsyncByteStream):
    def __init__(self, size):
        self.size = size

    def __iter__(self):
        yield b"x" * self.size
        raise httpx.RemoteProtocolError("peer closed connection without sending complete message body")

    async def __aiter__(self):
        for block in self:
            yield block


class TruncationTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.trace = "request-123"
        self.received = 4843461
        self.status = 200
        self.result = {"candidates": [{"content": {"parts": [{"text": "original"}]}}]}
        self.lookup = {"trace_id": self.trace, "response": self.result}

    def respond(self, request):
        self.calls.append(request.method)
        if request.method == "GET":
            self.assertEqual(str(request.url), "https://api.vapeur.ai/results/request-123")
            return httpx.Response(200, json=self.lookup)
        return httpx.Response(self.status, stream=Interrupted(self.received), headers={
            "content-length": str(self.received + 16384), "x-trace-id": self.trace})

    def run_generation(self, asynchronous=False, **options):
        if asynchronous:
            async def run():
                c = client.AsyncClient("dummy", **options)
                await c.close()
                async with httpx.AsyncClient(base_url=c.base_url, transport=httpx.MockTransport(self.respond)) as c._client:
                    return await c.generate_content("gemini-nano-banana-3", {})
            return asyncio.run(run())
        c = client.Client("dummy", **options)
        c.close()
        with httpx.Client(base_url=c.base_url, transport=httpx.MockTransport(self.respond)) as c._client:
            return c.generate_content("gemini-nano-banana-3", {})

    def test_original_incidents(self):
        for asynchronous, self.received in [(False, 4843461), (True, 6408488)]:
            self.calls.clear()
            with self.assertLogs(client.LOG, "INFO") as logs, self.assertRaises(client.IncompleteResponseError) as caught:
                self.run_generation(asynchronous)
            self.assertIn("trace_id=request-123", logs.output[0])
            self.assertNotIn("dummy", str(logs.output))
            self.assertEqual(self.calls, ["POST"])
            self.assertEqual(caught.exception.received, self.received)
            self.assertEqual(caught.exception.missing, 16384)
            self.assertEqual(caught.exception.expected, self.received + 16384)

    def test_recover_only_matching_result(self):
        for asynchronous in (True, False):
            self.calls.clear()
            result = self.run_generation(asynchronous, result_path="/results/{trace_id}")
            self.assertEqual(result, self.result)
            self.assertEqual(self.calls, ["POST", "GET"])
        self.calls.clear()
        self.lookup["trace_id"] = "different"
        with self.assertRaises(client.IncompleteResponseError):
            self.run_generation(True, result_path="/results/{trace_id}", allow_paid_retry=True)
        self.assertEqual(self.calls, ["POST", "GET"])

    def test_reject_unsafe_options(self):
        for path in ("https://elsewhere/{trace_id}", "//elsewhere/{trace_id}", "/../{trace_id}", "/tasks"):
            with self.assertRaises(ValueError):
                client.Client("dummy", result_path=path)
        with self.assertRaises(ValueError):
            client.Client("dummy", allow_paid_retry="false")
        self.trace = "../../unsafe"
        with self.assertRaises(client.IncompleteResponseError) as caught:
            self.run_generation(result_path="/results/{trace_id}")
        self.assertIsNone(caught.exception.trace_id)
        self.assertEqual(self.calls, ["POST"])

    def test_paid_retry_capped_and_only_for_200(self):
        with patch.object(client.asyncio, "sleep"), patch.object(client.time, "sleep"):
            for asynchronous in (False, True):
                for self.status in (200, 503):
                    self.calls.clear()
                    with self.assertRaises(client.IncompleteResponseError):
                        self.run_generation(asynchronous, allow_paid_retry=True)
                    self.assertEqual(self.calls, ["POST"] * (2 if self.status == 200 else 1))

    def test_real_http_disconnect(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Length", "4859845")
                self.send_header("X-Trace-Id", "local-trace")
                self.end_headers()
                self.wfile.write(b"x" * 4843461)

        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with patch.dict("os.environ", {"NO_PROXY": "127.0.0.1"}):
                    c = client.Client("dummy", timeout=3, base_url=f"http://127.0.0.1:{server.server_port}")
                try:
                    with self.assertRaises(client.IncompleteResponseError) as caught:
                        c.generate_content("gemini-nano-banana-3", {})
                    self.assertEqual(caught.exception.missing, 16384)
                    self.assertEqual(caught.exception.trace_id, "local-trace")
                finally:
                    c.close()
            finally:
                server.shutdown()
                thread.join(3)
