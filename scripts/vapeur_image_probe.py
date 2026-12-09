"""Probe Vapeur using the node's client and payload builder; never retry POSTs."""
import argparse
import asyncio
import base64
import io
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy
import PIL.Image
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT.parents[1]))

from py.nodes import NanoBanana3Node, _resolve_runtime_client_kwargs
from py.api import Client, NanoBananaAPIError, build_generation_payload, sanitize_response_for_debug
from py.api.capabilities import DEFAULT_SEED, DEFAULT_SYSTEM_PROMPT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemini-nano-banana-3")
    parser.add_argument("--list-models", action="store_true")
    parser.add_argument("--node", action="store_true", help="Run Nano Banana 3 through its node, using the configured timeout and provider.")
    parser.add_argument("--image", type=Path)
    parser.add_argument("--prompt", default="Generate an image of a red ceramic mug on a white table, with a blue circle printed on the mug. Also give a short description.")
    parser.add_argument("--resolution", default="1K")
    parser.add_argument("--aspect-ratio", default="1:1")
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--output", type=Path, default=ROOT / "tmp" / "vapeur-probes")
    args = parser.parse_args()
    if args.node and (args.model != NanoBanana3Node.MODEL_NAME or _resolve_runtime_client_kwargs()["api_source"] != "vapeur"):
        parser.error("--node requires gemini-nano-banana-3 and api_source=vapeur in the node config")
    kwargs = _resolve_runtime_client_kwargs("vapeur")
    kwargs["timeout"] = args.timeout
    client = Client(**kwargs)
    started = time.perf_counter()
    run_dir = None
    try:
        if args.list_models:
            payload = client.list_models()
            models = payload.get("data", payload.get("models", []))
            names = [m.get("id", m.get("name", "")) for m in models]
            print(json.dumps([n for n in names if "banana" in n.lower() or "image" in n.lower()], ensure_ascii=False))
            return 0
        images = None
        if args.image:
            with PIL.Image.open(args.image) as image:
                images = torch.from_numpy(numpy.array(image.convert("RGB"), dtype=numpy.float32) / 255.0).unsqueeze(0)
        payload = build_generation_payload(
            args.prompt, images=images, aspect_ratio=args.aspect_ratio, resolution=args.resolution,
            seed=DEFAULT_SEED if args.node and kwargs["send_seed"] else None,
            system_prompt=DEFAULT_SYSTEM_PROMPT if args.node else None,
        )
        run_dir = args.output / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        run_dir.mkdir(parents=True, exist_ok=False)
        (run_dir / "request.json").write_text(json.dumps(sanitize_response_for_debug(payload), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Submitting one request: model={args.model}, node={args.node}", flush=True)
        if args.node:
            result = asyncio.run(NanoBanana3Node().generate(args.prompt, images=images, aspect_ratio=args.aspect_ratio, resolution=args.resolution))
            node_images, node_text, response_json = result["result"]
            response = json.loads(response_json)
        else:
            response = client.generate_content(args.model, payload)
        summary = {"model": args.model, "http_status": 200, "elapsed_s": round(time.perf_counter() - started, 2), "images": []}
        if args.node:
            for index, tensor in enumerate(node_images):
                image = PIL.Image.fromarray(numpy.clip(tensor.cpu().numpy() * 255.0, 0, 255).astype(numpy.uint8))
                destination = run_dir / f"image-{index + 1}.png"
                image.save(destination)
                summary["images"].append({"path": str(destination), "size": list(image.size), "mode": image.mode})
            summary["text"] = node_text
        for candidate in ([] if args.node else response.get("candidates", [])):
            for part in candidate.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if not inline or part.get("thought"):
                    continue
                data = base64.b64decode(inline["data"])
                with PIL.Image.open(io.BytesIO(data)) as image:
                    image.load()
                    destination = run_dir / f"image-{len(summary['images']) + 1}.png"
                    image.save(destination)
                    summary["images"].append({"path": str(destination), "size": list(image.size), "mode": image.mode})
        (run_dir / "response.json").write_text(json.dumps(sanitize_response_for_debug(response), ensure_ascii=False, indent=2), encoding="utf-8")
        (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 0 if summary["images"] else 2
    except (NanoBananaAPIError, TimeoutError, ConnectionError, ValueError) as exc:
        message = str(exc).replace(kwargs["api_key"], "<redacted>")
        summary = {"model": args.model, "elapsed_s": round(time.perf_counter() - started, 2), "error": message}
        if run_dir is not None:
            (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False), flush=True)
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
