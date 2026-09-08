def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def estimate_pro_cost(response, image_count, resolution):
    usage = response.get("usageMetadata") or response.get("usage_metadata") or {}
    if not isinstance(usage, dict):
        usage = {}
    prompt = _count(usage.get("promptTokenCount", usage.get("prompt_token_count")))
    cached = _count(usage.get("cachedContentTokenCount", usage.get("cached_content_token_count", 0)))
    thoughts = _count(usage.get("thoughtsTokenCount", usage.get("thoughts_token_count")))
    details = usage.get("candidatesTokensDetails", usage.get("candidates_tokens_details", []))
    image_tokens = None
    text_tokens = None
    if isinstance(details, list):
        counts = {}
        for detail in details:
            if isinstance(detail, dict):
                count = _count(detail.get("tokenCount", detail.get("token_count")))
                if count is not None:
                    modality = str(detail.get("modality", "")).upper()
                    counts[modality] = counts.get(modality, 0) + count
        image_tokens = counts.get("IMAGE")
        text_tokens = counts.get("TEXT")
    estimated_image = image_tokens is None
    if estimated_image:
        image_tokens = image_count * (2000 if resolution == "4K" else 1120)
    cost = image_tokens * 120 / 1_000_000
    if prompt is not None:
        cached = min(cached or 0, prompt)
        cost += ((prompt - cached) * 2 + cached * 0.2) / 1_000_000
    if text_tokens is not None:
        cost += text_tokens * 12 / 1_000_000
    if thoughts is not None:
        cost += thoughts * 12 / 1_000_000
    return {"usd": cost, "input": prompt, "cached": cached, "image": image_tokens,
            "text": text_tokens, "thoughts": thoughts, "estimated_image": estimated_image,
            "partial": any(v is None for v in (prompt, text_tokens, thoughts))}


def format_cost_summary(estimates):
    total = sum(item["usd"] for item in estimates)
    partial = any(item["partial"] for item in estimates)
    estimated = any(item["estimated_image"] for item in estimates)
    def token_total(key):
        values = [item[key] for item in estimates]
        return "未返回" if any(v is None for v in values) else f"{sum(values):,}"
    scope = "（部分费用）" if partial else ""
    image_label = "图片输出估算" if estimated else "图片输出"
    lines = [f"本次费用（预估）：${total:.6f}{scope}",
             f"输入 {token_total('input')} · 缓存 {token_total('cached')} · {image_label} {token_total('image')} tokens",
             f"文本输出 {token_total('text')} · 思考 {token_total('thoughts')} tokens"]
    if partial:
        lines.append("未返回的输入/文本/思考用量未计入；以账单为准")
    elif estimated:
        lines.append("图片按分辨率估算；以账单为准")
    return "\n".join(lines)
