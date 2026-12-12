# -*- coding: utf-8 -*-
"""Pick Raon reasoning effort from the user prompt automatically."""

from __future__ import annotations

import re

REASONING_LEVELS = ("none", "low", "medium", "high", "xhigh", "max")

_DEEP = re.compile(
    r"\b(prove|theorem|debug|root\s+cause|step[\s-]by[\s-]step|"
    r"analyze\s+in\s+depth|formal|rigorous|optimize|architect)\b",
    re.IGNORECASE,
)
_CODE = re.compile(r"\b(implement|refactor|unit\s+test|api|sql|regex)\b", re.IGNORECASE)
_QUICK = re.compile(r"\b(hi|hello|thanks|thank\s+you|yes|no|ok|okay|sure)\b", re.IGNORECASE)


def infer_reasoning_effort(prompt: str, *, mode: str = "chat") -> str:
    text = (prompt or "").strip()
    if not text:
        return "medium"
    if len(text) < 28 and _QUICK.fullmatch(text.replace("!", "").replace(".", "").strip()):
        return "none"
    if _DEEP.search(text) or len(text) > 420:
        return "max"
    if len(text) > 220 or (mode == "work" and _CODE.search(text)):
        return "xhigh"
    if len(text) > 120 or "?" in text:
        return "high"
    if len(text) > 50:
        return "medium"
    return "low"