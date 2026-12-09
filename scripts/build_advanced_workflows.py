"""Build and optionally install the Nano Banana 3 Advanced example workflows."""
import argparse
import json
import shutil
import sys
import uuid
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.append(str(ROOT.parents[1]))
from py.advanced import NanoBanana3Advanced

ADVANCED = "ComfyUI-Nanobanana Nano Banana 3 Advanced"
SAVE_SVG = "ComfyUI-Nanobanana Save SVG"
ASSET_PREFIX = "nanobanana3_examples"


class Workflow:
    def __init__(self, title, note):
        self.title, self.nodes, self.links, self.api = title, [], [], {}
        self.node("Note", title="使用说明", pos=(20, -210), size=(1020, 180), widgets=[note])

    def node(self, kind, title=None, pos=(0, 0), size=(320, 260), inputs=(), outputs=(), widgets=(), values=None):
        index = len(self.nodes) + 1
        node = {"id": index, "type": kind, "title": title or kind, "pos": list(pos), "size": list(size), "flags": {}, "order": index - 1, "mode": 0,
                "inputs": [{"name": n, "type": t, "link": None} for n, t in inputs],
                "outputs": [{"name": n, "type": t, "links": [], "slot_index": i} for i, (n, t) in enumerate(outputs)],
                "properties": {"Node name for S&R": kind}, "widgets_values": list(widgets)}
        self.nodes.append(node)
        if kind != "Note":
            self.api[str(index)] = {"class_type": kind, "inputs": values or {}, "_meta": {"title": node["title"]}}
        return node

    def connect(self, source, slot, target, input_name):
        target_slot = next(i for i, item in enumerate(target["inputs"]) if item["name"] == input_name)
        link = len(self.links) + 1
        source["outputs"][slot]["links"].append(link)
        target["inputs"][target_slot]["link"] = link
        self.links.append([link, source["id"], slot, target["id"], target_slot, source["outputs"][slot]["type"]])
        self.api[str(target["id"])]["inputs"][input_name] = [str(source["id"]), slot]

    def load(self, name, pos=(30, 30), title=None):
        filename = f"{ASSET_PREFIX}_{name}"
        return self.node("LoadImage", title=title, pos=pos, outputs=[("IMAGE", "IMAGE"), ("MASK", "MASK")], widgets=[filename, "image"], values={"image": filename})

    def advanced(self, pos=(450, 20), **overrides):
        schema = NanoBanana3Advanced.INPUT_TYPES()
        values, widgets = {}, []
        for name, spec in schema["required"].items():
            value = overrides.get(name, spec[1]["default"])
            values[name] = value
            widgets.append(value)
            if spec[1].get("control_after_generate"):
                widgets.append("fixed")
        return self.node(ADVANCED, title="Nano Banana 3 · " + values["task"], pos=pos, size=(450, 700),
                         inputs=[(name, spec[0]) for name, spec in schema["optional"].items() if spec[0] != "COMFY_AUTOGROW_V3"] + [("references.reference_1", "IMAGE")],
                         outputs=list(zip(NanoBanana3Advanced.RETURN_NAMES, NanoBanana3Advanced.RETURN_TYPES)), widgets=widgets, values=values)

    def join(self, source, mask_source=None, pos=(980, 30)):
        node = self.node("JoinImageWithAlpha", title="合成 RGBA（保留透明度）", pos=pos, size=(270, 100), inputs=[("image", "IMAGE"), ("alpha", "MASK")], outputs=[("IMAGE", "IMAGE")])
        self.connect(source, 0, node, "image")
        self.connect(mask_source or source, 1, node, "alpha")
        return node

    def save(self, source, prefix, pos=(1320, 30)):
        return_node = self.node("SaveImage", title="保存 PNG", pos=pos, size=(340, 360), inputs=[("images", "IMAGE")], outputs=[("images", "IMAGE")], widgets=["nanobanana3/" + prefix], values={"filename_prefix": "nanobanana3/" + prefix})
        self.connect(source, 0, return_node, "images")
        return return_node

    def write(self, directory, filename):
        workflow = {"id": str(uuid.uuid5(uuid.NAMESPACE_URL, self.title)), "revision": 0, "last_node_id": len(self.nodes), "last_link_id": len(self.links), "nodes": self.nodes, "links": self.links, "groups": [], "config": {}, "extra": {"ds": {"scale": 0.7, "offset": [40, 260]}}, "version": 0.4}
        (directory / filename).write_text(json.dumps(workflow, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        api_dir = directory / "api"
        api_dir.mkdir(exist_ok=True)
        (api_dir / filename).write_text(json.dumps(self.api, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build(directory):
    directory.mkdir(parents=True, exist_ok=True)
    base_note = "使用 Vapeur 配置；每次运行会产生 API 用量。输出保存在 ComfyUI/output/nanobanana3。\n"
    w = Workflow("Nano Banana 3 masked edit", base_note + "白色遮罩区域允许修改，黑色区域严格保留。黑白 PNG 必须经 Image to Mask 转换，不能直接使用 Load Image 的透明度 MASK。更换输入时请让遮罩尺寸和图像一致。")
    image, mask = w.load("mug.png"), w.load("mask.png", (30, 390), "黑白编辑遮罩")
    convert = w.node("ImageToMask", title="白色 = 编辑区域", pos=(370, 440), size=(230, 100), inputs=[("image", "IMAGE")], outputs=[("MASK", "MASK")], widgets=["red"], values={"channel": "red"})
    w.connect(mask, 0, convert, "image")
    node = w.advanced(pos=(650, 20), task="masked_edit", prompt="Replace the blue circle on the red mug with a gold five-pointed star. Preserve the mug and lighting.")
    w.connect(image, 0, node, "images")
    w.connect(convert, 0, node, "mask")
    w.save(w.join(node, pos=(1160, 30)), "masked_edit", (1470, 30))
    w.write(directory, "05_nb3_masked_edit.json")

    w = Workflow("Nano Banana 3 transparent", base_note + "TRANSPARENT 输出真实透明背景。Join Image with Alpha 把 RGB 与透明度合成 RGBA，再保存 PNG。")
    node = w.advanced(task="generate_edit", background="TRANSPARENT", prompt="A brass steampunk compass game icon isolated on transparent background, crisp edges, no drop shadow, no checkerboard.")
    w.save(w.join(node), "transparent")
    w.write(directory, "06_nb3_transparent.json")

    w = Workflow("Nano Banana 3 layers", base_note + "拆成背景、杯子、勺子三层；保存节点会把 batch 中各图层分别保存为 PNG。顺序通常是背景在前。图层是模型重建，不能视为无损拆分。")
    image = w.load("mug_spoon.png")
    node = w.advanced(task="layers", layer_count=3, thinking_level="high", prompt="Layer 0: clean tabletop and window background. Layer 1: red mug including handle and blue circle. Layer 2: silver teaspoon.")
    w.connect(image, 0, node, "images")
    w.save(w.join(node), "layer")
    w.write(directory, "07_nb3_layers.json")

    w = Workflow("Nano Banana 3 upscale", base_note + "直接放大只发送图片；prompt、aspect_ratio、thinking 和 search 不发送。可选择 2K/4K/8K。8K 需要至少 2K 输入；已提供 2048×2048 样图。")
    image = w.load("mug_2k.png")
    node = w.advanced(task="upscale", resolution="4K")
    w.connect(image, 0, node, "images")
    w.save(w.join(node), "upscale")
    w.write(directory, "08_nb3_upscale.json")

    w = Workflow("Nano Banana 3 SVG", base_note + "一次调用返回可编辑 SVG 与 PNG 预览。Save SVG 保存向量文件，Save Image 保存预览。SVG 字体和外部依赖由上游结果决定，节点不把 SVG 栅格化。")
    node = w.advanced(task="svg", prompt="A minimalist jazz poster with a navy background, an orange saxophone and editable text JAZZ 2026. Separate groups for background, instrument and title.")
    w.save(w.join(node), "svg_preview")
    save_svg = w.node(SAVE_SVG, pos=(990, 430), size=(350, 100), inputs=[("svg", "STRING")], outputs=[("path", "STRING")], widgets=["nanobanana3/poster"], values={"filename_prefix": "nanobanana3/poster"})
    w.connect(node, 2, save_svg, "svg")
    w.write(directory, "09_nb3_svg.json")

    w = Workflow("Nano Banana 3 preserve alpha", base_note + "Load Image 将 alpha 分成 MASK；先合成 RGBA 输入新节点。preserve_input_alpha=true 会恢复原始 alpha，包括半透明像素，适合形状不变的改色。")
    image = w.load("alpha.png")
    rgba = w.join(image, pos=(380, 50))
    node = w.advanced(pos=(720, 20), prompt="Change the red rounded square to emerald green. Preserve the blue circle and original shape.", preserve_input_alpha=True)
    w.connect(rgba, 0, node, "images")
    w.save(w.join(node, pos=(1240, 40)), "alpha_edit", (1560, 30))
    w.write(directory, "10_nb3_preserve_alpha.json")

    w = Workflow("Nano Banana 3 conversation", base_note + "此工作流包含两次 API 调用：蓝圆→金星→紫心。conversation 传递原始模型会话和签名；无需把第一轮图片重复连入第二轮。严格遮罩/alpha 的本地修复不写入签名会话。")
    image = w.load("mug.png")
    first = w.advanced(prompt="Replace the blue circle on the red mug with a gold star. Preserve everything else.")
    second = w.advanced(pos=(970, 20), prompt="Now replace the gold star with a purple heart. Preserve everything else in the latest image.")
    w.connect(image, 0, first, "images")
    w.connect(first, 5, second, "conversation")
    w.save(w.join(second, pos=(1490, 30)), "conversation", (1810, 30))
    w.write(directory, "11_nb3_multi_turn.json")

    w = Workflow("Nano Banana 3 cutout", base_note + "提取杯子并移除背景，包括杯柄中空部分。替换 prompt 可提取其他对象；分离多个对象时请明确要求分别返回。")
    image = w.load("mug.png")
    node = w.advanced(task="segment", prompt="Only the red mug including handle and blue circle; remove the background inside the handle too.")
    w.connect(image, 0, node, "images")
    w.save(w.join(node), "cutout")
    w.write(directory, "12_nb3_segment.json")

    w = Workflow("Nano Banana 3 perception", base_note + "默认生成法线图。可将 task 改为 depth 或 instance_map，prompt 可补充要求。深度和法线属于生成式结果，未经过几何真值校准。")
    image = w.load("mug.png")
    node = w.advanced(task="normals", thinking_level="high")
    w.connect(image, 0, node, "images")
    w.save(node, "normals", (1010, 30))
    w.write(directory, "13_nb3_perception.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, help="ComfyUI root: install input assets and default user workflows.")
    parser.add_argument("--bundle", type=Path, help="Create a portable workflow folder and ZIP at this path.")
    args = parser.parse_args()
    assets = ROOT / "examples/assets/nanobanana3"
    assets.mkdir(parents=True, exist_ok=True)
    probes = ROOT / "tmp/nano-banana-3-capabilities"
    sources = {"mug.png": ROOT / "tmp/vapeur-probes/20261209-155921-950818/image-1.png", "mask.png": probes / "inputs/mask.png", "alpha.png": probes / "inputs/alpha.png", "mug_2k.png": probes / "inputs/mug-2k.png", "mug_spoon.png": probes / "edit_add/output-0.jpg"}
    for name, source in sources.items():
        if not (assets / name).exists():
            with Image.open(source) as image:
                image.save(assets / name)
    build(ROOT / "examples")
    workflows = sorted((ROOT / "examples").glob("*_nb3_*.json"))
    if args.install:
        input_dir = args.install / "input"
        workflow_dir = args.install / "user/default/workflows/NanoBanana3"
        input_dir.mkdir(parents=True, exist_ok=True)
        workflow_dir.mkdir(parents=True, exist_ok=True)
        for file in assets.glob("*.png"):
            shutil.copy2(file, input_dir / f"{ASSET_PREFIX}_{file.name}")
        for file in workflows:
            shutil.copy2(file, workflow_dir / file.name)
    if args.bundle:
        args.bundle.mkdir(parents=True, exist_ok=True)
        for file in workflows:
            shutil.copy2(file, args.bundle / file.name)
        bundle_inputs = args.bundle / "input"
        bundle_inputs.mkdir(exist_ok=True)
        for file in assets.glob("*.png"):
            shutil.copy2(file, bundle_inputs / f"{ASSET_PREFIX}_{file.name}")
        shutil.copy2(ROOT / "docs/nano-banana-3-advanced.md", args.bundle / "advanced-node-guide.md")
        (args.bundle / "README.md").write_text(
            "# Nano Banana 3 Advanced 工作流\n\n"
            "1. 重启 ComfyUI 并刷新页面，搜索 `ComfyUI-Nanobanana Nano Banana 3 Advanced`。\n"
            "2. 将本目录的 JSON 拖入 ComfyUI。建议先用 `05_nb3_masked_edit.json`。\n"
            "3. 样图已安装到本机 `D:/ComfyUI/input`。其他机器需把本包 input 内的图片复制到 ComfyUI/input。\n"
            "4. 配置节点项目的 Vapeur 密钥；本包不包含任何密钥。\n"
            "5. 点击运行，结果保存到 ComfyUI/output/nanobanana3。11 号多轮工作流会调用两次 API。\n\n"
            "05 遮罩编辑；06 透明生成；07 分层；08 放大；09 SVG；10 alpha 保留；11 多轮编辑；12 抠图；13 法线/深度/实例图。\n\n"
            "遮罩白色区域编辑、黑色区域保护。透明图必须经 Join Image with Alpha 合成后保存。\n",
            encoding="utf-8")
        shutil.make_archive(str(args.bundle), "zip", args.bundle)
    print(f"Built {len(workflows)} workflows and 5 input assets.")


if __name__ == "__main__":
    main()
