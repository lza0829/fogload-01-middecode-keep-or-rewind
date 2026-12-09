"""把结构数据收成中文摘要行；观测页只吃这些，不甩原始包。"""

from __future__ import annotations

from typing import Any, Iterable, List, Sequence

# 两档纪律对外统一的措辞，避免阶段表与还原页各说各话。
ARM_PHRASES = {
    "midcut_keep_prefix": "保留前缀",
    "midcut_rewind_full": "整段回卷",
}


def arm_phrase(arm: str | None) -> str:
    if not arm:
        return "未选定裁决"
    return ARM_PHRASES.get(arm, arm)


def lines_of(*parts: str) -> List[str]:
    return [p for p in parts if p]


def table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> dict:
    return {
        "headers": list(headers),
        "rows": [[("" if c is None else str(c)) for c in row] for row in rows],
    }


def view(title: str, summary: str, *, lines: List[str] | None = None, table_data: dict | None = None) -> dict:
    out = {"title": title, "summary": summary, "lines": lines or []}
    if table_data is not None:
        out["table"] = table_data
    return out
