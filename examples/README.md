# ComfyUI-Nanobanana Examples

本目录包含基础节点及 Nano Banana 3 Advanced 的可导入 ComfyUI workflow JSON。

## 使用前

- 先在仓库根目录创建并填写 `config.local.json`
- 可以直接复制根目录的 `config.example.json` 作为模板
- 如果 workflow 包含参考图，请先把占位输入图换成你自己的 ComfyUI `Load Image`
- `response_mode` 默认使用 `IMAGE+TEXT`，更方便排查 API 返回

## 包含内容

- `01_comfyui_nanobanana_nano_banana.json`
  基础 `Nano Banana` 文生图 workflow
- `02_comfyui_nanobanana_nano_banana_2.json`
  `Nano Banana 2` 单图参考编辑 workflow，带 `include_thoughts`
- `03_comfyui_nanobanana_nano_banana_pro.json`
  `Nano Banana Pro` 高保真多图参考 workflow

## Nano Banana 3 Advanced

日常使用只需 `14_nb3_all_in_one_edit.json`：加载图片，修改提示词，切换 task，运行即可。无需手填尺寸；resolution 和比例会自动计算尺寸。普通模式保存 PNG，svg 模式同时保存 SVG。

`05_nb3_masked_edit.json` 至 `13_nb3_perception.json` 共 9 个工作流，包含遮罩编辑、透明生成、分层、放大、SVG、alpha 保留、多轮编辑、抠图与视觉图。详见 [高级节点说明](../docs/nano-banana-3-advanced.md)。

示例输入位于 `assets/nanobanana3/`，运行 `python scripts/build_advanced_workflows.py --install D:\ComfyUI` 会以 `nanobanana3_examples_` 前缀安装到 input 根目录；本机已安装。`api/` 是供程序调用及校验使用的 API 格式，拖入界面时使用本目录下的普通 workflow JSON。动态参考图、全部控件与各功能步骤见 [全能编辑使用说明](../docs/nano-banana-3-edit-guide.md)。
