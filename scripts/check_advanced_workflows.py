"""Validate examples with the installed ComfyUI; optionally execute selected workflows once."""
import argparse
import asyncio
import inspect
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


async def main(args):
    sys.path.insert(0, str(args.comfy_root))
    sys.argv = ["workflow-check", "--cpu"]
    import comfy.options
    comfy.options.enable_args_parsing()
    import nodes
    import execution
    from comfy_api.latest import io as node_io, _io
    for name in ("nodes_compositing", "nodes_mask", "nodes_images"):
        if not await nodes.load_custom_node(str(args.comfy_root / "comfy_extras" / (name + ".py")), module_parent="comfy_extras"):
            raise RuntimeError(f"Cannot load {name}")
    if not await nodes.load_custom_node(str(ROOT)):
        raise RuntimeError("Cannot load ComfyUI-Nanobanana")
    paths = sorted((ROOT / "examples/api").glob("*_nb3_*.json"))
    for path in paths:
        prompt = json.loads(path.read_text(encoding="utf-8"))
        valid, error, outputs, node_errors = await execution.validate_prompt(str(uuid.uuid4()), prompt, None)
        if not valid:
            raise ValueError(json.dumps({"workflow": path.name, "error": error, "nodes": node_errors}, ensure_ascii=False))
        workflow = json.loads((ROOT / "examples" / path.name).read_text(encoding="utf-8"))
        by_id = {node["id"]: node for node in workflow["nodes"]}
        for link_id, source, output_slot, target, input_slot, dtype in workflow["links"]:
            assert by_id[source]["outputs"][output_slot]["type"] == dtype
            assert by_id[target]["inputs"][input_slot]["type"] == dtype
            assert by_id[target]["inputs"][input_slot]["link"] == link_id
            assert link_id in by_id[source]["outputs"][output_slot]["links"]
        print(f"VALID {path.name}", flush=True)
        if not any(path.name.startswith(prefix) for prefix in args.execute):
            continue
        run = ROOT / "tmp/advanced-node-checks" / path.stem
        if run.exists():
            print(f"SKIP execution {path.name}: existing record", flush=True)
            continue
        run.mkdir(parents=True)
        (run / "state.json").write_text(json.dumps({"state": "started"}), encoding="utf-8")
        cache = {}

        async def evaluate(node_id):
            if node_id in cache:
                return cache[node_id]
            definition = prompt[node_id]
            cls = nodes.NODE_CLASS_MAPPINGS[definition["class_type"]]
            values = {}
            for key, value in definition["inputs"].items():
                values[key] = (await evaluate(value[0]))[value[1]] if isinstance(value, list) else value
            if "extra_pnginfo" in cls.INPUT_TYPES().get("hidden", {}):
                values["extra_pnginfo"] = {"workflow": workflow}
            if issubclass(cls, node_io.ComfyNode):
                _, _, v3_data = _io.get_finalized_class_inputs(cls.INPUT_TYPES(), values)
                values = _io.build_nested_inputs(values, v3_data)
            result = getattr(cls(), cls.FUNCTION)(**values)
            if inspect.isawaitable(result):
                result = await result
            if isinstance(result, dict):
                values_out = result.get("result", ())
            elif hasattr(result, "result"):
                values_out = result.result
            else:
                values_out = result
            cache[node_id] = values_out
            if definition["class_type"].endswith("Nano Banana 3 Advanced"):
                import numpy as np
                from PIL import Image
                for index, (rgb, mask) in enumerate(zip(values_out[0], values_out[1])):
                    rgba = np.concatenate((rgb.cpu().numpy(), (1-mask.cpu().numpy())[:, :, None]), axis=2)
                    Image.fromarray(np.rint(np.clip(rgba, 0, 1)*255).astype(np.uint8)).save(run / f"node-{node_id}-{index}.png")
                (run / f"node-{node_id}-response.json").write_text(values_out[4], encoding="utf-8")
            return values_out

        for node_id in outputs:
            await evaluate(node_id)
        (run / "state.json").write_text(json.dumps({"state": "completed"}), encoding="utf-8")
        print(f"EXECUTED {path.name}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy-root", type=Path, default=ROOT.parents[1])
    parser.add_argument("--execute", nargs="*", default=[], help="Filename prefixes to execute (billable); default is validation only.")
    asyncio.run(main(parser.parse_args()))
