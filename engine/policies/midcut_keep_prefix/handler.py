"""保留前缀：中断运行只出示中断前已完整落盘的前缀阶段。"""

from __future__ import annotations

from typing import Any

from engine.midcut_resolve import resolve

ARM = "midcut_keep_prefix"


def apply(bundle: dict[str, Any]) -> dict[str, Any]:
    out = resolve(bundle, ARM)
    out["active_arm"] = ARM
    out.setdefault("policy_note", "中断运行按保留前缀收口。")
    return out
