from __future__ import annotations

"""整段回卷档：同一份中断账，阶段表与还原页必须是「可见阶段为空、残文无」。

任何半截阶段片与「部分关键点已齐」的宣称都不许留下。
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

TARGET = "alpha"


def main() -> int:
    from engine.dial_store import write_dial, topic
    from engine.keypoint import compare_keypoints
    from engine.live import current_bundle
    from engine.memslice import slices_for
    from engine.payload_recover import recover
    from engine.policy_runtime import arm_module_ready, apply_to_bundle
    from engine.dynamic_trace import run_dynamic

    arm = "midcut_rewind_full"
    t = topic()
    if not arm_module_ready(arm):
        print("missing", arm)
        return 2
    write_dial(arm, (t.get("labels") or {}).get(arm))
    bundle = apply_to_bundle(run_dynamic(TARGET))
    print("applied", bundle.get("policy_ready"), bundle.get("active_arm"))

    prev = os.environ.get("FOGLOAD_FORCE_MIDCUT")
    os.environ["FOGLOAD_FORCE_MIDCUT"] = "default"
    try:
        run_dynamic(TARGET)
    finally:
        if prev is None:
            os.environ.pop("FOGLOAD_FORCE_MIDCUT", None)
        else:
            os.environ["FOGLOAD_FORCE_MIDCUT"] = prev

    cut = current_bundle(TARGET)
    rec = recover(TARGET, dynamic=cut)
    keys = compare_keypoints(TARGET, dynamic=cut)
    mem = slices_for(TARGET, dynamic=cut)

    visible = list(cut.get("visible_stages") or [])
    table_rows = (cut.get("table") or {}).get("rows") or []
    print("state", cut.get("state"), "visible", visible, "payload", repr(rec.get("got")))

    # 整段回卷：可见阶段为空，残文无，关键点不宣称任何部分命中。
    if cut.get("state") != "cut":
        return 3
    if visible:
        return 4
    if table_rows and any(r and r[0] not in ("（空）", "") for r in table_rows):
        return 5
    if rec.get("got") or rec.get("residual_present"):
        return 6
    if keys.get("got"):
        return 7
    if mem.get("slice_count"):
        return 8
    # 反面对照：同一份账在保留前缀档下必须非空，才说明两档真的相反。
    write_dial("midcut_keep_prefix", "保留前缀")
    peer = current_bundle(TARGET)
    if not (peer.get("visible_stages") or []):
        return 9
    write_dial(arm, (t.get("labels") or {}).get(arm))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
