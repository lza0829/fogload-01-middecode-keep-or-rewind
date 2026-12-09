from __future__ import annotations

"""同一中断样本两档对调：把裁决拨到另一边，阶段表与还原页的可见集合必须跟着对调。

保留前缀：可见阶段非空、残文有；整段回卷：可见阶段为空、残文无。
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

TARGET = "alpha"


def _view(arm: str) -> dict:
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic
    from engine.keypoint import compare_keypoints
    from engine.live import current_bundle
    from engine.memslice import slices_for
    from engine.payload_recover import recover

    t = topic()
    write_dial(arm, (t.get("labels") or {}).get(arm))
    bundle = current_bundle(TARGET)
    rec = recover(TARGET, dynamic=bundle)
    keys = compare_keypoints(TARGET, dynamic=bundle)
    mem = slices_for(TARGET, dynamic=bundle)
    return {
        "arm": arm,
        "state": bundle.get("state"),
        "stages": list(bundle.get("visible_stages") or []),
        "table": [r[0] for r in (bundle.get("table") or {}).get("rows") or [] if r and r[0] != "（空）"],
        "residual": bool(rec.get("got")),
        "payload": rec.get("got"),
        "rec_visible": list(rec.get("visible_stages") or []),
        "keys": list(keys.get("got") or []),
        "slices": mem.get("slice_count"),
    }


def main() -> int:
    from engine.catalog import default_cut_stage
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic

    t = topic()
    cut_stage = default_cut_stage(TARGET)

    def inject() -> None:
        prev = os.environ.get("FOGLOAD_FORCE_MIDCUT")
        os.environ["FOGLOAD_FORCE_MIDCUT"] = cut_stage
        try:
            run_dynamic(TARGET)
        finally:
            if prev is None:
                os.environ.pop("FOGLOAD_FORCE_MIDCUT", None)
            else:
                os.environ["FOGLOAD_FORCE_MIDCUT"] = prev

    # 第一档：保留前缀，打同一个中断。
    write_dial("midcut_keep_prefix", (t.get("labels") or {}).get("midcut_keep_prefix"))
    run_dynamic(TARGET)
    inject()
    keep = _view("midcut_keep_prefix")

    # 拨到另一边后，再打同一个中断：可见集合必须跟着对调。
    back_injected = None
    write_dial("midcut_rewind_full", (t.get("labels") or {}).get("midcut_rewind_full"))
    inject()
    back = _view("midcut_rewind_full")
    back_injected = back

    # 拨回第一档并再打一次，确认对调可逆。
    write_dial("midcut_keep_prefix", (t.get("labels") or {}).get("midcut_keep_prefix"))
    inject()
    keep2 = _view("midcut_keep_prefix")
    print("keep ", keep)
    print("back ", back)
    print("keep2", keep2)

    # 同一份中断账：可见集合与残文有无必须两档相反。
    if not keep["stages"] or keep["table"] != keep["stages"] or not keep["residual"]:
        return 2
    if back["stages"] or back["table"] or back["residual"] or back["keys"] or back["payload"]:
        return 3
    # 拨回另一档后必须对调回原样，可见集合跟着裁决走。
    if keep2 != keep:
        return 4
    # 两档收口都基于同一类中断，中断点不变。
    if keep["state"] != "cut" or back_injected["state"] != "cut":
        return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
