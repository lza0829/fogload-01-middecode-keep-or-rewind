"""中断注入的辅助判定。

`FOGLOAD_FORCE_MIDCUT` 的取值可以是具体阶段名（跑到该阶段即停）、
`default`（样本自己算出的最靠后未完整点），或 `1/true/all`（同样取默认点）。
"""

from __future__ import annotations

import os
import signal
from typing import Optional


def forced_cut_stage(sample_id: str | None = None) -> Optional[str]:
    raw = (os.environ.get("FOGLOAD_FORCE_MIDCUT") or "").strip()
    if not raw:
        return None
    if raw.lower() in ("1", "true", "all", "midcut", "default"):
        if sample_id:
            from engine.catalog import default_cut_stage

            return default_cut_stage(sample_id)
        return None
    return raw


def sample_stop_stage() -> Optional[str]:
    """样本进程读到的中断阶段（由驱动侧下发）。"""
    return (os.environ.get("FOGLOAD_MIDCUT_STAGE") or "").strip() or None


def crash_after_stage(stage: str) -> None:
    """模拟真实断电：落盘已完成，进程当场消失而不是走正常收尾。"""
    os.kill(os.getpid(), signal.SIGKILL)
    raise SystemExit(97)  # pragma: no cover - 供无法 SIGKILL 的平台上硬停
