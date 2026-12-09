from __future__ import annotations

"""保留前缀档：同一份中断账，阶段表与还原页必须是「前缀非空、残文有不可见之外」。

可见集合 = 中断前已完整落盘的前缀阶段；残文只覆盖前缀覆盖得到的关键点子集。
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

    arm = "midcut_keep_prefix"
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
        # beta 前缀能覆盖到分段关键点中的一段：正好检验「只对得上前缀子集」。
        run_dynamic("beta")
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
    table_stages = [r[0] for r in (cut.get("table") or {}).get("rows") or [] if r and r[0] and r[0] != "（空）"]
    print("state", cut.get("state"), "visible", visible)
    print("recover", repr(rec.get("got")), "coverage", rec.get("coverage"), "keys", keys.get("got"))
    print("mem_rows", mem.get("slice_count"))

    # 只保留前缀：可见阶段非空，且恰为账本里已完整落盘的前缀。
    if cut.get("state") != "cut" or not visible:
        return 3
    if table_stages != visible:
        return 4
    # 残文只对得上前缀覆盖的关键点子集；未覆盖的一律不可见。
    covered = rec.get("visible_keypoints") or []
    if set(covered) - set(keys.get("got") or []):
        return 5
    if rec.get("partial") is not True or not rec.get("residual_present"):
        return 6
    if mem.get("slice_count") != len(visible):
        return 7

    # 分段样本：前缀确实覆盖到第一段，第二段必须保持未覆盖。
    bcut = current_bundle("beta")
    brec = recover("beta", dynamic=bcut)
    bkeys = compare_keypoints("beta", dynamic=bcut)
    bvisible = list(bcut.get("visible_stages") or [])
    print("beta visible", bvisible, "residual", repr(brec.get("got")), "covered", bkeys.get("got"))
    if not bvisible:
        return 8
    if not bkeys.get("got"):
        return 9
    if set(bkeys.get("got")) & set(bkeys.get("missing") or []):
        return 10
    if bkeys.get("ok"):
        return 11
    if brec.get("got") and brec.get("got") not in (brec.get("want") or ""):
        return 12
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
