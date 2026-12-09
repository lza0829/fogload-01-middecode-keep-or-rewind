from __future__ import annotations

"""抽取合取（baseline）：完整抽取往返要能跑通，且裁决面就绪。

再在同一进程里补一次中断注入，确认半截样本收口也能与完整样本同批跑完。
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic
    from engine.live import current_bundle
    from harness.suite import run_suite

    t = topic()
    write_dial("midcut_keep_prefix", (t.get("labels") or {}).get("midcut_keep_prefix"))

    out = run_suite(["alpha", "beta"])
    print("suite", out.get("ok"), out.get("policy_reason"))
    if not out.get("ok"):
        return 2

    # 合取同次还要：半截样本与完整样本一起跑完。
    prev = os.environ.get("FOGLOAD_FORCE_MIDCUT")
    os.environ["FOGLOAD_FORCE_MIDCUT"] = "default"
    try:
        run_dynamic("alpha")
    finally:
        if prev is None:
            os.environ.pop("FOGLOAD_FORCE_MIDCUT", None)
        else:
            os.environ["FOGLOAD_FORCE_MIDCUT"] = prev
    cut = current_bundle("alpha")
    mixed = run_suite(["alpha", "beta"])
    print("mixed", mixed.get("ok"), "seal_ms", mixed.get("seal_ms"), "alpha_state", cut.get("state"))
    if cut.get("state") != "cut":
        return 3
    if not mixed.get("ok"):
        return 4
    if float(mixed.get("seal_ms") or 0) > float(mixed.get("recovery_budget_ms") or 0):
        return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
