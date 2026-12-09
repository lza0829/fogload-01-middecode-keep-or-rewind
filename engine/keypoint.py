"""关键点对读：动态出现的标志串是否覆盖期望集合。

中断运行只对可见集合里覆盖得到的关键点子集做裁决：
保留前缀时未覆盖的关键点如实列为「未覆盖」，整段回卷时一律「已回收」。
"""

from __future__ import annotations

from engine.catalog import get_sample, load_expected
from engine.live import current_bundle
from engine.present import arm_phrase, lines_of, table, view


def compare_keypoints(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    expected = load_expected(sample_id)
    want = [str(k) for k in expected.get("keypoints") or []]
    dyn = dynamic if dynamic is not None else current_bundle(sample_id)
    arm = dyn.get("active_arm")
    state = dyn.get("state") or ""
    partial = bool(dyn.get("partial"))
    got = [str(k) for k in (dyn.get("visible_keypoints") or dyn.get("keypoints") or [])]

    if state == "cut" and arm == "midcut_rewind_full":
        rows = [[k, "已回收"] for k in want]
        missing = []
        extra = []
        ok = False
        verdict = "已整段回卷"
        summary = (
            f"{meta['name']} 关键点对读：{verdict}；"
            f"本轮不留下任何「部分关键点已齐」的宣称，期望 {len(want)} 全部回收。"
        )
        lines = lines_of(
            f"裁决：{arm_phrase(arm)}",
            "可见关键点：（空）",
            "说明：半截阶段片与部分关键点宣称均不进可见集合。",
        )
    elif partial:
        covered = [k for k in want if k in got]
        uncovered = [k for k in want if k not in got]
        rows = [[k, "覆盖" if k in covered else "未覆盖"] for k in want]
        extra = [k for k in got if k not in want]
        for k in extra:
            rows.append([k, "多余"])
        missing = uncovered
        ok = False
        verdict = "仅前缀覆盖"
        summary = (
            f"{meta['name']} 关键点对读：{verdict}（{arm_phrase(arm)}）；"
            f"覆盖 {len(covered)}/{len(want)}，未覆盖 {len(uncovered)}。"
        )
        lines = lines_of(
            f"裁决：{arm_phrase(arm)}",
            f"覆盖：{'、'.join(covered) if covered else '无'}",
            f"未覆盖（前缀尚未到）：{'、'.join(uncovered) if uncovered else '无'}",
            "结论：只按前缀覆盖到的关键点子集成立，未完成阶段保持不可见。",
        )
    else:
        missing = [k for k in want if k not in got]
        extra = [k for k in got if k not in want]
        rows = [[k, "命中" if k in got else "缺失"] for k in want]
        for k in extra:
            rows.append([k, "多余"])
        ok = not missing
        verdict = "齐全" if ok else "有缺"
        summary = (
            f"{meta['name']} 关键点对读：期望 {len(want)}，命中 {len(want) - len(missing)}，"
            f"缺失 {len(missing)}，多余 {len(extra)}"
        )
        lines = lines_of(
            f"缺失：{'、'.join(missing) if missing else '无'}",
            f"多余：{'、'.join(extra) if extra else '无'}",
        )

    out = view(
        "关键点对读",
        summary,
        lines=lines,
        table_data=table(["关键点", "结果"], rows or [["（无）", "-"]]),
    )
    out.update(
        {
            "ok": ok,
            "sample_id": sample_id,
            "missing": missing,
            "got": got,
            "want": want,
            "policy_applied": bool(dyn.get("policy_applied")),
            "policy_ready": bool(dyn.get("policy_ready")),
            "active_arm": arm,
            "state": state,
            "partial": partial,
            "visible_stages": [str(s) for s in (dyn.get("visible_stages") or [])],
            "verdict": verdict,
        }
    )
    return out
