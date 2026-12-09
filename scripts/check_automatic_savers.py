"""Check automatic PNG/SVG saving locally without a model request."""
import json
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parents[1]))
sys.argv = ["save-check", "--cpu"]
import comfy.options
comfy.options.enable_args_parsing()
import folder_paths
import nodes
import numpy as np
import torch
from PIL import Image

sys.path.insert(0, str(ROOT))
from py import advanced


def main():
    output = ROOT / "tmp/automatic-save-checks"
    output.mkdir(parents=True, exist_ok=True)
    pixels = np.ones((1, 2, 2, 4), dtype=np.float32)
    pixels[:, :, :, 3] = 128 / 255
    png = advanced.NanoBanana3SaveImage()
    svg = advanced.NanoBanana3SaveSVG()
    assert set(png.INPUT_TYPES()["required"]) == {"images"}
    assert set(svg.INPUT_TYPES()["required"]) == {"svg"}
    document = '<svg xmlns="http://www.w3.org/2000/svg"><text>editable</text></svg>'
    files = []
    with patch.object(folder_paths, "get_output_directory", return_value=str(output)), patch.object(advanced, "datetime", wraps=datetime) as clock:
        clock.now.return_value = datetime(2026, 12, 9, 17, 30, 0)
        existing = set(output.rglob("*"))
        assert svg.save("") == {"ui": {"nanobanana_saved_svg": []}, "result": ("",)}
        assert set(output.rglob("*")) == existing
        for _ in range(2):
            result = png.save_images(torch.from_numpy(pixels), extra_pnginfo={"workflow": {"test": "automatic-save"}})
            item = result["ui"]["images"][0]
            path = output / item["subfolder"] / item["filename"]
            assert path.name.startswith("gemini-nano-banana-3_20261209_173000_")
            with Image.open(path) as image:
                assert image.mode == "RGBA"
                assert image.getpixel((0, 0))[3] == 128
                assert json.loads(image.info["workflow"])["test"] == "automatic-save"
            files.append(str(path))
            saved_svg = svg.save(document)
            path = Path(saved_svg["result"][0])
            item = saved_svg["ui"]["nanobanana_saved_svg"][0]
            assert output / item["subfolder"] / item["filename"] == path
            assert path.name.startswith("gemini-nano-banana-3_20261209_173000_")
            assert path.read_text(encoding="utf-8") == document
            files.append(str(path))
    assert len(set(files)) == 4
    print("PASS: automatic names, collision counters, RGBA, workflow metadata, empty SVG skip")
    print(json.dumps(files, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
