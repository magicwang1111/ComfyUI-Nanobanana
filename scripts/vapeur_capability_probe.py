"""Run resumable, non-retrying Nano Banana 3 capability checks against Vapeur."""
import argparse
import base64
import hashlib
import html
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT.parents[1]))
from py.api import Client, NanoBananaAPIError
from py.nodes import _resolve_runtime_client_kwargs

MODEL = "gemini-nano-banana-3"
MUG = ROOT / "examples/assets/nanobanana3/mug.png"


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def sanitized(value):
    if isinstance(value, dict):
        return {k: (f"<omitted {len(v)} chars>" if k in {"data", "thoughtSignature", "thought_signature"} and isinstance(v, str) else sanitized(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitized(v) for v in value]
    return value


def svg_dependencies(raw):
    source = raw.decode("utf-8")
    return [url for url in re.findall(r"https?://[^\s\"'<>;)]+", source) if url not in {"http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"}]


def fixtures(folder):
    folder.mkdir(parents=True, exist_ok=True)
    scene = Image.new("RGB", (1024, 1024), "#eee5d4")
    d = ImageDraw.Draw(scene)
    d.ellipse((120, 250, 400, 530), fill="#dd2020")
    d.rectangle((580, 290, 850, 560), fill="#1851dd")
    d.polygon([(370, 860), (650, 860), (510, 600)], fill="#20a348")
    scene.save(folder / "scene.png")
    marked = scene.copy()
    ImageDraw.Draw(marked).ellipse((545, 250, 885, 600), outline="magenta", width=12)
    marked.save(folder / "marked.png")
    alpha = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    d = ImageDraw.Draw(alpha)
    d.rounded_rectangle((260, 230, 764, 794), radius=90, fill=(220, 40, 30, 255))
    d.ellipse((410, 400, 610, 600), fill=(20, 70, 230, 128))
    alpha.save(folder / "alpha.png")
    mask = Image.new("L", (1024, 1024), 0)
    ImageDraw.Draw(mask).ellipse((350, 425, 665, 745), fill=255)
    mask.save(folder / "mask.png")
    scene_mask = Image.new("L", (1024, 1024), 0)
    ImageDraw.Draw(scene_mask).rectangle((100, 230, 420, 550), fill=255)
    scene_mask.save(folder / "scene-mask.png")
    Image.new("L", (1024, 1024), 0).save(folder / "black-mask.png")
    with Image.open(MUG) as image:
        image.resize((2048, 2048), Image.Resampling.LANCZOS).save(folder / "mug-2k.png")


def image_part(path, reference=None):
    mime = "image/jpeg" if path.suffix.lower() in {".jpg", ".jpeg"} else "image/png"
    part = {"inlineData": {"mimeType": mime, "data": base64.b64encode(path.read_bytes()).decode("ascii")}}
    if reference:
        part["imageMetadata"] = {"referenceType": reference}
    return part


def cases(folder):
    scene, alpha, mask = (folder / n for n in ("scene.png", "alpha.png", "mask.png"))
    result = {}

    def add(name, prompt, images=(), config=None, thinking=None, tools=None, expected=None, png=False):
        parts = [image_part(p) for p in images]
        if prompt:
            parts.append({"text": prompt})
        generation = {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": config or {"imageSize": "1K"}}
        if thinking:
            generation["thinkingConfig"] = {"thinkingLevel": thinking, "includeThoughts": True}
        if png:
            generation["responseFormat"] = {"image": {"mimeType": "IMAGE_PNG"}}
        payload = {"contents": [{"role": "user", "parts": parts}], "generationConfig": generation}
        if tools:
            payload["tools"] = tools
        result[name] = {"payload": payload, "expected": expected or {"kind": "image"}}

    for size, px in [("512", 512), ("1K", 1024), ("2K", 2048), ("4K", 4096), ("8K", 8192)]:
        add("resolution_" + size, "Generate a clean blue ceramic teapot with a yellow star on a white tabletop. Also describe it in one sentence.", config={"imageSize": size, "aspectRatio": "1:1"}, expected={"kind": "size", "size": [px, px]})
    add("custom_1536x1024", "Generate a blue ceramic teapot on a white tabletop.", config={"imageSize": "1536x1024"}, expected={"kind": "size", "size": [1536, 1024], "experimental": True})
    add("transparent_generate", "A single brass compass game icon isolated on transparent background. Crisp edges, no checkerboard, no drop shadow.", config={"imageSize": "1K", "background": "TRANSPARENT"}, expected={"kind": "alpha"})
    for background in ["TRANSPARENT", "AUTO", "OPAQUE"]:
        add("alpha_edit_" + background.lower(), "Change the red rounded square to emerald green, preserve its shape and the blue circle. Keep the existing transparency unless an opaque output is requested.", [alpha], {"imageSize": "1K", "background": background}, expected={"kind": "opaque" if background == "OPAQUE" else "alpha", "alpha_reference": str(alpha)})
    add("edit_replace", "Replace the blue circle printed on the red mug with a gold five-pointed star. Preserve the mug, lighting and background.", [MUG])
    add("edit_remove", "Remove the mug entirely and inpaint the white tabletop naturally. Preserve the window and room background.", [MUG])
    add("edit_add", "Add one silver teaspoon on the table to the left of the red mug. Preserve the mug, blue circle and background.", [MUG])
    add("edit_style", "Transform this photo into a watercolor illustration, preserving the precise scene composition and objects.", [MUG])
    add("edit_two_references", "Use the first image as the base photo. Replace the blue circle on the mug with a small version of the green triangle from the second reference image. Preserve everything else in the first photo.", [MUG, scene])
    add("hard_mask", "Replace the blue circle inside the masked region with a gold five-pointed star. Preserve every unmasked pixel exactly.", [], {"imageSize": "1K"}, expected={"kind": "mask", "base": str(MUG), "mask": str(mask)}, png=True)
    result["hard_mask"]["payload"]["contents"][0]["parts"][:0] = [image_part(MUG, "BASE_IMAGE"), image_part(mask, "MASK")]
    for name, mask_path in [("hard_mask_flat", folder / "scene-mask.png"), ("hard_mask_invalid_black", folder / "black-mask.png")]:
        add(name, "Change the red circle to bright yellow. Keep all other pixels exactly unchanged.", config={"imageSize": "1K"}, expected={"kind": "mask", "base": str(scene), "mask": str(mask_path)}, png=True)
        result[name]["payload"]["contents"][0]["parts"][:0] = [image_part(scene, "BASE_IMAGE"), image_part(mask_path, "MASK")]
    result["hard_mask_invalid_black"]["expected"] = {"kind": "reject", "status": 400}
    add("layers", "Decompose this image into exactly 4 separate full-canvas registered layers, keeping all objects at EXACT original pixel positions and sizes: layer 0 clean beige background with all shapes removed, layer 1 only the red circle on transparency, layer 2 only the blue square on transparency, layer 3 only the green triangle on transparency. Return four separate images, not a contact sheet.", [scene], {"imageSize": "1K", "background": "AUTO"}, "HIGH", expected={"kind": "layers", "count": 4, "base": str(scene)}, png=True)
    add("segment_single", "Segment and extract only the red circle onto a transparent background. Keep its exact original canvas coordinates, scale and color. Remove all other shapes and background.", [scene], {"imageSize": "1K", "background": "TRANSPARENT"}, expected={"kind": "alpha"})
    add("segment_multi", "Extract the red circle, blue square and green triangle onto three SEPARATE full-canvas transparent images, one shape per image. Preserve original positions and sizes. Do not return a montage.", [scene], {"imageSize": "1K", "background": "TRANSPARENT"}, "HIGH", expected={"kind": "layers", "count": 3})
    add("segment_markup", "Extract only the object circled by the magenta marker onto a transparent background. Remove the magenta annotation and all other objects. Preserve the target's original canvas position and size.", [folder / "marked.png"], {"imageSize": "1K", "background": "TRANSPARENT"}, expected={"kind": "alpha"})
    add("dense_instances", "Output a pixel-aligned dense instance segmentation RGB map: red circle becomes solid yellow, blue square becomes solid magenta, green triangle becomes solid cyan, all background becomes solid black. No outlines, shading, textures or legend.", [scene], thinking="HIGH")
    add("depth", "Produce a pixel-aligned metric depth map using a continuous rainbow gradient: black 0m, dark red 0.38m, red 0.80m, orange 1.28m, yellow 1.83m, green 3.23m, cyan 5.28m, blue 8.71m, magenta 16.5m, pale pink 50m, white infinity. Remove original colors, texture and lighting. Output only the map without labels.", [MUG], thinking="HIGH")
    add("normals", "Generate a camera-space 3D surface normal map aligned 1:1 to this image. +x right, +y up, +z toward viewer; R=(1-nx)/2*255, G=(1+ny)/2*255, B=(1+nz)/2*255. Camera-facing surfaces light blue (128,128,255). Strip all original texture, color, lighting and shadows. No labels.", [MUG], thinking="HIGH")
    for size, source, px in [("2K", MUG, 2048), ("4K", MUG, 4096), ("8K", folder / "mug-2k.png", 8192)]:
        add("upscale_" + size, None, [source], {"task": "UPSCALE", "imageSize": size}, expected={"kind": "size", "size": [px, px], "base": str(source)})
    add("svg", "A minimalist editable vector poster: navy background, geometric orange saxophone, live editable text JAZZ 2026. Use separate logical SVG groups for background, instrument and text. Return a self-contained layered SVG plus flattened PNG preview.", config={"task": "SVG_LAYERING", "imageSize": "1K", "aspectRatio": "1:1"}, thinking="MEDIUM", expected={"kind": "svg"})
    for level in ["MINIMAL", "MEDIUM", "HIGH"]:
        add("thinking_" + level.lower(), "Generate a simple illustration with exactly three colored cubes, stacked red on blue on green. Provide one sentence describing the arrangement.", thinking=level)
    add("search_web", "Use Google Search to look up the height and location of the Eiffel Tower, then generate a small illustrated fact card with those facts and cite your sources.", tools=[{"googleSearch": {"searchTypes": {"webSearch": {}}}}], expected={"kind": "grounding"})
    add("search_image", "Use Google Image Search for the Sydney Opera House, then generate a travel illustration accurately showing its roof shells. Cite image sources.", tools=[{"googleSearch": {"searchTypes": {"imageSearch": {}}}}], expected={"kind": "grounding"})
    for ratio in ["1:8", "8:1"]:
        add("ratio_" + ratio.replace(":", "_"), "Generate a geometric landscape with mountains, clouds and a red sun, composed for this very elongated canvas.", config={"imageSize": "1K", "aspectRatio": ratio}, expected={"kind": "ratio", "ratio": ratio})
    add("reference_14", "These 14 references show the same three geometric shapes. Make one illustration with exactly those three shapes, recoloring the red circle yellow and leaving the blue square and green triangle unchanged.", [scene] * 14)
    video = folder / "scene.mp4"
    if video.exists():
        add("video_input", "From this video create one image preserving the shapes and positions, but change the blue square to orange.")
        result["video_input"]["payload"]["contents"][0]["parts"].insert(0, {"inlineData": {"mimeType": "video/mp4", "data": base64.b64encode(video.read_bytes()).decode("ascii")}})
    add("multi_turn_first", "Replace the blue circle on the mug with a gold star. Preserve everything else.", [MUG])
    add("multi_turn_edit", "Now replace the gold star with a purple heart. Preserve everything else in the most recent model image.")
    result["multi_turn_edit"]["prior_case"] = "multi_turn_first"
    add("alpha_edit_strict", "Change ONLY the red RGB color of the rounded square to green. Preserve the entire original alpha channel pixel-for-pixel, including the blue disk which has alpha=128 (50 percent transparency). The blue disk must remain semi-transparent. Do not flatten or make it opaque. Outside remains fully transparent.", [alpha], {"imageSize": "1K", "background": "TRANSPARENT"}, expected={"kind": "alpha", "alpha_reference": str(alpha)})
    photo = folder.parent / "edit_add/output-0.jpg"
    if photo.exists():
        add("layers_photo", "Decompose this photo into exactly 3 separate full-canvas registered layers. Layer 0: clean tabletop and background with both mug and spoon removed and inpainted. Layer 1: only the red mug including handle and its blue circle, isolated on transparent background. Layer 2: only the silver teaspoon isolated on transparent background. Preserve exact positions, sizes and original canvas dimensions. Return 3 separate images, no montage.", [photo], {"imageSize": "1K", "background": "AUTO"}, "HIGH", expected={"kind": "layers", "count": 3, "base": str(photo)}, png=True)
    add("segment_photo", "Extract only the red ceramic mug including handle and blue circle, preserving its exact location and size. Remove all background including the inside of the handle. Return a transparent cutout on the original full canvas.", [MUG], {"imageSize": "1K", "background": "TRANSPARENT"}, expected={"kind": "alpha"})
    return result


def inspect_response(response, folder, expected):
    assets, texts, groundings = [], [], []
    for candidate in response.get("candidates", []):
        if candidate.get("groundingMetadata"):
            groundings.append(candidate["groundingMetadata"])
        for part in candidate.get("content", {}).get("parts", []):
            if part.get("thought"):
                continue
            if "text" in part:
                texts.append(part["text"])
            inline = part.get("inlineData") or part.get("inline_data")
            if not inline:
                continue
            mime = inline.get("mimeType", inline.get("mime_type", ""))
            raw = base64.b64decode(inline["data"])
            path = folder / (f"output-{len(assets)}" + {"image/png": ".png", "image/jpeg": ".jpg", "image/svg+xml": ".svg"}.get(mime, ".bin"))
            path.write_bytes(raw)
            asset = {"path": str(path), "mime": mime, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            if "svg" in mime:
                root = ET.fromstring(raw)
                tags = [el.tag.split("}")[-1] for el in root.iter()]
                asset.update(groups=tags.count("g"), texts=tags.count("text"), embedded_images=tags.count("image"), svg_root=root.tag.split("}")[-1])
                asset["external_dependencies"] = svg_dependencies(raw)
                asset["self_contained"] = not asset["external_dependencies"]
            else:
                with Image.open(path) as im:
                    im.load()
                    asset.update(size=list(im.size), mode=im.mode)
                    if "A" in im.getbands() or "transparency" in im.info:
                        alpha = np.array(im.convert("RGBA").getchannel("A"))
                        asset.update(alpha_min=int(alpha.min()), alpha_max=int(alpha.max()), transparent_fraction=float(np.mean(alpha == 0)), partial_alpha_fraction=float(np.mean((alpha > 0) & (alpha < 255))))
                    if im.size == (1024, 1024) and expected.get("alpha_reference"):
                        with Image.open(expected["alpha_reference"]) as reference:
                            asset["alpha_exact_fraction"] = float(np.mean(np.array(im.convert("RGBA"))[:, :, 3] == np.array(reference)[:, :, 3]))
                    if expected["kind"] == "mask" and im.size == (1024, 1024):
                        with Image.open(expected["base"]) as reference, Image.open(expected["mask"]) as mask:
                            difference = np.abs(np.array(im.convert("RGB"), dtype=np.int16) - np.array(reference.convert("RGB"), dtype=np.int16))
                            outside = np.array(mask) <= 127
                            asset.update(unmasked_exact_fraction=float(np.mean(np.all(difference[outside] == 0, axis=1))), unmasked_mae=float(difference[outside].mean()), masked_mae=float(difference[~outside].mean()))
                    if expected.get("base") and expected["kind"] == "size":
                        with Image.open(expected["base"]) as reference:
                            a = np.array(im.convert("RGB").resize((256, 256)), dtype=np.float32)
                            b = np.array(reference.convert("RGB").resize((256, 256)), dtype=np.float32)
                            asset["composition_mae_256"] = float(np.abs(a-b).mean())
            assets.append(asset)
    raster = [a for a in assets if "size" in a]
    transparent = [a for a in raster if a.get("alpha_min", 255) < 255 and a.get("alpha_max", 0) > 0]
    kind = expected["kind"]
    verified = bool(raster)
    if kind == "size":
        verified = bool(raster) and raster[0]["size"] == expected["size"]
    elif kind == "alpha":
        verified = bool(transparent)
    elif kind == "opaque":
        verified = bool(raster) and not transparent
    elif kind == "mask":
        verified = any(a.get("unmasked_exact_fraction") == 1 and a.get("masked_mae", 0) > 1 for a in raster)
    elif kind == "layers":
        verified = len(raster) == expected["count"] and len(transparent) >= expected["count"] - (1 if expected.get("base") else 0) and len({tuple(a["size"]) for a in raster}) == 1
        if verified and expected.get("base"):
            canvas = Image.open(raster[0]["path"]).convert("RGBA")
            for layer in raster[1:]:
                with Image.open(layer["path"]) as im:
                    canvas = Image.alpha_composite(canvas, im.convert("RGBA"))
            canvas.save(folder / "recomposited.png")
            with Image.open(expected["base"]) as ref:
                if ref.size == canvas.size:
                    raster[0]["recomposite_mae"] = float(np.abs(np.array(canvas.convert("RGB"), dtype=np.int16) - np.array(ref.convert("RGB"), dtype=np.int16)).mean())
    elif kind == "svg":
        verified = bool(raster) and any(a.get("groups", 0) > 0 and a.get("texts", 0) > 0 and a.get("svg_root") == "svg" for a in assets)
    elif kind == "grounding":
        verified = bool(raster) and bool(groundings)
    elif kind == "ratio":
        w, h = map(int, expected["ratio"].split(":"))
        verified = bool(raster) and abs(raster[0]["size"][0] / raster[0]["size"][1] - w/h) < 0.01
    elif kind == "reject":
        verified = False
    return {"structural_check": verified, "assets": assets, "text": "\n".join(texts), "grounding": groundings, "usage": response.get("usageMetadata"), "modelVersion": response.get("modelVersion"), "note": "Structural checks do not establish semantic accuracy or metric depth ground truth."}


def run_case(name, case, folder, timeout):
    destination = folder / name
    if destination.exists():
        print(f"SKIP {name}: existing record; no automatic resubmission", flush=True)
        return
    destination.mkdir()
    write_json(destination / "request.json", sanitized(case))
    write_json(destination / "state.json", {"state": "submitted", "model": MODEL})
    kwargs = _resolve_runtime_client_kwargs("vapeur")
    kwargs["timeout"] = timeout
    started = time.perf_counter()
    client = Client(**kwargs)
    summary = {"case": name, "expected": case["expected"]}
    try:
        if case.get("prior_case"):
            previous = folder / case["prior_case"] / "conversation.json"
            if not previous.exists():
                raise ValueError("Prior conversation with intact thought signatures is unavailable; do not fabricate signatures.")
            case["payload"]["contents"] = json.loads(previous.read_text(encoding="utf-8")) + case["payload"]["contents"]
            write_json(destination / "request.json", sanitized(case))
        response = client.generate_content(MODEL, case["payload"])
        summary["http_status"] = 200
        summary["request_seconds"] = round(time.perf_counter() - started, 2)
        write_json(destination / "response.json", sanitized(response))
        if name == "multi_turn_first":
            write_json(destination / "conversation.json", case["payload"]["contents"] + [response["candidates"][0]["content"]])
        summary.update(inspect_response(response, destination, case["expected"]))
    except Exception as exc:
        summary.update(error=str(exc).replace(kwargs["api_key"], "<redacted>")[:3000], error_type=type(exc).__name__)
        if isinstance(exc, NanoBananaAPIError):
            summary["http_status"] = exc.status_code
            if case["expected"]["kind"] == "reject":
                summary["structural_check"] = exc.status_code == case["expected"]["status"]
    finally:
        client.close()
    summary["elapsed_seconds"] = round(time.perf_counter() - started, 2)
    write_json(destination / "summary.json", summary)
    write_json(destination / "state.json", {"state": "completed" if summary.get("http_status") == 200 else "failed_or_uncertain"})
    print(json.dumps({"case": name, "status": summary.get("http_status"), "seconds": summary["elapsed_seconds"], "check": summary.get("structural_check"), "assets": [{k: a[k] for k in ("mime", "size", "mode", "alpha_min", "unmasked_exact_fraction") if k in a} for a in summary.get("assets", [])], "error": summary.get("error")}, ensure_ascii=False), flush=True)


def report(folder):
    summaries = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*/summary.json"))]
    write_json(folder / "results.json", summaries)
    cards, tiles, lines = [], [], ["# Vapeur Nano Banana 3 capability checks", "", "Structural validation only; semantic and metric accuracy require review. No automatic POST retries.", "", "| Case | HTTP | Seconds | Structural check | Output |", "|---|---|---|---|---|"]
    for s in summaries:
        name = s["case"]
        expected = s["expected"]
        if expected["kind"] == "reject":
            s["structural_check"] = s.get("http_status") == expected["status"]
        for a in s.get("assets", []):
            if a.get("svg_root"):
                a["external_dependencies"] = svg_dependencies(Path(a["path"]).read_bytes())
                a["self_contained"] = not a["external_dependencies"]
            if expected.get("alpha_reference") and "size" in a:
                with Image.open(a["path"]) as im, Image.open(expected["alpha_reference"]) as ref:
                    if im.size == ref.size:
                        original = np.array(ref.convert("RGBA"))[:, :, 3]
                        actual = np.array(im.convert("RGBA"))[:, :, 3]
                        partial = (original > 0) & (original < 255)
                        a["original_partial_alpha_mean_after"] = float(actual[partial].mean())
                        a["original_partial_alpha_exact_fraction"] = float(np.mean(actual[partial] == original[partial]))
            if expected["kind"] == "mask" and "size" in a:
                with Image.open(a["path"]) as edited, Image.open(expected["base"]) as ref, Image.open(expected["mask"]) as mask:
                    if edited.size == ref.size == mask.size:
                        binary_mask = mask.point(lambda value: 255 if value > 127 else 0)
                        composite = Image.composite(edited.convert("RGB"), ref.convert("RGB"), binary_mask)
                        composite.save(folder / name / "locally-composited-exact.png")
                        outside = np.array(binary_mask) == 0
                        a["local_composite_unmasked_exact_fraction"] = float(np.mean(np.all(np.array(composite)[outside] == np.array(ref.convert("RGB"))[outside], axis=1)))
        write_json(folder / name / "summary.json", s)
        output = []
        previews = []
        for a in s.get("assets", []):
            path = Path(a["path"])
            link = path.relative_to(folder).as_posix()
            output.append(f"[{a['mime']}]({link}) " + str(a.get("size", "SVG")))
            if "size" not in a:
                continue
            with Image.open(path) as im:
                im.thumbnail((280, 250))
                rgba = im.convert("RGBA")
                tile = Image.new("RGB", (300, 300), "white")
                d = ImageDraw.Draw(tile)
                for y in range(0, 260, 16):
                    for x in range(0, 300, 16):
                        d.rectangle((x, y, x+15, y+15), fill="#dddddd" if (x//16+y//16)%2 else "#f8f8f8")
                tile.paste(rgba, ((300-rgba.width)//2, (260-rgba.height)//2), rgba)
                d.text((6, 268), name + " / " + path.stem, fill="black")
                d.text((6, 283), f"{a['mode']} {a['size']}", fill="black")
                thumb = path.with_name(path.stem + "-preview.jpg")
                tile.save(thumb)
                tiles.append(tile)
                previews.append(f'<a href="{html.escape(link)}"><img width="300" src="{html.escape(thumb.relative_to(folder).as_posix())}"></a>')
        check = s.get("structural_check")
        lines.append(f"| {name} | {s.get('http_status')} | {s['elapsed_seconds']} | {check} | {'; '.join(output) or str(s.get('error', '')).replace('|', '/')} |")
        detail = {k: v for k, v in s.items() if k not in {"note", "grounding"}}
        cards.append(f'<section><h2>{html.escape(name)}</h2><p>HTTP {s.get("http_status")} · {s["elapsed_seconds"]} seconds · Structural check: {check}</p>{"".join(previews)}<details><summary>Measurements and response text</summary><pre>{html.escape(json.dumps(detail, ensure_ascii=False, indent=2))}</pre></details></section>')
    write_json(folder / "results.json", summaries)
    (folder / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    (folder / "report.html").write_text('<!doctype html><meta charset="utf-8"><title>Vapeur Nano Banana 3 tests</title><style>body{font:16px system-ui;max-width:1280px;margin:40px auto;background:#fafafa;color:#17212b}section{background:white;padding:20px;margin:20px 0;border:1px solid #ddd}pre{white-space:pre-wrap;overflow-wrap:anywhere}img{margin:8px}h1{font-size:30px}</style><h1>Vapeur · Nano Banana 3</h1><p>Raw output files, alpha-channel measurements, exact pixel comparisons and request outcomes. Structural checks do not establish semantic or metric accuracy.</p>'+"".join(cards), encoding="utf-8")
    for start in range(0, len(tiles), 16):
        batch = tiles[start:start+16]
        sheet = Image.new("RGB", (1200, 300*((len(batch)+3)//4)), "white")
        for index, tile in enumerate(batch):
            sheet.paste(tile, ((index%4)*300, (index//4)*300))
        sheet.save(folder / f"contact-sheet-{start//16+1}.jpg")
    print(f"Saved {len(summaries)} results and report to {folder}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "tmp/nano-banana-3-capabilities")
    parser.add_argument("--cases", nargs="*")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--report", action="store_true", help="Rebuild the report without sending requests.")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.report:
        report(args.output)
        return
    fixtures(args.output / "inputs")
    all_cases = cases(args.output / "inputs")
    if args.list:
        print("\n".join(all_cases))
        return
    selected = args.cases or list(all_cases)
    if any(name not in all_cases for name in selected):
        parser.error("unknown case name")
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for dependent in [False, True]:
            batch = [name for name in selected if bool(all_cases[name].get("prior_case")) == dependent]
            list(executor.map(lambda name: run_case(name, all_cases[name], args.output, args.timeout), batch))
    report(args.output)


if __name__ == "__main__":
    main()
