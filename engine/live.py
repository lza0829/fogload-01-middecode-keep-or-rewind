"""当前运行权威：所有页面都从同一份磁盘阶段账取数。

- 有账：按账本还原，不再重跑样本，冷启前后可见集合一致。
- 账停在 running 且进程已不在：说明抽取被掐断，按中断收口（不补跑）。
- 无账：如实跑一次。
"""

from __future__ import annotations

import os
from typing import Optional

from engine import ledger
from engine.dynamic_trace import run_dynamic
from engine.policy_runtime import apply_to_bundle

# 半截收口预算：从发现中断账到页面可读，必须压在这个毫秒数内。
RECOVERY_BUDGET_MS = 2000.0


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def seal_if_abandoned(sample_id: str, led: dict) -> dict:
    """running 且原进程已消失的半截账，冷启时落成 cut；不补跑后续阶段。"""
    if str(led.get("state")) != ledger.STATE_RUNNING:
        return led
    pid = int(led.get("pid") or 0)
    if pid != os.getpid() and _pid_alive(pid):
        return led
    stages = led.get("stages") or []
    last = str(stages[-1].get("name")) if stages else None
    return ledger.mark_cut(sample_id, str(led.get("run_id")), last, "kill")


def current_bundle(sample_id: str) -> dict:
    led = ledger.read_current_ledger(sample_id)
    if led is not None:
        sealed = seal_if_abandoned(sample_id, led)
        return apply_to_bundle(ledger.bundle_from_ledger(sample_id, sealed))
    return apply_to_bundle(run_dynamic(sample_id))


def ledger_bundle(sample_id: str) -> Optional[dict]:
    led = ledger.read_current_ledger(sample_id)
    if led is None:
        return None
    sealed = seal_if_abandoned(sample_id, led)
    return apply_to_bundle(ledger.bundle_from_ledger(sample_id, sealed))


def force_new_bundle(sample_id: str) -> dict:
    return apply_to_bundle(run_dynamic(sample_id))
