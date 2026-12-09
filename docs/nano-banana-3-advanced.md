# Nano Banana 3 Advanced

完整的逐项控件说明、动态参考图接法与各模式操作，请看 [全能图片编辑使用说明](nano-banana-3-edit-guide.md)。

节点名：`ComfyUI-Nanobanana Nano Banana 3 Advanced`。使用 `config.local.json` 中的 Vapeur 密钥和地址；推荐超时 600 秒。旧基础节点保持兼容。

更新后重启 ComfyUI，再刷新页面。日常编辑只需打开 **`14_nb3_all_in_one_edit.json`**：原图、可选遮罩、透明度和 PNG/SVG 保存已经接好，在同一个节点切换 task 即可。桌面副本为 `NanoBanana3_All_In_One_Edit.json`，也已安装到 `ComfyUI/user/default/workflows/NanoBanana3`。

尺寸自动由 resolution 和 aspect_ratio 得到，不再手填 custom_size。例如 2K + 16:9 = 2720×1530，8K + 16:9 = 10880×6120。auto 跟随输入图（多轮时跟随最近图片）的比例；没有图片时用 1:1。标准比例采用官方尺寸表，其他输入比例按对应档位的像素面积计算并取整。

## 工作流

| 文件 | 用途 |
|---|---|
| `14_nb3_all_in_one_edit.json` | 日常使用：一个工作流覆盖全部编辑模式 |
| `05_nb3_masked_edit.json` | 白色遮罩内编辑；默认严格保留区域外像素 |
| `06_nb3_transparent.json` | 透明背景文生图，保存 RGBA PNG |
| `07_nb3_layers.json` | 拆成背景、杯子、勺子 3 层，分别保存 PNG |
| `08_nb3_upscale.json` | 默认 4K 直接放大；可选择 2K / 8K |
| `09_nb3_svg.json` | 保存可编辑 SVG 和 PNG 预览 |
| `10_nb3_preserve_alpha.json` | 编辑透明图片，恢复原始 alpha，包括半透明 |
| `11_nb3_multi_turn.json` | 蓝圆→金星→紫心，两轮连续编辑，共两次 API 调用 |
| `12_nb3_segment.json` | 抠出杯子，保持画布位置和透明背景 |
| `13_nb3_perception.json` | 法线图；可切换 depth / instance_map |

示例图片已复制到 `ComfyUI/input/nanobanana3_examples_*.png`。更换成自己的图片后即可使用。所有示例默认 1K，放大示例默认 4K。每次生成会消耗 Vapeur API 用量。

## 输入与输出

`images` 是待编辑图片或图片 batch；参考图通过原生动态 `reference_1…13` 接口添加（内部为 `references.reference_1` 等），连接一个后出现下一个，可接受不同尺寸图片。普通请求总计最多 14 张，batch 内各张也计数。输入接受 RGB 或 RGBA。`mask` 仅用于 masked_edit，白色/1 表示可编辑，黑色/0 表示保护。黑白遮罩 PNG 应连接 `Load Image → Image to Mask(red) → mask`；Load Image 的 MASK 是文件透明度，不是黑白像素。

输出顺序：

1. `images`：RGB IMAGE batch，多图层保持 API 返回顺序。
2. `transparency_mask`：ComfyUI 透明度 MASK，0 不透明、1 透明。
3. `svg`：SVG 文件内容，可连接新增的 `ComfyUI-Nanobanana Save SVG`。
4. `text`：模型文字，可能为空。
5. `response_json`：去除 base64 和 thought signature 的响应，注明本地后处理。
6. `conversation`：带原始模型内容及签名的会话，可连接下一次 Advanced 节点。

要保存透明 PNG，将 `images` 与 `transparency_mask` 接到原生 `Join Image with Alpha`，再接 `Save Image`。只保存 RGB 输出会丢失透明度。SVG 保存到 ComfyUI/output 内，自动编号且不覆盖已有文件；默认跳过空 SVG，因此单一工作流在普通编辑模式下也能直接运行。

## 模式与参数

- `generate_edit`：未连接图片时文生图，连接图片时按提示词编辑。
- `masked_edit`：一张原图加同尺寸二值遮罩。`strict_mask=true` 会把生成结果的白色区域合成回原图，保护区域保持原像素。
- `segment`：自动请求透明背景；在 prompt 中描述目标物体，多个目标可要求分别输出。
- `layers`：根据 `layer_count` 拆 3–6 层，固定 AUTO 背景策略，使底层不透明、前景透明。prompt 描述各层内容。
- `upscale`：只发送输入图片和 UPSCALE 任务，忽略 prompt、宽高比、背景、Thinking、seed 和 search。仅允许 2K/4K/8K；8K 需要符合上游要求的至少 2K 输入。
- `svg`：请求 SVG 和 PNG 预览，并提示使用本地通用字体。是否完全自包含仍取决于实际 SVG 内容；不会替换字体或栅格化向量。
- `depth`、`normals`、`instance_map`：生成对应 RGB 视觉图；不能当作经过真值校准的测量值。
- `resolution` + `aspect_ratio`：自动计算 WIDTHxHEIGHT 发送给服务端；已移除 custom 选项和 custom_size 输入。旧工作流自动迁移控件位置，旧 custom 会映射到最接近的档位和比例。
- `search`：off / web / image / web+image。upscale 与 svg 不发送搜索工具。
- `preserve_input_alpha=true`：仅适用于单图 generate_edit / masked_edit，将输入 RGBA 的 alpha 恢复到输出。输入需先经 `Join Image with Alpha`，输出尺寸须与原图一致；适合改色而不改变轮廓，不适合移动或扩展透明物体。

严格遮罩或 alpha 保留时，输出尺寸自动固定为原图尺寸，覆盖 resolution / aspect_ratio 的选择以保持像素对齐；节点不缩放保护像素。若服务端仍返回不一致尺寸则明确报错。几何分层和照片分层是模型重建，不保证无损还原。

conversation 保留的是 API 的原始模型输出及签名，本地 strict_mask / preserve_input_alpha 修改不会写入该会话。要以本地修复图作为下一轮依据，请将其合成为 RGBA 后接到下一节点的 images，并开始新会话。upscale / svg 不接受 conversation 连接。

## 验证与复现

```powershell
python -m unittest discover -s tests -q
python scripts/build_advanced_workflows.py --install D:\ComfyUI
python scripts/check_advanced_workflows.py
```

校验脚本默认不调用外网。`--execute 05 07 09 10 11` 可真实执行选定工作流，会产生 API 用量；已有记录会跳过以避免重复提交。本地工作流检查使用 CPU，无需重启正在运行的 ComfyUI。
