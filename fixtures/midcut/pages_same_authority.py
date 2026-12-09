from __future__ import annotations

"""阶段表与还原页必须同权：同一份裁决、同一份账本、同一套可见集合。

中断样本上，还原页与关键点对读也共用这份可见集合，不许各页面各说各话。
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    from engine.catalog import list_samples_view
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic
    from engine.keypoint import compare_keypoints
    from engine.live import current_bundle
    from engine.payload_recover import recover
    from engine.policy_runtime import surface_ready

    t = topic()
    arm = "midcut_keep_prefix"
    write_dial(arm, (t.get("labels") or {}).get(arm))
    run_dynamic("alpha")
    prev = os.environ.get("FOGLOAD_FORCE_MIDCUT")
    os.environ["FOGLOAD_FORCE_MIDCUT"] = "default"
    try:
        run_dynamic("alpha")
    finally:
        if prev is None:
            os.environ.pop("FOGLOAD_FORCE_MIDCUT", None)
        else:
            os.environ["FOGLOAD_FORCE_MIDCUT"] = prev

    ready, reason = surface_ready()
    dyn = current_bundle("alpha")
    rec = recover("alpha", dynamic=dyn)
    keys = compare_keypoints("alpha", dynamic=dyn)
    cat = list_samples_view()
    print("ready", ready, reason)
    print("dyn", dyn.get("visible_stages"), "rec", rec.get("visible_stages"), "keys", keys.get("visible_stages"))
    if not ready:
        return 2
    if not (dyn.get("policy_applied") and rec.get("policy_applied") and keys.get("policy_applied")):
        return 3
    # 同一份裁决记录，不许阶段表与还原页各用一套。
    if rec.get("active_arm") != arm or keys.get("active_arm") != arm or dyn.get("active_arm") != arm:
        return 4
    # 同一套可见集合。
    if list(dyn.get("visible_stages") or []) != list(rec.get("visible_stages") or []):
        return 5
    if list(dyn.get("visible_stages") or []) != list(keys.get("visible_stages") or []):
        return 6
    if list(rec.get("visible_keypoints") or []) != list(keys.get("got") or []):
        return 7
    if not cat.get("lines"):
        return 8
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
