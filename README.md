# ComfyUI-Nanobanana

通过 Vapeur 或 AIHubMix 的 Gemini 原生图像接口生成图片，支持参考图、并行请求与标准 ComfyUI IMAGE 输出。

## 节点

| 节点 | 内置模型 |
| --- | --- |
| Nano Banana | `gemini-2.5-flash-image` |
| Nano Banana 2 | `gemini-3.1-flash-image-preview` |
| Nano Banana 3 | `gemini-nano-banana-3` |
| Nano Banana 3 Advanced | `gemini-nano-banana-3`（Vapeur 高级编辑） |
| Nano Banana Pro | `gemini-3-pro-image-preview` |

生成节点保留 prompt、seed、aspect_ratio、response_mode、system_prompt、parallel_requests 和可选参考图。2 / Pro 提供 resolution、thinking_level；2 另有 include_thoughts 和 thought_image 输出。

Nano Banana 3 使用 Vapeur 模型 ID，提供文生图和参考图编辑，输出 image、text、response_json。分辨率选项为已实测的 1K / 2K / 4K / 8K；此模型会拒绝 `512`。未验证 AIHubMix 对此模型 ID 的支持。

2026-12-09 对 Vapeur 的扩展实测确认了自定义像素尺寸、直接放大、RGBA、二值遮罩、分层、SVG、搜索和 Thinking 参数。基础节点图像输出仍为 RGB；新增 Advanced 节点接入这些功能，并提供严格遮罩合成、输入 alpha 恢复与多轮会话。日常使用 [单一全能工作流](examples/14_nb3_all_in_one_edit.json)，尺寸按 resolution 和比例自动计算，不显示 custom_size；参考图接口随连接自动增加，普通请求总计最多 14 张。逐项控件和各模式用法见 [图片编辑使用说明](docs/nano-banana-3-edit-guide.md)，上游精度边界见 [能力测试说明](docs/nano-banana-3-vapeur-verification.md)。

前端不显示 `api_source` 或 `model_override`。服务商与模型别名统一由后端配置决定。

## 配置

安装 `requirements.txt` 中的依赖，将 `config.example.json` 复制为 `config.local.json`：

```json
{
  "api_source": "vapeur",
  "vapeur_api_key": "",
  "aihubmix_api_key": "",
  "request_timeout": 60,
  "vapeur_base_url": "https://api.vapeur.ai",
  "aihubmix_base_url": "https://aihubmix.com/gemini",
  "send_seed": true,
  "vapeur_model_overrides": {},
  "aihubmix_model_overrides": {}
}
```

- `api_source` 只接受 `vapeur` 或 `aihubmix`，缺省为 `vapeur`。
- 两条链路分别读取自己的密钥，优先 JSON，其次环境变量 `VAPEUR_API_KEY` / `AIHUBMIX_API_KEY`，不交叉回退。
- 已移除 Google 官方直连、Google 密钥配置和旧 `configured` 链路。原 AIHubMix 用户将 `api_key` 改为 `aihubmix_api_key`，并设置 `api_source` 为 `aihubmix`。
- `request_timeout` 单位为秒，最小 5，默认 60。
- Vapeur 图像生成建议设置 `request_timeout` 为 600。
- `send_seed=false` 时不发送 `generationConfig.seed`。
- `config.local.json` 已加入 `.gitignore`，每次执行重新读取。修改配置无需重启；更新节点代码后需重启 ComfyUI 并刷新页面。

若服务商模型 ID 与内置名称不同，在对应服务商的 `*_model_overrides` 中添加映射。例如：

```json
{
  "vapeur_model_overrides": {
    "gemini-3-pro-image-preview": "服务商实际模型ID"
  }
}
```

参数校验仍按节点内置模型规格执行。旧工作流加载时会移除原 `api_source` 和 `model_override` 的控件值，保留其他参数位置。

## 请求链路

| 服务商 | 图像生成地址 | 鉴权 |
| --- | --- | --- |
| Vapeur | `https://api.vapeur.ai/gemini/v1beta/models/{model}:generateContent` | `Authorization: Bearer ...` |
| AIHubMix | `https://aihubmix.com/gemini/v1beta/models/{model}:generateContent` | `x-goog-api-key` |

同步与异步客户端均支持 `list_models()`，以 Bearer 鉴权访问服务商根路径 `GET /v1/models`，返回 `object` / `data` 原始结构。不会在启动或生成时自动拉取模型列表，也不会把列表显示到前端。

Vapeur 的 Nano Banana Pro 默认使用 `gemini-3-pro-image`，可由后端模型映射覆盖。Vapeur 与 AIHubMix 的 Nano Banana Pro 均自动移除不受支持的显式 `thinkingLevel`，Nano Banana 2 保持原样。AIHubMix 协议参见其 [Gemini 指南](https://docs.aihubmix.com/cn/api/Gemini-Guides.md)。

## 输出与限制

- 标准 IMAGE 输出可接 PreviewImage / SaveImage；另有 text 和 response_json。
- response_json 隐去 base64 图像数据，保留响应其余结构。
- 支持 inlineData / inline_data 图像响应。Nano Banana 2 未返回 thought 图时输出占位黑图。
- Nano Banana 最多 3 张参考图，2 / Pro 最多 14 张。
- 只支持单次 Gemini 原生请求，不保存会话或 thought signatures，不支持 grounding 或 Chat Completions 格式。
- 示例工作流见 [examples/README.md](examples/README.md)。

## 测试

```bash
python -m unittest discover -s tests -v
node tests/test_workflow_migration.mjs
```

Vapeur 实测脚本复用节点配置与客户端，直接调用默认超时 600 秒，`--node` 使用节点配置的超时，不自动重试生成请求。生成命令会产生 API 用量，输出图片和去除 base64 的响应保存在 `tmp/vapeur-probes/`：

```bash
python scripts/vapeur_image_probe.py --list-models
python scripts/vapeur_image_probe.py --model gemini-nano-banana-3
python scripts/vapeur_image_probe.py --node --image reference.png --prompt "Change the mug to green; preserve the composition."
```

专项脚本 `scripts/vapeur_capability_probe.py` 提供 `--list`、`--cases CASE ...` 和 `--report`。`--report` 仅从已有结果生成报告，不调用 API。已有测试目录会跳过，避免重复计费；测试使用本机已有的杯子样图，完整输入和报告位于 `tmp/nano-banana-3-capabilities/`。

## 节点费用预估

生成完成后，节点底部显示本次费用预估和 Token 用量，不新增输出插槽或模型切换控件。并行请求的费用汇总显示。

采用用户提供的 Vapeur 价格（USD / 百万 Tokens），价格变化后需更新：

| 模型 | 输入 | 缓存输入 | 文本输出 | 思考输出 | 图片输出 |
|---|---:|---:|---:|---:|---:|
| `gemini-3-pro-image` | 2 | 0.2 | 12 | 12 | 120 |
| `gemini-nano-banana-3` | 1.5 | 0.15 | 7.5 | 7.5 | 30 |

Pro 优先使用 `usageMetadata` 模态明细；缺少图片 Token 数时按生成张数及请求分辨率估算：1K/2K 每张 1120 Tokens，4K 每张 2000 Tokens。该换算参考 [Google 价格说明](https://ai.google.dev/gemini-api/docs/pricing)，假设 Vapeur 沿用同一计量方式。

Nano Banana 3 基础和 Advanced 节点均按实际返回的用量计算；缓存输入从普通输入扣除，文本和思考分别计算。若未列 TEXT 明细但有图片及总候选输出量，用两者差值计算文本量。缺失的用量标为“部分费用”，完全无用量则显示“无法估算”；不把总 Token 当图片，也不按所选分辨率猜测自定义尺寸、遮罩或多图层的用量。不包含搜索等工具费用，实际扣费以服务商账单为准。

其他服务商或模型显示暂无价格配置。费用文本不写入工作流控件值，原始 `response_json` 输出保持不变。
