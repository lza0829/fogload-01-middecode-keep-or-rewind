"""荷载还原：从当前动态阶段账拼出正文（或中断残文），并与期望对读。

未完成阶段在账本里根本不存在；中断运行按裁决收口后，
可见残文与可见关键点在此与关键点对读页共用同一套集合。
"""

from __future__ import annotations

from engine.catalog import get_sample, load_expected
from engine.live import current_bundle
from engine.present import arm_phrase, lines_of, table, view


def recover(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    expected = load_expected(sample_id)
    dyn = dynamic if dynamic is not None else current_bundle(sample_id)
    got = (dyn.get("payload") or "").strip()
    want = (expected.get("payload_text") or "").strip()
    match = bool(got) and got == want
    arm = dyn.get("active_arm")
    state = dyn.get("state") or ""
    partial = bool(dyn.get("partial"))
    coverage = int(dyn.get("coverage") or 0)
    visible_stages = [str(s) for s in (dyn.get("visible_stages") or [])]
    visible_keys = [str(k) for k in (dyn.get("visible_keypoints") or [])]

    if state == "cut" and arm == "midcut_rewind_full":
        verdict = "已整段回卷"
        summary = f"{meta['name']} 荷载还原：{verdict}；本样本本轮不呈现残文与任何部分关键点。"
    elif state == "cut" and partial:
        verdict = "仅前缀覆盖"
        summary = (
            f"{meta['name']} 荷载还原：{verdict}（{arm_phrase(arm)}）；"
            f"残文长度 {len(got)}，覆盖 {coverage}/{len(want)} 字节。"
        )
    elif match:
        verdict = "一致"
        summary = f"{meta['name']} 荷载还原{verdict}；得到长度 {len(got)}，期望长度 {len(want)}"
    else:
        verdict = "不一致"
        summary = f"{meta['name']} 荷载还原{verdict}；得到长度 {len(got)}，期望长度 {len(want)}"

    rows = [
        ["样本", meta["name"]],
        ["是否一致", "是" if match else "否"],
        ["收口结论", verdict],
        ["可见阶段", "、".join(visible_stages) if visible_stages else "（空）"],
        ["可见残文", f"{len(got)} 字节"],
        ["可见关键点", "、".join(visible_keys) if visible_keys else "（空）"],
    ]
    out = view(
        "荷载还原",
        summary,
        lines=lines_of(
            f"裁决：{arm_phrase(arm)}",
            f"可见阶段：{'、'.join(visible_stages) if visible_stages else '（空）'}",
            f"还原正文：{got or '（空）'}",
            f"期望正文：{want or '（空）'}",
            "来源：当前样本阶段账（中断运行按裁决收口）",
        ),
        table_data=table(["项", "内容"], rows),
    )
    out.update(
        {
            "ok": match,
            "sample_id": sample_id,
            "got": got,
            "want": want,
            "dynamic": dyn,
            "policy_applied": bool(dyn.get("policy_applied")),
            "policy_ready": bool(dyn.get("policy_ready")),
            "active_arm": arm,
            "visible_stages": visible_stages,
            "visible_keypoints": visible_keys,
            "residual_present": bool(got),
            "partial": partial,
            "coverage": coverage,
            "state": state,
            "verdict": verdict,
        }
    )
    return out
