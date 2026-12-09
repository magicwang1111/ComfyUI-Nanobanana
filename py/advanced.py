import base64
import io
import json
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from comfy_api.latest import io as node_io

from .api import NanoBananaAPIError
from .api.capabilities import EXTENDED_ASPECT_RATIOS, NODE_CATEGORY
from .api.cost import estimate_nano_banana_3_cost, format_cost_summary
from .api.image_generation import _encode_image_to_base64
from .nodes import NanoBananaSaveImage, _create_runtime_async_client, _load_json_config, _raise_with_api_guidance


TASKS = ["generate_edit", "masked_edit", "segment", "layers", "upscale", "svg", "depth", "normals", "instance_map"]
CONVERSATION_TYPE = "NANOBANANA3_CONVERSATION"
# Google Nano Banana 3 resolution table: 4K/8K scale the 2K dimensions.
OUTPUT_SIZES = {
    "1:1": ((1024, 1024), (2048, 2048)),
    "1:4": ((512, 2048), (1024, 4096)),
    "1:8": ((352, 2816), (704, 5632)),
    "2:3": ((832, 1248), (1664, 2496)),
    "3:2": ((1248, 832), (2496, 1664)),
    "3:4": ((864, 1152), (1752, 2336)),
    "4:1": ((2048, 512), (4096, 1024)),
    "4:3": ((1152, 864), (2336, 1752)),
    "4:5": ((895, 1120), (1817, 2272)),
    "5:4": ((1120, 895), (2272, 1817)),
    "8:1": ((2816, 352), (5632, 704)),
    "9:16": ((756, 1344), (1530, 2720)),
    "16:9": ((1344, 756), (2720, 1530)),
    "21:9": ((1493, 640), (3061, 1312)),
}


def _output_size(resolution, aspect_ratio, source_size=None):
    tier = {"1K": 1, "2K": 2, "4K": 4, "8K": 8}[resolution]
    if aspect_ratio == "auto":
        source_size = source_size or (1, 1)
        width, height = source_size
        aspect_ratio = next((ratio for ratio in OUTPUT_SIZES if width * int(ratio.split(":")[1]) == height * int(ratio.split(":")[0])), None)
        if aspect_ratio is None:
            scale = tier * 1024 / (width * height) ** 0.5
            return max(1, round(width * scale)), max(1, round(height * scale))
    if aspect_ratio not in OUTPUT_SIZES:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")
    dimensions = OUTPUT_SIZES[aspect_ratio][0 if tier == 1 else 1]
    multiplier = 1 if tier == 1 else tier // 2
    return tuple(value * multiplier for value in dimensions)


def _input_images(tensor):
    if tensor is None:
        return []
    array = tensor.detach().cpu().numpy()
    if array.ndim == 3:
        array = array[None]
    if array.ndim != 4 or array.shape[-1] not in (3, 4):
        raise ValueError("images must be RGB or RGBA IMAGE tensors.")
    return [Image.fromarray(np.rint(np.clip(item, 0, 1) * 255).astype(np.uint8)) for item in array]


def _image_part(image, reference_type=None):
    part = {"inlineData": {"mimeType": "image/png", "data": _encode_image_to_base64(image)}}
    if reference_type:
        part["imageMetadata"] = {"referenceType": reference_type}
    return part


def _debug_response(value):
    if isinstance(value, dict):
        return {key: (f"<omitted {len(item)} chars>" if key in {"data", "thoughtSignature", "thought_signature"} and isinstance(item, str) else _debug_response(item)) for key, item in value.items()}
    if isinstance(value, list):
        return [_debug_response(item) for item in value]
    return value


class NanoBanana3Advanced(node_io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return node_io.Schema(
            node_id="ComfyUI-Nanobanana Nano Banana 3 Advanced",
            category=NODE_CATEGORY,
            description="Vapeur Nano Banana 3 图片编辑。支持原图 + 动态参考图，普通图像请求总计最多 14 张。RGB 与 transparency_mask 合成为 RGBA 后保存透明 PNG。",
            inputs=[
                node_io.Combo.Input("task", options=TASKS, default="generate_edit", tooltip="选择功能，详见随附使用文档。"),
                node_io.String.Input("prompt", multiline=True, default="", tooltip="写明修改要求与各图片用途。upscale 不发送文字。"),
                node_io.Combo.Input("resolution", options=["1K", "2K", "4K", "8K"], default="1K", tooltip="与比例自动计算尺寸。严格遮罩和 alpha 保留时保持原图尺寸。"),
                node_io.Combo.Input("aspect_ratio", options=EXTENDED_ASPECT_RATIOS, default="auto", tooltip="auto 跟随原图比例；没有图片时使用 1:1。"),
                node_io.Combo.Input("background", options=["AUTO", "TRANSPARENT", "OPAQUE"], default="AUTO", tooltip="自动 / 透明 / 不透明。segment 固定透明，layers 自动。"),
                node_io.Combo.Input("thinking_level", options=["minimal", "medium", "high"], default="medium", tooltip="思考强度。high 适合复杂分层；upscale 忽略此项。"),
                node_io.Int.Input("seed", default=42, min=0, max=0xFFFFFFFFFFFFFFFF, control_after_generate=True),
                node_io.Boolean.Input("strict_mask", default=True, tooltip="masked_edit 时把编辑区域合成回原图，严格保留黑色遮罩区域。"),
                node_io.Boolean.Input("preserve_input_alpha", default=False, tooltip="仅单图普通/遮罩编辑：恢复输入 RGBA 的原始透明度，包括半透明。"),
                node_io.Int.Input("layer_count", default=4, min=3, max=6, tooltip="仅 layers 使用：拆分图层数。"),
                node_io.Combo.Input("search", options=["off", "web", "image", "web+image"], default="off", tooltip="搜索辅助。upscale/svg 不发送搜索工具。"),
                node_io.Image.Input("images", optional=True, tooltip="原图，第 1 张图。"),
                node_io.Mask.Input("mask", optional=True, tooltip="masked_edit：白色/1 可编辑，黑色/0 保护。"),
                node_io.Custom(CONVERSATION_TYPE).Input("conversation", optional=True, tooltip="可连接前一轮节点的 conversation 输出；不是图片输入。"),
                node_io.Autogrow.Input("references", optional=True,
                    template=node_io.Autogrow.TemplateNames(node_io.Image.Input("image"), names=[f"reference_{i}" for i in range(1, 14)], min=0),
                    tooltip="动态参考图：连接后自动增加下一接口。reference_1 是原图之后的第 2 张图。支持不同尺寸。"),
            ],
            outputs=[node_io.Image.Output(display_name="images"), node_io.Mask.Output(display_name="transparency_mask"),
                     node_io.String.Output(display_name="svg"), node_io.String.Output(display_name="text"),
                     node_io.String.Output(display_name="response_json"), node_io.Custom(CONVERSATION_TYPE).Output(display_name="conversation")],
        )

    @classmethod
    async def execute(cls, **kwargs):
        return await cls().generate(**kwargs)

    async def generate(self, task, prompt="", resolution="1K", aspect_ratio="auto",
                       background="AUTO", thinking_level="medium", seed=42, strict_mask=True,
                       preserve_input_alpha=False, layer_count=4, search="off", images=None, mask=None,
                       references=None, conversation=None):
        if task not in TASKS:
            raise ValueError(f"Unknown task: {task}")
        if resolution not in {"1K", "2K", "4K", "8K"}:
            raise ValueError("Choose 1K, 2K, 4K or 8K.")
        base_images = _input_images(images)
        if isinstance(references, dict):
            reference_images = [image for name in sorted(references, key=lambda key: int(key.rsplit("_", 1)[-1])) for image in _input_images(references[name])]
        else:
            reference_images = _input_images(references)
        source_size = (base_images or reference_images)[0].size if base_images or reference_images else None
        if source_size is None and conversation:
            for turn in reversed(conversation):
                for part in reversed(turn.get("parts", [])):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("mimeType", inline.get("mime_type")) in {"image/png", "image/jpeg", "image/webp"}:
                        with Image.open(io.BytesIO(base64.b64decode(inline["data"]))) as image:
                            source_size = image.size
                        break
                if source_size:
                    break
        dimensions = _output_size(resolution, aspect_ratio, source_size)
        if task not in {"generate_edit", "svg"} and not base_images:
            raise ValueError(f"Connect an image for task {task}.")
        if task in {"upscale", "svg"} and conversation:
            raise ValueError(f"Task {task} needs a fresh request; disconnect conversation.")
        if preserve_input_alpha and (task not in {"generate_edit", "masked_edit"} or len(base_images) != 1):
            raise ValueError("preserve_input_alpha requires one image and generate_edit or masked_edit.")
        if preserve_input_alpha and base_images[0].mode != "RGBA":
            raise ValueError("Connect RGBA via Join Image with Alpha to preserve_input_alpha.")
        if preserve_input_alpha and background == "OPAQUE":
            raise ValueError("Use AUTO or TRANSPARENT when preserving input alpha.")

        binary_mask = None
        if task == "masked_edit":
            if len(base_images) != 1 or mask is None:
                raise ValueError("masked_edit requires exactly one base image and a mask.")
            mask_array = mask.detach().cpu().numpy()
            if mask_array.ndim == 3 and mask_array.shape[0] == 1:
                mask_array = mask_array[0]
            if mask_array.shape != (base_images[0].height, base_images[0].width):
                raise ValueError("The mask and base image must have the same dimensions (one mask only).")
            mask_array = np.where(mask_array > 0.5, 255, 0).astype(np.uint8)
            if not np.any(mask_array):
                raise ValueError("The mask is entirely black; paint a white edit region first.")
            binary_mask = Image.fromarray(mask_array)
            parts = [_image_part(base_images[0], "BASE_IMAGE"), _image_part(binary_mask, "MASK")]
        else:
            parts = [_image_part(image) for image in base_images]
        parts.extend(_image_part(image) for image in reference_images)

        if base_images and ((task == "masked_edit" and strict_mask) or preserve_input_alpha):
            dimensions = base_images[0].size
        size = f"{dimensions[0]}x{dimensions[1]}"
        image_config = {"imageSize": size}
        generation = {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": image_config}
        if task == "upscale":
            if resolution not in {"2K", "4K", "8K"}:
                raise ValueError("UPSCALE requires resolution 2K, 4K or 8K.")
            image_config["imageSize"] = resolution
            image_config["task"] = "UPSCALE"
        else:
            prompt = prompt.strip()
            if task == "layers":
                prompt = (f"Decompose the input into {layer_count} separate full-canvas registered raster layers. "
                          "Layer 0 must be the clean fully inpainted opaque background; each foreground layer must be transparent. "
                          "Keep original pixel coordinates and scale. Return separate images, never a montage. " + prompt)
                image_config["background"] = "AUTO"
            elif task == "segment":
                prompt = "Extract the requested objects onto transparent full-canvas images, preserving original coordinates and scale. " + prompt
                image_config["background"] = "TRANSPARENT"
            elif task == "depth":
                prompt = ("Generate a pixel-aligned depth RGB map: near dark red, mid-distance yellow/green, far blue/purple. "
                          "Remove original color, texture and lighting. No labels or legend. " + prompt)
            elif task == "normals":
                prompt = ("Generate a pixel-aligned camera-space surface normal RGB map: +x right, +y up, +z toward viewer; "
                          "R=(1-nx)/2*255, G=(1+ny)/2*255, B=(1+nz)/2*255. Remove original texture and lighting. " + prompt)
            elif task == "instance_map":
                prompt = "Generate a pixel-aligned dense instance RGB map, each object a distinct solid color, background black. No labels. " + prompt
            elif task == "svg":
                image_config["task"] = "SVG_LAYERING"
                prompt = ("Return a self-contained editable SVG with live text and logical g groups plus a PNG preview. "
                          "Do not use external URLs or CSS imports; use generic local fonts. " + prompt)
            if not prompt:
                raise ValueError("Enter a prompt for generation or editing.")
            parts.append({"text": prompt})
            image_config.setdefault("background", background)
            generation["thinkingConfig"] = {"thinkingLevel": thinking_level.upper()}
            generation["responseFormat"] = {"image": {"mimeType": "IMAGE_PNG"}}

        payload = {"contents": [*(conversation or []), {"role": "user", "parts": parts}], "generationConfig": generation}
        if search != "off" and task not in {"upscale", "svg"}:
            search_types = {}
            if "web" in search:
                search_types["webSearch"] = {}
            if "image" in search:
                search_types["imageSearch"] = {}
            payload["tools"] = [{"googleSearch": {"searchTypes": search_types}}]
        config = _load_json_config()
        model = config.get("vapeur_model_overrides", {}).get("gemini-nano-banana-3") or "gemini-nano-banana-3"
        client = _create_runtime_async_client("vapeur")
        try:
            if task != "upscale" and client.send_seed:
                generation["seed"] = seed
            try:
                response = await client.generate_content(model, payload)
            except NanoBananaAPIError as exc:
                _raise_with_api_guidance(exc)
        finally:
            await client.close()

        rasters, svgs, texts = [], [], []
        candidates = response.get("candidates", [])
        for candidate in candidates:
            for part in candidate.get("content", {}).get("parts", []):
                if part.get("thought"):
                    continue
                if part.get("text"):
                    texts.append(part["text"])
                inline = part.get("inlineData") or part.get("inline_data")
                if not inline:
                    continue
                data = base64.b64decode(inline["data"])
                mime = inline.get("mimeType", inline.get("mime_type", ""))
                if mime == "image/svg+xml":
                    svgs.append(data.decode("utf-8"))
                elif mime.startswith("image/"):
                    with Image.open(io.BytesIO(data)) as image:
                        rasters.append(image.convert("RGBA"))
        if not rasters:
            raise ValueError("No raster image/preview returned. " + "\n".join(texts)[:1000])
        if len(svgs) > 1:
            raise ValueError("Multiple SVG documents returned; cannot combine them into one SVG output.")
        if task == "svg" and not svgs:
            raise ValueError("SVG_LAYERING returned no SVG document; inspect the upstream response.")
        if binary_mask is not None and strict_mask:
            for index, raster in enumerate(rasters):
                if raster.size != base_images[0].size:
                    raise ValueError("The API returned a different size despite requesting the original dimensions; strict mask preservation cannot be applied.")
                rasters[index] = Image.composite(raster, base_images[0].convert("RGBA"), binary_mask)
        if preserve_input_alpha:
            for raster in rasters:
                if raster.size != base_images[0].size:
                    raise ValueError("Preserving alpha requires output dimensions to match the input.")
                raster.putalpha(base_images[0].getchannel("A"))
        if len({image.size for image in rasters}) != 1:
            raise ValueError("Returned images have different sizes; process these inputs separately to form an IMAGE batch.")
        rgb = torch.stack([torch.from_numpy(np.array(image.convert("RGB"), dtype=np.float32) / 255.0) for image in rasters])
        transparency = torch.stack([torch.from_numpy(1.0 - np.array(image.getchannel("A"), dtype=np.float32) / 255.0) for image in rasters])
        history = payload["contents"] + [candidates[0]["content"]]
        debug = _debug_response(response)
        debug["local_postprocessing"] = {"strict_mask": binary_mask is not None and strict_mask, "preserve_input_alpha": preserve_input_alpha, "requested_size": image_config["imageSize"]}
        cost_summary = "本次费用（预估）：暂无此模型的价格配置"
        if model == "gemini-nano-banana-3":
            cost_summary = format_cost_summary([estimate_nano_banana_3_cost(response)])
        if search != "off" and task not in {"upscale", "svg"}:
            cost_summary += "\n不含搜索工具费用"
        return {"ui": {"nanobanana_cost": [f"{rasters[0].width} × {rasters[0].height} · {len(rasters)} 张图片\n{cost_summary}"]},
                "result": (rgb, transparency, "\n".join(svgs), "\n".join(texts), json.dumps(debug, ensure_ascii=False), history)}


class NanoBananaSaveSVG:
    CATEGORY = NODE_CATEGORY
    FUNCTION = "save"
    OUTPUT_NODE = True
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("path",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"svg": ("STRING", {"forceInput": True}), "filename_prefix": ("STRING", {"default": "nanobanana3/svg"})},
                "optional": {"skip_empty": ("BOOLEAN", {"default": True})}}

    def save(self, svg, filename_prefix="nanobanana3/svg", skip_empty=True):
        if not svg.strip() and skip_empty:
            return ("",)
        import folder_paths

        if ET.fromstring(svg).tag.split("}")[-1] != "svg":
            raise ValueError("Expected an SVG document.")
        output = Path(folder_paths.get_output_directory()).resolve()
        if not (output / filename_prefix).resolve().is_relative_to(output):
            raise ValueError("SVG files must stay inside ComfyUI/output.")
        folder, filename, counter, _, _ = folder_paths.get_save_image_path(filename_prefix, str(output))
        while True:
            path = Path(folder) / f"{filename}_{counter:05d}.svg"
            if not path.resolve().is_relative_to(output):
                raise ValueError("SVG files must stay inside ComfyUI/output.")
            try:
                with path.open("x", encoding="utf-8") as handle:
                    handle.write(svg)
                break
            except FileExistsError:
                counter += 1
        return (str(path),)


def _automatic_save_prefix():
    return datetime.now().strftime("nanobanana3/gemini-nano-banana-3_%Y%m%d_%H%M%S")


class NanoBanana3SaveImage(NanoBananaSaveImage):
    DESCRIPTION = "自动保存 PNG：模型名 + 时间戳 + 序号，无需设置文件名。"

    def save_images(self, images, prompt=None, extra_pnginfo=None):
        from nodes import SaveImage

        return SaveImage().save_images(images, _automatic_save_prefix(), prompt, extra_pnginfo)


class NanoBanana3SaveSVG(NanoBananaSaveSVG):
    DESCRIPTION = "自动保存 SVG：模型名 + 时间戳 + 序号；没有 SVG 时自动跳过。"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"svg": ("STRING", {"forceInput": True})}}

    def save(self, svg):
        result = super().save(svg, _automatic_save_prefix(), skip_empty=True)
        files = []
        if result[0]:
            import folder_paths

            path = Path(result[0])
            relative = path.relative_to(Path(folder_paths.get_output_directory()).resolve())
            files.append({"filename": path.name, "subfolder": relative.parent.as_posix(), "type": "output"})
        return {"ui": {"nanobanana_saved_svg": files}, "result": result}
