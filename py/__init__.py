from .api.capabilities import NODE_PREFIX
from .advanced import NanoBanana3Advanced, NanoBanana3SaveImage, NanoBanana3SaveSVG, NanoBananaSaveSVG
from .nodes import (
    NanoBananaSaveImage,
    NanoBanana25Node,
    NanoBanana31Node,
    NanoBanana21Node,
    NanoBanana3Node,
    NanoBananaProNode,
)


def _node_name(label):
    return f"{NODE_PREFIX} {label}"


NODE_CLASS_MAPPINGS = {
    _node_name("Save Image"): NanoBananaSaveImage,
    _node_name("Nano Banana"): NanoBanana25Node,
    _node_name("Nano Banana 2"): NanoBanana31Node,
    _node_name("Nano Banana 2.1"): NanoBanana21Node,
    _node_name("Nano Banana 3"): NanoBanana3Node,
    _node_name("Nano Banana 3 Advanced"): NanoBanana3Advanced,
    _node_name("Nano Banana 3 Save Image"): NanoBanana3SaveImage,
    _node_name("Nano Banana 3 Save SVG"): NanoBanana3SaveSVG,
    _node_name("Save SVG"): NanoBananaSaveSVG,
    _node_name("Nano Banana Pro"): NanoBananaProNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {key: key for key in NODE_CLASS_MAPPINGS}
