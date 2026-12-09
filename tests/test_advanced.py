import asyncio
import base64
import io
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import numpy as np
from PIL import Image

from _loader import import_module

advanced = import_module("py.advanced")


def tensor(array):
    return advanced.torch.from_numpy(np.asarray(array, dtype=np.float32))


def part(image):
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(buffer.getvalue()).decode()}}


class Client:
    send_seed = True

    def __init__(self, parts):
        self.parts = parts
        self.calls = []
        self.closed = False

    async def generate_content(self, model, payload):
        self.calls.append((model, payload))
        return {"candidates": [{"content": {"role": "model", "parts": self.parts}}]}

    async def close(self):
        self.closed = True


class AdvancedTests(unittest.TestCase):
    def test_ui_cost_uses_returned_usage_instead_of_selected_resolution(self):
        client = Client([])
        response = {"candidates": [{"content": {"role": "model", "parts": [part(Image.new("RGB", (4, 4)))]}}],
                    "usageMetadata": {"promptTokenCount":1000, "cachedContentTokenCount":200, "thoughtsTokenCount":100,
                                      "candidatesTokensDetails":[{"modality":"IMAGE", "tokenCount":1120}, {"modality":"TEXT", "tokenCount":50}]}}
        client.generate_content = AsyncMock(return_value=response)
        with patch.object(advanced, "_load_json_config", return_value={}), patch.object(advanced, "_create_runtime_async_client", return_value=client):
            result = asyncio.run(advanced.NanoBanana3Advanced().generate(task="generate_edit", prompt="green", resolution="8K"))
        self.assertIn("$0.035955", result["ui"]["nanobanana_cost"][0])
        self.assertIn("4 × 4", result["ui"]["nanobanana_cost"][0])
        self.assertEqual(json.loads(result["result"][4])["usageMetadata"], response["usageMetadata"])

    def execute(self, parts, **kwargs):
        client = Client(parts)
        with patch.object(advanced, "_load_json_config", return_value={}), patch.object(advanced, "_create_runtime_async_client", return_value=client) as factory:
            result = asyncio.run(advanced.NanoBanana3Advanced().generate(**kwargs))
        self.assertTrue(client.closed)
        factory.assert_called_once_with("vapeur")
        return result["result"], client.calls[0][1]

    def test_mask_edit_keeps_unmasked_pixels_exact_and_metadata_correct(self):
        source = np.full((1, 4, 4, 3), 64 / 255, np.float32)
        mask = np.zeros((1, 4, 4), np.float32)
        mask[0, 1:3, 1:3] = 1
        result, payload = self.execute([part(Image.new("RGB", (4, 4), "red"))], task="masked_edit", prompt="red", images=tensor(source), mask=tensor(mask))
        actual = result[0].numpy()[0]
        np.testing.assert_array_equal(actual[mask[0] == 0], source[0][mask[0] == 0])
        np.testing.assert_array_equal(actual[1, 1], [1, 0, 0])
        parts = payload["contents"][0]["parts"]
        self.assertEqual(parts[0]["imageMetadata"]["referenceType"], "BASE_IMAGE")
        self.assertEqual(parts[1]["imageMetadata"]["referenceType"], "MASK")
        self.assertTrue(json.loads(result[4])["local_postprocessing"]["strict_mask"])

    def test_preserves_input_rgba_and_restores_half_transparency(self):
        source = np.ones((1, 4, 4, 4), np.float32)
        source[0, :, :, 3] = 128 / 255
        result, payload = self.execute([part(Image.new("RGBA", (4, 4), (0, 255, 0, 255)))], task="generate_edit", prompt="green", images=tensor(source), preserve_input_alpha=True)
        np.testing.assert_allclose(result[1].numpy(), 1 - source[:, :, :, 3])
        incoming = payload["contents"][0]["parts"][0]["inlineData"]["data"]
        with Image.open(io.BytesIO(base64.b64decode(incoming))) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((0, 0))[3], 128)

    def test_layers_keep_order_and_alpha_masks(self):
        result, payload = self.execute([part(Image.new("RGB", (4, 4), "white")), part(Image.new("RGBA", (4, 4), (255, 0, 0, 0)))], task="layers", images=tensor(np.zeros((1, 4, 4, 3))), background="TRANSPARENT")
        self.assertEqual(tuple(result[0].shape), (2, 4, 4, 3))
        np.testing.assert_array_equal(result[1].numpy()[0], np.zeros((4, 4)))
        np.testing.assert_array_equal(result[1].numpy()[1], np.ones((4, 4)))
        self.assertEqual(payload["generationConfig"]["imageConfig"]["background"], "AUTO")

    def test_upscale_sends_no_text_aspect_thinking_or_tools(self):
        _, payload = self.execute([part(Image.new("RGB", (4, 4)))], task="upscale", prompt="ignored", resolution="2K", aspect_ratio="16:9", search="web", images=tensor(np.zeros((1, 4, 4, 3))))
        self.assertEqual(payload["generationConfig"], {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"imageSize": "2K", "task": "UPSCALE"}})
        self.assertNotIn("tools", payload)
        self.assertNotIn("text", payload["contents"][0]["parts"][0])

    def test_svg_and_preview_decode_independently(self):
        svg = '<svg xmlns="http://www.w3.org/2000/svg"><g><text>Hi</text></g></svg>'
        result, _ = self.execute([{"inlineData": {"mimeType": "image/svg+xml", "data": base64.b64encode(svg.encode()).decode()}}, part(Image.new("RGB", (4, 4)))], task="svg", prompt="Hi")
        self.assertEqual(result[2], svg)
        self.assertEqual(tuple(result[0].shape), (1, 4, 4, 3))

    def test_conversation_preserves_signature_but_debug_omits_it(self):
        history = [{"role": "user", "parts": [{"text": "first"}]}, {"role": "model", "parts": [{"text": "first reply", "thoughtSignature": "prior-signature"}]}]
        image = part(Image.new("RGB", (4, 4)))
        image["thoughtSignature"] = "new-signature"
        result, payload = self.execute([image], task="generate_edit", prompt="next", conversation=history)
        self.assertEqual(payload["contents"][:2], history)
        self.assertEqual(len(history), 2)
        self.assertEqual(result[5][-1]["parts"][0]["thoughtSignature"], "new-signature")
        self.assertNotIn("new-signature", result[4])

    def test_calculated_size_and_search_payload(self):
        _, payload = self.execute([part(Image.new("RGB", (4, 4)))], task="generate_edit", prompt="test", resolution="2K", aspect_ratio="16:9", search="web+image")
        self.assertEqual(payload["generationConfig"]["imageConfig"]["imageSize"], "2720x1530")
        self.assertNotIn("aspectRatio", payload["generationConfig"]["imageConfig"])
        self.assertEqual(payload["tools"], [{"googleSearch": {"searchTypes": {"webSearch": {}, "imageSearch": {}}}}])

    def test_auto_dimensions_follow_image_ratio(self):
        self.assertEqual(advanced._output_size("8K", "auto", (1600, 900)), (10880, 6120))
        self.assertEqual(advanced._output_size("1K", "auto"), (1024, 1024))
        width, height = advanced._output_size("2K", "auto", (1200, 1000))
        self.assertLessEqual(abs(width - 1.2 * height), 1.1)
        self.assertLess(abs(width * height - 2048**2), 4096)

    def test_dynamic_references_keep_numeric_order_and_individual_dimensions(self):
        from comfy_api.latest import _io
        values = {"images": tensor(np.zeros((1, 4, 4, 3))),
                  "references.reference_10": tensor(np.zeros((1, 6, 7, 3))),
                  "references.reference_2": tensor(np.zeros((2, 8, 9, 3)))}
        _, _, v3_data = _io.get_finalized_class_inputs(advanced.NanoBanana3Advanced.INPUT_TYPES(), values)
        nested = _io.build_nested_inputs(values, v3_data)
        _, payload = self.execute([part(Image.new("RGB", (4, 4)))], task="generate_edit", prompt="edit", **nested)
        sizes = []
        for item in payload["contents"][0]["parts"]:
            if "inlineData" in item:
                with Image.open(io.BytesIO(base64.b64decode(item["inlineData"]["data"]))) as im:
                    sizes.append(im.size)
        self.assertEqual(sizes, [(4, 4), (9, 8), (9, 8), (7, 6)])

    def test_dynamic_references_allow_zero_and_thirteen(self):
        from comfy_api.latest import _io
        schema = advanced.NanoBanana3Advanced.INPUT_TYPES()
        self.assertNotIn("custom_size", schema["required"])
        _, _, v3_data = _io.get_finalized_class_inputs(schema, {})
        self.assertEqual(_io.build_nested_inputs({}, v3_data)["references"], {})
        source = tensor(np.zeros((1, 4, 4, 3)))
        refs = {f"reference_{i}": source for i in range(1, 14)}
        _, payload = self.execute([part(Image.new("RGB", (4, 4)))], task="generate_edit", prompt="edit", images=source, references=refs)
        self.assertEqual(sum("inlineData" in p for p in payload["contents"][0]["parts"]), 14)

    def test_strict_mask_automatically_uses_source_dimensions(self):
        _, payload = self.execute([part(Image.new("RGB", (6, 4)))], task="masked_edit", prompt="edit", resolution="4K", aspect_ratio="16:9", images=tensor(np.zeros((1, 4, 6, 3))), mask=tensor(np.ones((1, 4, 6))))
        self.assertEqual(payload["generationConfig"]["imageConfig"]["imageSize"], "6x4")

    def test_empty_svg_is_skipped_without_creating_a_file(self):
        self.assertEqual(advanced.NanoBananaSaveSVG().save(""), ("",))

    def test_invalid_mask_rejected_before_api_call(self):
        with patch.object(advanced, "_create_runtime_async_client") as factory:
            with self.assertRaisesRegex(ValueError, "entirely black"):
                asyncio.run(advanced.NanoBanana3Advanced().generate(task="masked_edit", prompt="red", images=tensor(np.zeros((1, 4, 4, 3))), mask=tensor(np.zeros((1, 4, 4)))))
            factory.assert_not_called()

    def test_strict_mask_refuses_silent_resizing(self):
        with self.assertRaisesRegex(ValueError, "dimensions"):
            self.execute([part(Image.new("RGB", (8, 8)))], task="masked_edit", prompt="red", images=tensor(np.zeros((1, 4, 4, 3))), mask=tensor(np.ones((1, 4, 4))))

    def test_svg_save_cannot_escape_output_or_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            stub = types.SimpleNamespace(get_output_directory=lambda: directory, get_save_image_path=lambda prefix, output: (output, prefix, 1, "", prefix))
            with patch.dict("sys.modules", {"folder_paths": stub}):
                node = advanced.NanoBananaSaveSVG()
                with self.assertRaisesRegex(ValueError, "inside"):
                    node.save("<svg/>", "../outside")
                first = node.save("<svg/>", "test")[0]
                second = node.save("<svg/>", "test")[0]
                self.assertNotEqual(first, second)
                self.assertEqual(Path(first).read_text(), "<svg/>")


if __name__ == "__main__":
    unittest.main()
