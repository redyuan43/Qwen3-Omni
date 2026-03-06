from __future__ import annotations

import re


DEFAULT_WAKE_ALIASES = (
    "omni",
    "omini",
    "欧米",
    "欧米尼",
    "小欧米",
    "欧米助手",
    "omni助手",
)


def normalize_for_wake(text: str) -> str:
    lowered = text.strip().lower()
    lowered = re.sub(r"[，,。.!！？?：:;；]", " ", lowered)
    lowered = re.sub(r"\s+", " ", lowered)
    return lowered.strip()


def strip_wake_prefix(text: str, *, aliases: tuple[str, ...] = DEFAULT_WAKE_ALIASES) -> tuple[bool, str]:
    normalized = normalize_for_wake(text)
    alias_map = {normalize_for_wake(alias): alias for alias in aliases}
    for alias in alias_map:
        if normalized == alias:
            return True, ""
        if normalized.startswith(f"{alias} "):
            return True, normalized[len(alias) :].strip()
    return False, text.strip()
