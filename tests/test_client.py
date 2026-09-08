import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from _loader import import_module

client_module = import_module("py.api.client")
nodes = import_module("py.nodes")


class RuntimeConfigTests(unittest.TestCase):
    def resolve(self, config, source=None):
        with patch.object(nodes, "_load_json_config", return_value=config):
            with patch.dict(os.environ, {}, clear=True):
                return nodes._resolve_runtime_client_kwargs(source)

    def test_provider_keys_are_isolated_and_backend_selects_source(self):
        config = {"api_source": "aihubmix", "vapeur_api_key": "v-key", "aihubmix_api_key": "a-key", "request_timeout": 90, "send_seed": False}
        result = self.resolve(config)
        self.assertEqual(result["api_key"], "a-key")
        self.assertEqual(result["base_url"], "https://aihubmix.com/gemini")
        self.assertEqual(result["auth_mode"], "x-goog-api-key")
        self.assertEqual(result["timeout"], 90)
        self.assertFalse(result["send_seed"])
        result = self.resolve(config, "vapeur")
        self.assertEqual(result["api_key"], "v-key")
        self.assertEqual(result["base_url"], "https://api.vapeur.ai")
        self.assertEqual(result["auth_mode"], "bearer")

    def test_missing_provider_key_does_not_reuse_other_or_google_key(self):
        with self.assertRaisesRegex(ValueError, "vapeur_api_key"):
            self.resolve({"aihubmix_api_key": "a", "google_api_key": "g", "api_key": "old"})

    def test_removed_sources_rejected(self):
        for source in ["configured", "google_official"]:
            with self.subTest(source=source), self.assertRaises(ValueError):
                self.resolve({}, source)

    def test_environment_key_and_json_priority(self):
        with patch.object(nodes, "_load_json_config", return_value={}):
            with patch.dict(os.environ, {"VAPEUR_API_KEY": "env"}, clear=True):
                self.assertEqual(nodes._resolve_runtime_client_kwargs()["api_key"], "env")
                with patch.object(nodes, "_load_json_config", return_value={"vapeur_api_key": "json"}):
                    self.assertEqual(nodes._resolve_runtime_client_kwargs()["api_key"], "json")

    def test_invalid_timeout_and_send_seed_rejected(self):
        for values in [{"request_timeout": 1}, {"send_seed": "invalid"}]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.resolve({"vapeur_api_key": "key", **values})


class ClientTransportTests(unittest.TestCase):
    def check_request(self, request, source):
        self.assertEqual(request.url.path, "/gemini/v1beta/models/gemini-test:generateContent")
        self.assertFalse(request.url.query)
        if source == "vapeur":
            self.assertEqual(request.url.host, "api.vapeur.ai")
            self.assertEqual(request.headers["Authorization"], "Bearer key")
            self.assertNotIn("x-goog-api-key", request.headers)
        else:
            self.assertEqual(request.url.host, "aihubmix.com")
            self.assertEqual(request.headers["x-goog-api-key"], "key")
            self.assertNotIn("Authorization", request.headers)
        self.assertEqual(json.loads(request.content), {"contents": []})
        return httpx.Response(200, json={"candidates": []})

    def test_sync_generation_both_providers(self):
        for source in ["vapeur", "aihubmix"]:
            with self.subTest(source=source):
                client = client_module.Client("key", api_source=source)
                client._client.close()
                client._client = httpx.Client(base_url=client.base_url, headers=client.build_headers("key", client.auth_mode), transport=httpx.MockTransport(lambda req: self.check_request(req, source)))
                try:
                    self.assertEqual(client.generate_content("gemini-test", {"contents": []}), {"candidates": []})
                finally:
                    client.close()

    def test_async_generation_both_providers(self):
        async def run():
            for source in ["vapeur", "aihubmix"]:
                client = client_module.AsyncClient("key", api_source=source)
                await client._client.aclose()
                client._client = httpx.AsyncClient(base_url=client.base_url, headers=client.build_headers("key", client.auth_mode), transport=httpx.MockTransport(lambda req: self.check_request(req, source)))
                try:
                    self.assertEqual(await client.generate_content("gemini-test", {"contents": []}), {"candidates": []})
                finally:
                    await client.close()
        asyncio.run(run())

    def test_models_uses_root_v1_and_bearer(self):
        def handle(request):
            self.assertEqual(str(request.url), "https://api.vapeur.ai/v1/models")
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["Authorization"], "Bearer key")
            return httpx.Response(200, json={"object": "list", "data": [{"id": "gemini-test"}]})
        client = client_module.Client("key")
        client._client.close()
        client._client = httpx.Client(transport=httpx.MockTransport(handle))
        try:
            self.assertEqual(client.list_models()["data"][0]["id"], "gemini-test")
        finally:
            client.close()

    def test_invalid_auth_mode_raises(self):
        with self.assertRaises(ValueError):
            client_module.Client("key", auth_mode="query")
