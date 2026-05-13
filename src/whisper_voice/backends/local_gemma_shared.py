# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Soroush Yousefpour
"""Shared prompt and output handling for Local Gemma parent/helper code."""

from __future__ import annotations

FALLBACK_PROMPT = (
    "你是一个中文语音输入文本清理器。"
    "请对语音识别结果做轻量清理：删除多余语气词、重复和卡顿，保持原意与口语风格，只输出清理后的文本。"
)


def resolve_prompt(raw_prompt: str) -> str:
    prompt = (raw_prompt or "").strip()
    return prompt or FALLBACK_PROMPT


def build_messages(text: str, prompt: str) -> list[dict]:
    return [
        {"role": "system", "content": [{"type": "text", "text": prompt}]},
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": f"待处理文本：\n{text}",
                }
            ],
        },
    ]


def post_process(result: object, original_text: str, prompt: str) -> str:
    raw_text = str(result).strip()
    text = raw_text
    lower = text.lower()
    start_tag = "<cleaned>"
    end_tag = "</cleaned>"
    if start_tag in lower and end_tag in lower:
        start_idx = lower.rfind(start_tag)
        end_idx = lower.find(end_tag, start_idx + len(start_tag))
        if end_idx != -1:
            text = text[start_idx + len(start_tag):end_idx].strip()
            lower = text.lower()

    markers = ("清理后：", "assistant", "Assistant:", "回答：")
    lowered = lower
    for marker in markers:
        idx = lowered.rfind(marker.lower())
        if idx != -1:
            text = text[idx + len(marker):].strip()
            lowered = text.lower()

    text = text.strip().strip('"').strip("'")
    if not text:
        return ""

    if len(text) < 2 or "标签" in text:
        return original_text.strip()

    prompt_head = (prompt or "").strip()[:32]
    if prompt_head and prompt_head in text:
        return original_text.strip()

    leakage_markers = (
        "你是一个中文",
        "任务：",
        "要求：",
        "原文：",
        "请把最终结果放在",
        "请只输出清理后的最终文本",
    )
    if any(marker in text for marker in leakage_markers):
        return original_text.strip()
    if any(marker in raw_text for marker in leakage_markers) and "<cleaned>" not in raw_text.lower():
        return original_text.strip()
    return text
