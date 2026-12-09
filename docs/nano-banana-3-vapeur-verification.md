# Nano Banana 3：Vapeur 实测

测试日期：2026-12-09。模型：`gemini-nano-banana-3`。入口：`https://api.vapeur.ai/gemini/v1beta/models/gemini-nano-banana-3:generateContent`，Bearer 鉴权，600 秒超时，不自动重试 POST。

共 43 个请求：41 个 HTTP 200，2 个 HTTP 400。**HTTP 200 不代表编辑精度或所有输出承诺都通过**。两个 400 分别是模型不支持的 `512` 和故意提交的全黑无效遮罩。单次实测约 2–49 秒，不构成服务延迟保证。

本机完整证据：[图片与参数报告](../tmp/nano-banana-3-capabilities/report.html)、[全部测量 JSON](../tmp/nano-banana-3-capabilities/results.json)。每个用例保存请求参数、去除图像 base64 和 thought signature 的响应、原始输出文件及测量结果。多轮测试另外保留本地完整会话以原样回传签名。

## 测试结果

| 能力 | 实测结果 |
|---|---|
| 1K / 2K / 4K / 8K 生成 | 分别返回 1024² / 2048² / 4096² / 8192²；约 10.7 / 13.1 / 22.4 / 38.0 秒 |
| 自定义尺寸 | `imageSize: "1536x1024"` 返回精确 1536×1024 |
| 512 | HTTP 400；错误明确列出 1K、2K、4K、8K 或 WIDTHxHEIGHT |
| 极端宽高比 | 1:8 返回 352×2816；8:1 返回 2816×352 |
| 普通编辑 | 替换杯子图案、删除杯子、添加勺子、水彩风格转换、双参考图合成均完成，已检查图片 |
| 连续编辑 | 原样回传模型内容及 thought signature；第一轮蓝圆改金星，第二轮金星改紫色爱心成功 |
| 二值遮罩 | 照片与纯色图均局部编辑成功；全黑遮罩被拒绝；区域外像素并非严格无损，详见下文 |
| 透明生成 | 返回真实 RGBA PNG，存在 alpha=0 与 alpha=255 |
| 透明图编辑 | TRANSPARENT / AUTO 保留透明背景；OPAQUE 返回不透明图；半透明值不保真 |
| 单物体、多物体、涂画标记分割 | 分别输出对应透明图；照片杯子抠图保留杯柄且挖空柄内背景 |
| 分层 | 几何图输出 4 层，照片输出背景/杯子/勺子 3 层；图层全画布对齐，前景带真实 alpha |
| 直接放大 | 无文字、无 aspectRatio，UPSCALE 分别返回 2048² / 4096² / 8192²；8K 输入为样图经本地 Lanczos 放大得到的 2048² PNG |
| 分层 SVG | 返回 SVG 与 PNG 预览；SVG 有 3 个 g 分组、2 个可编辑 text、0 个嵌入位图；有外部字体依赖 |
| Dense instance / depth / normals | 返回预期风格的像素对齐 RGB 图；实例分割颜色正确；深度和法线未经几何真值标定 |
| Thinking | MINIMAL / MEDIUM / HIGH 全部接受；本组思考 Token 分别为 173 / 465 / 1069，单样本不能证明普遍性能差异 |
| Google Web / Image Search | 返回图片及 groundingMetadata，分别包含网页查询/图片查询与来源；网页 3 个来源块、图片 4 个来源块 |
| 14 参考图输入 | 14 个图片 part 被接受，输出按要求修改；使用重复图，仅证明数量链路，不证明 14 个独立主体的还原能力 |
| 视频输入 | 本地 2 秒静态 MP4 经 inlineData 输入成功，按要求修改画面；未测试长视频或时序推理 |
| 文字输出 | 本轮普通图像请求虽设 IMAGE+TEXT，均无独立文字；SVG 请求同时返回文字及文件 |

## 编辑精度边界

### 遮罩外像素

遮罩白色编辑，黑色保护，使用与原图同尺寸的二值 PNG。请求采用 REST 官方字段 `imageMetadata.referenceType: BASE_IMAGE / MASK`，输出使用 `generationConfig.responseFormat.image.mimeType: IMAGE_PNG`，避免用 JPEG 输出混淆测量。

| 输入 | 遮罩外完全一致像素 | 遮罩外 RGB 平均绝对差（0–255） | 遮罩内平均绝对差 |
|---|---:|---:|---:|
| 杯子照片 | 49.98% | 0.3664 | 65.61 |
| 纯色图 | 57.94% | 0.1687 | 49.48 |

主要修改发生在遮罩内，但不能称为“区域外每个像素完全不变”。无法仅凭这些测试判断差异由模型、服务端转换还是中转处理引入。

若工作流要求严格保留，生成后使用原遮罩把编辑区域合成回原图。报告目录中的 `hard_mask/locally-composited-exact.png` 和 `hard_mask_flat/locally-composited-exact.png` 是**本地后处理演示**，不是 API 原始结果；两张图的遮罩外像素均 100% 保持原值。ComfyUI 可用 ImageCompositeMasked 执行同样操作。

### 半透明保留

输入包含 alpha=128 的蓝色圆盘。TRANSPARENT、AUTO 以及额外明确要求“逐像素保留 alpha=128”的测试均把该区域改为约 alpha=255。背景透明度保留，但**内部半透明值未保留**；边缘也有轻微变化。约 96.7% 的全画布 alpha 一致率主要来自大片透明背景，不能解释为半透明编辑保真。

### 图层与 SVG

几何图 4 层重合成后与原图 RGB 平均绝对差约 0.63/255；真实照片 3 层约 5.36/255。分层适合拆元素和替换背景，不是无损文件分层。

SVG 使用真实向量图形与可编辑文字，但包含两条 `@import`，引用 Google Fonts 的 Archivo Black 和 Space Grotesk。输出不是完全离线自包含文件；离线使用需移除外部字体并采用本地字体或自行内嵌字体。原文件保留未改。

## 节点现状与复现

基础 `ComfyUI-Nanobanana Nano Banana 3` 节点已修正为 1K / 2K / 4K / 8K，IMAGE 转换仍为 RGB。上述 43 次测试是专项脚本的 API 实测；随后新增的 [Advanced 节点](nano-banana-3-advanced.md) 已接入遮罩、透明度、分层、SVG、多轮会话等参数，并提供可选本地严格遮罩与 alpha 恢复。

```powershell
python scripts/vapeur_capability_probe.py --list
python scripts/vapeur_capability_probe.py --cases hard_mask layers svg
python scripts/vapeur_capability_probe.py --report
```

已有用例目录自动跳过，避免重复收费。`--report` 无网络调用。脚本读取现有节点的 Vapeur 密钥，不将密钥写入报告。测试样图路径在脚本顶部 `MUG` 指定；复制到其他机器需提供对应样图。视频案例依赖已有 `inputs/scene.mp4`，真实照片分层依赖添加勺子的测试输出。测试范围是上述 generateContent 图像能力；未测试 Interactions、Batch 作业、并发上限及所有参数组合。

官方来源（本次已在线读取）：

- [Google Nano Banana generateContent 指南](https://aistudio.google.com/docs/image-generation.md?generate-content=true)
- [Google generateContent API 参考](https://aistudio.google.com/api-reference/generate-content.md)
- [Google 文档索引](https://aistudio.google.com/llms.txt)

API 参考的通用 imageSize 列表与新模型指南存在更新差异，因此以上结论以实际请求和解码后的文件为依据。Google 官方定价未当作 Vapeur 实际扣费金额。
