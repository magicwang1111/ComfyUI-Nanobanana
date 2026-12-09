def _count(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _usage_counts(response):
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
    if prompt is not None and cached is not None:
        cached = min(cached, prompt)
    return {"input": prompt, "cached": cached, "image": image_tokens, "text": text_tokens,
            "thoughts": thoughts, "output": _count(usage.get("candidatesTokenCount", usage.get("candidates_token_count")))}


def estimate_pro_cost(response, image_count, resolution):
    item = _usage_counts(response)
    prompt, cached, thoughts = item["input"], item["cached"], item["thoughts"]
    image_tokens, text_tokens = item["image"], item["text"]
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


def estimate_nano_banana_3_cost(response):
    """User-supplied Vapeur USD rates per million tokens; use reported usage only."""
    item = _usage_counts(response)
    if item["text"] is None and item["image"] is not None and item["output"] is not None and item["output"] >= item["image"]:
        item["text"] = item["output"] - item["image"]
    cost = 0.0
    if item["input"] is not None and item["cached"] is not None:
        cost += (item["input"] - item["cached"]) * 1.5 + item["cached"] * 0.15
    for key, rate in (("image", 30), ("text", 7.5), ("thoughts", 7.5)):
        if item[key] is not None:
            cost += item[key] * rate
    item.update(usd=cost / 1_000_000, estimated_image=False,
                partial=any(item[key] is None for key in ("input", "cached", "image", "text", "thoughts")))
    return item


def format_cost_summary(estimates):
    if all(item[key] is None for item in estimates for key in ("input", "image", "text", "thoughts")):
        return "本次费用（预估）：无法估算（未返回用量）；以账单为准"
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
        lines.append("未返回的用量未计入；以账单为准")
    elif estimated:
        lines.append("图片按分辨率估算；以账单为准")
    return "\n".join(lines)
