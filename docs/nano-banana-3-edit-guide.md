# Nano Banana 3 全能图片编辑工作流使用说明

日常只需一个文件：`NanoBanana3_All_In_One_Edit.json`。中间节点切换 `task` 即可编辑、遮罩修改、抠图、分层、放大、转 SVG，或生成深度/法线/实例图。每次运行只执行当前选择的功能。

节点：`ComfyUI-Nanobanana Nano Banana 3 Advanced`；模型：`gemini-nano-banana-3`；服务：Vapeur。沿用插件 `config.local.json` 的 Vapeur 地址和密钥，建议超时 600 秒。工作流不含密钥，每次实际生成会消耗 API 用量。

## 1. 第一次打开

1. 更新后重启 ComfyUI，浏览器按 **Ctrl+F5** 刷新，再把桌面 JSON 拖入画布。只刷新页面不会更新已运行的 Python 节点。
2. 在左上 **① 原图** 点“选择文件上传”，选自己的图片。
3. 中间选 `task=generate_edit`，在 `prompt` 写修改要求，例如“把外套改成深蓝色，保留人物五官、姿势和背景”。
4. 先用 `resolution=1K`、`aspect_ratio=auto`、`background=AUTO`，其余保持默认。
5. 点击右上“运行”。右侧 **③ 图片预览与保存** 会显示结果，并自动保存 PNG。

默认黑白遮罩只在 masked_edit 时使用；默认参考图未连接，不会发送。修改自己的图片时，请同步更换匹配的遮罩。

| 文件 | 位置 |
|---|---|
| 桌面工作流 | `C:\Users\Administrator\Desktop\NanoBanana3_All_In_One_Edit.json` |
| 桌面说明 | `C:\Users\Administrator\Desktop\NanoBanana3_All_In_One_Edit_使用说明.md` |
| ComfyUI 工作流副本 | `D:\ComfyUI\user\default\workflows\NanoBanana3\14_nb3_all_in_one_edit.json` |
| 生成结果 | `D:\ComfyUI\output\nanobanana3` |
| 示例图片 | `D:\ComfyUI\input\nanobanana3_examples_*.png` |

启用账户插件时，结果可能在 `output/日期/用户名/nanobanana3`。SVG 保存节点会显示实际相对路径与“下载 SVG 文件”链接；画布中的 PNG 是预览，不代表只生成了 PNG。

## 2. 最多几张图？如何动态添加？

**普通请求最多 14 张，通常是 1 张原图 + 13 张参考图。** 已实测 Vapeur 接受 14 张普通图片；该项使用重复参考图，验证的是数量接收，不代表 14 个不同主体都能准确还原。

初始只显示一个空 `reference_1` 接口（内部名 `references.reference_1`）。连接后自动出现下一空接口，最多 13 个参考接口；断开后多余空接口会收起。使用 ComfyUI 原生动态接口，保存后再打开可恢复连接，无需填写图片数量。

1. 在左下“可选参考图”上传第二张图片。
2. 从它的 **IMAGE** 输出拖线到编辑节点的 **reference_1**。
3. 要第三张图，复制一个 Load Image 节点，上传第三张图，连接新出现的 **reference_2**；后续同理。
4. 提示词写清分工：“第 1 张是待编辑原图；第 2 张只参考衣服款式；第 3 张只参考颜色。保持第 1 张人物的身份、姿势和背景。”

发送顺序为 images 中的图片，再按参考接口编号从小到大发送。不同参考图可以有不同尺寸，不必先用 Image Batch 拼接。断开中间接口后，以当前编号和实际连线为准。

**限制按图片张数计算，不按连线数量计算。** 一个 IMAGE batch 包含 4 张就占 4 张。建议 images 只接一张原图，其余接参考接口；多张原图 batch 会成为一次多图请求，不是逐张独立编辑。

遮罩在 API 请求中也是一张 PNG。14 张普通图片的测试不能证明“14 张图片再加遮罩”也可用；遮罩编辑建议合计控制在 14 张内，即原图 + 遮罩 + 最多 12 张参考图。本次动态接口的真实执行验证覆盖了原图 + 遮罩 + 1 张参考图。

## 3. 编辑节点每个控件的作用

| 控件 | 作用、选项和建议 |
|---|---|
| `task` | 当前功能，见第 5 节。切换后检查提示词和专用开关。 |
| `prompt` | 写明修改什么、保留什么、各参考图做什么。普通/遮罩编辑必须填写；upscale 不使用文字。 |
| `resolution` | 1K / 2K / 4K / 8K，与比例自动计算像素尺寸。先用 1K 确认效果；放大只能用 2K/4K/8K。 |
| `aspect_ratio` | auto 跟随第一张输入图比例；会话没有新图时跟随最近会话图片；无图时为 1:1。也可选固定比例，改变比例可能重新构图。 |
| `background` | AUTO 自动决定；TRANSPARENT 请求真正透明背景；OPAQUE 不透明。segment 固定透明，layers 固定 AUTO，upscale 忽略。 |
| `thinking_level` | minimal / medium / high，默认 medium。复杂多图理解、分层可选 high，可能增加耗时和用量；upscale 忽略。 |
| `seed` | 随机种子，默认 42，在服务配置支持时发送。固定值有助于对比提示词，但云端不保证逐次完全相同；upscale 不发送。 |
| `control_after_generate` / 生成后控制 | 下一次 seed 的处理：fixed 不变；increment 加 1；decrement 减 1；randomize 随机。不是输出张数。 |
| `strict_mask` | 仅 masked_edit 生效。true 把白色区域结果合成回原图，黑色区域逐像素不变；false 使用上游原始结果，遮罩外可能变化。普通编辑中开启它不会产生保护效果。 |
| `preserve_input_alpha` | 恢复输入 alpha，包括半透明像素。只用于一张 RGBA 原图的 generate_edit / masked_edit。默认 false；改色且轮廓不变时可开。切换其他 task 前关闭。 |
| `layer_count` | 仅 layers 使用，期望拆分 3–6 层，默认 4。通过提示词控制，实际数量以模型返回为准；其他模式不控制图片数。 |
| `search` | off 不搜索；web 网页；image 图片；web+image 两者。一般照片编辑用 off，需要外部资料时启用；可能增加用量。upscale/svg 不发送搜索工具。 |
| 运行后的尺寸/费用文字 | 只读状态，显示实际宽高、图片数、美元费用预估，以及输入、缓存、图片、文本、思考 token 用量。用量缺失会标为部分费用或无法估算。 |

### 尺寸自动计算，不再显示 custom size

custom_size 已从节点输入移除，不需要手填宽高。支持比例：auto、1:1、1:4、4:1、1:8、8:1、2:3、3:2、3:4、4:3、4:5、5:4、9:16、16:9、21:9。

| resolution | 1:1 | 16:9 | 9:16 |
|---|---|---|---|
| 1K | 1024×1024 | 1344×756 | 756×1344 |
| 2K | 2048×2048 | 2720×1530 | 1530×2720 |
| 4K | 4096×4096 | 5440×3060 | 3060×5440 |
| 8K | 8192×8192 | 10880×6120 | 6120×10880 |

K 是分辨率档位，不意味着任何比例的长边都是该数值。标准比例采用尺寸表；auto 遇到非标准比例时按原比例和档位像素面积计算、取整。

**像素保护优先于分辨率选择：** masked_edit + strict_mask=true，或 preserve_input_alpha=true 时，输出请求固定为原图宽高，避免缩放损伤保护区域和透明边缘。需要放大时先编辑，再将结果送入 upscale。upscale 保持原比例，由服务端解释分辨率档位。

### 费用如何计算

按提供的 Vapeur 价格，单位为 USD / 百万 tokens：输入 $1.5，缓存输入 $0.15，图片输出 $30，文本输出与思考输出各 $7.5。

`费用 = [(输入 − 缓存) × 1.5 + 缓存 × 0.15 + 图片输出 × 30 + 文本输出 × 7.5 + 思考输出 × 7.5] ÷ 1,000,000`

根据 API 的 usageMetadata 计算，缓存不会重复计入普通输入；缺少 TEXT 明细而有总候选输出与 IMAGE 明细时，用其差值得到文本量。缺失用量不按所选 K 档位猜测，尤其是严格遮罩、自定义比例和多图层场景；显示“部分费用”或“无法估算”。搜索工具费用不包含在内，最终以 Vapeur 账单为准。

## 4. 每个接口和辅助节点

### 编辑节点左侧输入

| 接口 | 用法 |
|---|---|
| `images` | 待编辑原图。本工作流已接“保留原图透明度”的 RGBA 输出；RGB/JPG 也可用。仅 generate_edit/svg 可不接图片进行生成。 |
| `mask` | 白色/1 可改，黑色/0 保护；仅 masked_edit 使用，必须为一张与原图同宽高的遮罩。 |
| `conversation` | 前一 Advanced 节点的会话输出，用于连续编辑；不是图片输入，默认不接。 |
| `reference_1…13` | 动态参考 IMAGE。若参考图也要保留 alpha，先用 Join Image with Alpha 合成 RGBA 再接入。 |

### 编辑节点右侧输出

| 接口 | 含义 |
|---|---|
| `images` | RGB 图像；多图层/多结果为 IMAGE batch，保持 API 返回顺序。 |
| `transparency_mask` | 输出透明度，**0 不透明、1 透明**；不是本轮输入的编辑遮罩。 |
| `svg` | SVG 文本，已接自动保存；仅 SVG 模式有内容。 |
| `text` | 模型说明，可能为空；需要看时连接已有的 STRING 文本显示节点。 |
| `response_json` | 调试信息，已省略图片 base64 和签名；包含本地后处理说明，日常不用接。 |
| `conversation` | 带原始内容和签名的会话，可接下一个 Advanced；不要连回自身。 |

### 其他节点与按钮

| 节点 / 控件 | 用法 |
|---|---|
| Load Image 的 image 下拉框 | 选择已在 ComfyUI input 内的图片。 |
| 选择文件上传 | 从电脑上传并选中新图。原图、遮罩、参考图分别选择。 |
| Load Image 的 IMAGE / MASK | IMAGE 是颜色图；MASK 是反向 alpha。**不透明黑白 PNG 的 MASK 通常全黑，不代表黑白图中的白色区域。** |
| 原图后的 Join Image with Alpha | 合并颜色图和 alpha 为 RGBA，已接好，无需设置；普通 JPG 会得到全不透明原图。 |
| Image to Mask 的 channel | 保持 red，把黑白图红通道转为编辑 MASK。灰度 >0.5 判为可编辑，其余保护，是硬遮罩而不是羽化。 |
| 输出后的 Join Image with Alpha | 合并 RGB 与 transparency_mask，保留透明 PNG；不要把它的 alpha 接成输入编辑遮罩。 |
| Nano Banana 3 Save Image | 专用 PNG 自动保存节点，仅有 images 输入，没有可编辑控件。固定保存到 output/nanobanana3，以模型名 + 本机时间戳 + 序号命名，多图分别保存；保留透明度和工作流信息。 |
| Nano Banana 3 Save SVG | 专用 SVG 自动保存节点，仅有 svg 输入，没有可编辑参数。生成后显示 SVG 预览、只读保存路径和“下载 SVG 文件”；没有 SVG 时显示跳过提示。path 输出仍为实际保存路径。 |
| 页面“运行” | 加入队列。PNG 和 SVG 两个保存节点共享同一次模型调用。 |
| 页面“批次数量” | 队列运行次数，不是参考图数量。日常保持 1；增加可能多次调用，相同参数也可能命中缓存。 |
| 适应视图（`.`） | 让全部节点进入视野；滚轮缩放，拖标题移动节点。其他快捷键可在页面的键盘快捷键面板查看。 |

## 5. 各功能如何使用

自动文件名示例：`gemini-nano-banana-3_20261209_173000_00001_.png`、`gemini-nano-banana-3_20261209_173000_00001.svg`。时间戳为保存时的本机时间，精确到秒；序号防止同秒多图覆盖。PNG 和 SVG 分别记录各自的保存时间。

### A. 普通编辑、换风格、多图融合：generate_edit

上传原图 → generate_edit → 写 prompt → 运行。可改色、换衣、替换背景、改变光线、材质、文字或画风。多图融合按第 2 节连接参考图并说明用途。

提示词：`把杯子改成墨绿色陶瓷，保留蓝色圆形图案、杯柄形状、相机角度、桌面和光线。只修改杯身颜色。`

普通编辑的“保留”是提示约束；要保证区域外像素不动，用 masked_edit。文生图则断开 images 和所有参考图，直接描述画面；透明素材选 TRANSPARENT。

### B. 局部精确修改：masked_edit

1. 上传原图，准备同宽高黑白 PNG：要改的区域涂白，其余涂黑。
2. 在“可选遮罩”上传，保持 IMAGE → Image to Mask(red) → mask 的连线。
3. 选 masked_edit，保持 strict_mask=true，preserve_input_alpha 通常为 false。
4. 提示词：`把白色遮罩内的蓝色圆形图案替换为金色五角星，金属质感，与杯身曲面和光照一致。`
5. 运行。输出为原图尺寸，黑色区域由本地合成精确保留。

新物体和阴影超出白色区域会被裁掉，应给遮罩留足范围。只改 prompt 不会扩大硬遮罩。

也可在 ComfyUI Mask Editor 画遮罩，把其 MASK 直接接到 mask，此时绕过 Image to Mask。**不要把画出的编辑遮罩同时送入原图 Join Image with Alpha**，否则修改区域会成为透明洞。原图颜色/原始 alpha 与编辑遮罩应分别提供；初次建议独立黑白 PNG。

### C. 透明图片改色，保留半透明边缘

上传带 alpha 的 PNG → generate_edit（或 masked_edit）→ background=AUTO/TRANSPARENT → preserve_input_alpha=true。

提示词：`将红色图标改为祖母绿色，保留轮廓、图案和原有透明边缘。`

本工作流已合成 RGBA 输入和输出。该选项固定原尺寸并恢复原始 alpha，适合颜色/纹理变化。移动物体、扩大轮廓、生成新阴影时关闭，否则新内容会被旧透明轮廓裁掉。

### D. 单物体、多物体、圈选抠图：segment

上传原图 → segment → preserve_input_alpha=false → 描述目标 → 运行。自动请求透明背景，不必手工遮罩。

单物体：`仅提取红色杯子，包含杯柄和蓝色图案。去除背景，杯柄中空区域也透明。保持物体在完整画布上的位置。`

多物体：`将杯子和勺子分别输出为两张透明 PNG，不要拼图，每张保持原始画布位置。`

圈选：原图接 images，圈选图接 reference_1；提示 `第 2 张只指出目标，请提取圈内物体并去掉圈线，以第 1 张原图为外观依据。`

实际返回数量和边缘质量由模型决定；右侧会保存所有返回图片。

### E. 拆分多个图层：layers

上传原图 → layers → layer_count=3～6 → preserve_input_alpha=false；复杂图可选 thinking_level=high。

三层提示：`第 0 层：完整桌面和窗户背景，补全被杯子和勺子遮挡的区域；第 1 层：杯子、杯柄与图案，透明背景；第 2 层：勺子，透明背景。各层同画布并保持原位置，分别输出，不要拼图。`

背景固定 AUTO，以便底层不透明、前景透明；返回 batch 各自保存。分层是模型重建，会补画隐藏区域，不保证叠回后逐像素等于原图。layer_count 是期望数量，不是固定输出接口数。

### F. 保持构图直接放大：upscale

上传一张图 → upscale → resolution=2K/4K/8K → preserve_input_alpha=false → 运行。断开无关参考图及 conversation。

仅发送图片、UPSCALE 任务和档位；prompt、比例、背景、Thinking、seed、search 不发送，保持原比例。不能同时换衣或修改内容，请先编辑再放大。8K 放大已有测试要求至少 2K 输入；小图可先放到 2K，再将结果上传后放到 8K。

### G. 可编辑分层 SVG：svg

上传海报/图标 → svg → preserve_input_alpha=false → 描述文字和分组。

提示：`将这张海报转为可编辑 SVG，标题保留为文字；背景、人物剪影、装饰线条、标题分别放入独立 g 分组，使用本地通用字体。`

一次返回 PNG 预览和 SVG，两个保存节点分别保存。用支持 SVG 的编辑器打开向量文件，PNG 本身不可编辑。模型可能返回栅格图片或外部字体引用，可编辑程度以实际 SVG 为准；节点原样保存，不重新栅格化。不要接 conversation，search 不生效。

### H. 深度图：depth

上传原图 → depth → preserve_input_alpha=false。可写 `生成连续场景深度，保持物体边界对齐，不要文字和图例。`

输出 RGB 伪彩色：近处深红、中间黄/绿、远处蓝/紫；不是 16 位深度，也不是可直接读取米数的测量数据。

### I. 表面法线图：normals

上传原图 → normals → preserve_input_alpha=false。可写 `保留杯子和桌面的几何起伏，去掉原始颜色、图案和光照。`

输出相机空间 RGB 法线。提示约定 +x 向右、+y 向上、+z 朝观察者，编码 R=(1−nx)/2、G=(1+ny)/2、B=(1+nz)/2；接其他软件前确认其约定。结果是生成式预测，未用几何真值校准。

### J. 实例颜色图：instance_map

上传原图 → instance_map → preserve_input_alpha=false。可写 `杯子、勺子和桌面各用一种不同纯色，边界与原图对齐，背景黑色，不要标签。`

输出 RGB 实例图，不直接提供对象 ID 数组。要单物体透明素材用 segment；要多张可叠加 PNG 用 layers。

## 6. 连续编辑

最简单：把上次保存的 PNG 上传为下一次原图，再写新要求。

需要模型会话时，可添加第二个 Advanced，将第一个 conversation 输出接第二个同名输入；第二个无需重复连接同一原图。每个编辑节点各调用一次 API，不能接回自身。

conversation 保留服务端原始输出和签名，**不包含本地 strict_mask / preserve_input_alpha 修复**。要在精确保留后的图片上继续编辑，把第一轮 RGB + transparency_mask 合成 RGBA 接下一轮 images，开始新会话。

## 7. 常见问题

| 现象 | 处理 |
|---|---|
| 仍看到 custom_size，或控件值错位 | 重启 ComfyUI，Ctrl+F5，再导入新版桌面 JSON。旧字段已有迁移处理，旧服务端仍运行时不会更新。 |
| 没有下一参考接口 | 先连当前空接口；需要支持原生 Autogrow 的 ComfyUI 前后端，本机实际页面已验证。 |
| 缺少图片 | 重新选择或上传；新版样图放在 input 根目录，避免子目录图能预览但前端判定缺失。 |
| mask entirely black | 没有白色编辑区，或误接黑白 PNG 的 Load Image MASK；应使用 IMAGE → Image to Mask。 |
| mask dimensions 错误 | 使用一张与原图同宽高的遮罩。 |
| 选 4K 仍为原图尺寸 | strict_mask 或 alpha 保留正在保护像素；完成编辑后单独放大。 |
| 换 task 后 alpha 报错 | 关闭 preserve_input_alpha，它只用于单图普通/遮罩编辑。 |
| 透明背景变白/黑 | 确保输出经过 Join Image with Alpha 再存 PNG；也可能是查看器未显示透明棋盘，请检查 alpha。 |
| 新物体被裁掉 | 检查硬遮罩范围与 alpha 保留，扩大遮罩或关闭旧轮廓保留。 |
| SVG 节点看起来没有输出 | 新版会显示保存路径和下载入口；旧版只有 path 输出接口，无可见提示。先在 output/日期/用户名/nanobanana3 查找文件。更新重启并刷新后显示入口；非 SVG 模式仍会跳过。 |
| 分层数量不符 | 提示词逐层列对象、要求分别输出；最终数量由模型决定。 |
| 放大报错 | 选 2K/4K/8K，关闭 alpha 保留、断开 conversation；小图先得到 2K 再放大到 8K。 |
| 超时 / API 失败 | 检查错误、Vapeur 额度和可用模型，超时建议 600 秒。提交状态不明时先查记录，避免反复运行造成重复用量。 |

## 8. 验证与维护

已检查真实页面中的动态端口增减、13 张参考图保存/重载、控件顺序和布局；后端测试覆盖不同尺寸、编号顺序、batch 张数、零参考图、遮罩保护、alpha 和自动尺寸。通过独立 ComfyUI 实例运行了“原图 + 遮罩 + 参考图”实际编辑。

插件目录的维护入口：

```powershell
python -m unittest discover -s tests -q
node tests/test_workflow_migration.mjs
python scripts/build_all_in_one_workflow.py
python scripts/check_advanced_workflows.py
python scripts/check_automatic_savers.py
```

生成脚本更新桌面及 ComfyUI 工作流，并同步本说明。校验默认不调用 API；`--execute` 才实际生成，已有执行记录会跳过。完整 API 实测见 `docs/nano-banana-3-vapeur-verification.md`。
