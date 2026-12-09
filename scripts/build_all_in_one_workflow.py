"""Build the single Nano Banana 3 editing workflow using the maintained builder."""
import argparse
import json
import shutil
from pathlib import Path

from build_advanced_workflows import ASSET_PREFIX, ROOT, Workflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy-root", type=Path, default=ROOT.parents[1])
    parser.add_argument("--desktop", type=Path, help="Optional directory for a workflow and guide copy.")
    args = parser.parse_args()
    w = Workflow("Nano Banana 3 All-in-One Editor",
        "① 左侧加载原图，② 中间写修改要求并选择 task，③ 点击运行，右侧自动保存结果。\n"
        "generate_edit 普通编辑｜masked_edit 遮罩编辑｜segment 抠图｜layers 分层｜upscale 放大｜svg 矢量化｜depth 深度｜normals 法线｜instance_map 实例图。\n"
        "尺寸由 resolution + aspect_ratio 自动计算，auto 跟随原图比例；严格遮罩/alpha 保留时固定原图尺寸，防止保护区域错位。\n"
        "白色遮罩编辑、黑色保护。参考图接到 reference_1 后自动出现下一接口；通常原图 + 13 张参考图，共 14 张。放大请选择 2K/4K/8K。")
    w.nodes[0]["pos"] = [20, -150]
    w.nodes[0]["size"] = [1980, 140]
    source = w.load("mug.png", (20, 100), "① 原图 · 上传待编辑图片")
    source["size"] = [320, 360]
    rgba = w.join(source, pos=(390, 150))
    rgba["title"] = "保留原图透明度"
    mask_image = w.load("mask.png", (20, 560), "可选遮罩 · 白改黑保留")
    mask_image["size"] = [320, 360]
    mask = w.node("ImageToMask", title="黑白图 → 编辑遮罩", pos=(390, 550), size=(270, 100), inputs=[("image", "IMAGE")], outputs=[("MASK", "MASK")], widgets=["red"], values={"channel": "red"})
    w.connect(mask_image, 0, mask, "image")
    reference = w.load("mug_spoon.png", (390, 740), "可选参考图 · 连接后才参与")
    reference["size"] = [320, 360]
    editor = w.advanced(pos=(770, 100), task="generate_edit", prompt="将红色杯子改成绿色，保留蓝色圆形图案、构图、光线和背景。")
    editor["title"] = "② 编辑设置 · task 选择功能"
    editor["size"] = [480, 800]
    w.connect(rgba, 0, editor, "images")
    w.connect(mask, 0, editor, "mask")
    result = w.join(editor, pos=(1320, 150))
    result["title"] = "合成透明 PNG / 图层"
    saved = w.node("ComfyUI-Nanobanana Nano Banana 3 Save Image", title="③ PNG 自动保存 · 模型名 + 时间戳", pos=(1660, 100), size=(450, 520), inputs=[("images", "IMAGE")])
    w.connect(result, 0, saved, "images")
    svg = w.node("ComfyUI-Nanobanana Nano Banana 3 Save SVG", title="SVG 自动保存 · 模型名 + 时间戳", pos=(1320, 550), size=(310, 100), inputs=[("svg", "STRING")], outputs=[("path", "STRING")])
    w.connect(editor, 2, svg, "svg")
    filename = "14_nb3_all_in_one_edit.json"
    w.write(ROOT / "examples", filename)
    path = ROOT / "examples" / filename
    graph = json.loads(path.read_text(encoding="utf-8"))
    graph["extra"]["ds"] = {"scale": 0.7, "offset": [130, 300]}
    path.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    comfy_root = args.comfy_root
    for asset in (ROOT / "examples/assets/nanobanana3").glob("*.png"):
        shutil.copy2(asset, comfy_root / "input" / f"{ASSET_PREFIX}_{asset.name}")
    installed = comfy_root / "user/default/workflows/NanoBanana3" / filename
    installed.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, installed)
    desktop_dir = args.desktop or Path.home() / "Desktop"
    if args.desktop:
        desktop_dir.mkdir(parents=True, exist_ok=True)
    if desktop_dir.is_dir():
        desktop = desktop_dir / "NanoBanana3_All_In_One_Edit.json"
        shutil.copy2(path, desktop)
        shutil.copy2(ROOT / "docs/nano-banana-3-edit-guide.md", desktop.with_name("NanoBanana3_All_In_One_Edit_使用说明.md"))
        print(f"Desktop workflow: {desktop}")
    print(f"Installed workflow: {installed}")


if __name__ == "__main__":
    main()
