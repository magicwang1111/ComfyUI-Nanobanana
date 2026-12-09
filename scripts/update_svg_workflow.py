"""Give an existing workflow room for the SVG preview, preserving its settings."""
import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("workflow", type=Path)
args = parser.parse_args()
path = args.workflow.resolve()
graph = json.loads(path.read_text(encoding="utf-8-sig"))
changed = []
for node in graph["nodes"]:
    if node["type"] != "ComfyUI-Nanobanana Nano Banana 3 Save SVG":
        continue
    size = [max(node["size"][0], 310), max(node["size"][1], 350)]
    title = "SVG 预览与自动保存"
    if size == node["size"] and node.get("title") == title:
        continue
    node["size"] = size
    node["title"] = title
    changed.append(node["id"])
if changed:
    backup = path.with_name(path.stem + datetime.now().strftime(".before-svg-preview-%Y%m%d-%H%M%S-%f.json"))
    shutil.copy2(path, backup)
    path.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated SVG nodes: {changed}; backup: {backup}")
else:
    print("No SVG layout changes needed.")
