"""多目标合取套件。

合取同次跑两件事：
- 没有中断的样本做一次完整抽取往返（动态迹 / 荷载还原 / 关键点全链）；
- 已有半截账的样本只做收口，不补跑、不清账，收口耗时必须进恢复预算。
"""

from __future__ import annotations

import time
from typing import List

from engine import ledger
from engine.catalog import SAMPLES
from engine.dial_store import read_dial
from engine.dynamic_trace import run_dynamic
from engine.keypoint import compare_keypoints
from engine.live import RECOVERY_BUDGET_MS, seal_if_abandoned
from engine.payload_recover import recover
from engine.policy_runtime import apply_to_bundle, surface_ready
from engine.present import arm_phrase, lines_of, table, view
from engine.static_scan import scan_sample


def _sample_dynamic(sample_id: str) -> tuple[dict, bool, float]:
    """返回 (动态 bundle, 是否半截收口, 收口耗时 ms)。"""
    led = ledger.read_current_ledger(sample_id)
    if led is not None:
        t0 = time.perf_counter()
        led = seal_if_abandoned(sample_id, led)
        dyn = apply_to_bundle(ledger.bundle_from_ledger(sample_id, led))
        seal_ms = round((time.perf_counter() - t0) * 1000, 3)
        return dyn, str(led.get("state")) == ledger.STATE_CUT, seal_ms
    t0 = time.perf_counter()
    dyn = apply_to_bundle(run_dynamic(sample_id))
    seal_ms = round((time.perf_counter() - t0) * 1000, 3)
    return dyn, False, seal_ms


def run_suite(sample_ids: List[str] | None = None) -> dict:
    ids = sample_ids or [s["id"] for s in SAMPLES]
    rows = []
    all_ok = True
    details = []
    max_seal_ms = 0.0

    for sid in ids:
        static = scan_sample(sid)
        dyn, cut, seal_ms = _sample_dynamic(sid)
        max_seal_ms = max(max_seal_ms, seal_ms)
        rec = apply_to_bundle(recover(sid, dynamic=dyn))
        keys = apply_to_bundle(compare_keypoints(sid, dynamic=dyn))
        static_ok = bool(static.get("static_failed"))  # 失败才算这项过
        if cut:
            # 半截样本：不补跑，只要求按裁决收口成功且耗时进预算。
            sealed = bool(dyn.get("policy_ready")) and bool(dyn.get("policy_applied"))
            within = seal_ms <= RECOVERY_BUDGET_MS
            sample_ok = static_ok and sealed and within
            dyn_cell = "半截收口"
        else:
            sample_ok = (
                static_ok
                and bool(dyn.get("ok"))
                and bool(rec.get("ok"))
                and bool(keys.get("ok"))
                and bool(rec.get("policy_ready"))
            )
            dyn_cell = "过" if dyn.get("ok") else "否"
        all_ok = all_ok and sample_ok
        rows.append(
            [
                sid,
                "过" if static_ok else "否",
                dyn_cell,
                "收口" if cut else ("过" if rec.get("ok") else "否"),
                "前缀子集" if cut else ("过" if keys.get("ok") else "否"),
                "收口过" if (cut and sample_ok) else ("过" if sample_ok else "否"),
            ]
        )
        if cut:
            details.append(
                f"{sid}：半截收口={dyn.get('state')}；"
                f"可见阶段={'、'.join(dyn.get('visible_stages') or []) or '（空）'}；"
                f"残文{'有' if dyn.get('residual_present') else '无'}；"
                f"耗时 {seal_ms} ms / 预算 {RECOVERY_BUDGET_MS} ms"
            )
        else:
            details.append(
                f"{sid}：静态失败面={'是' if static_ok else '否'}；"
                f"动态={'成功' if dyn.get('ok') else '失败'}；"
                f"还原={'齐' if rec.get('ok') else '不齐'}；关键点={'齐' if keys.get('ok') else '缺'}"
            )

    report_lines = [
        "抽取合取报告",
        f"总评：{'通过' if all_ok else '未通过'}",
        *details,
    ]
    out = view(
        "抽取合取",
        f"覆盖 {len(ids)} 份样本，总评{'通过' if all_ok else '未通过'}",
        lines=lines_of(*report_lines),
        table_data=table(
            ["样本", "静态必失败", "动态调试迹", "荷载还原", "关键点", "样本总评"], rows
        ),
    )
    ready, reason = surface_ready()
    all_ok = all_ok and ready
    report_lines.append(
        f"裁决面：{'就绪' if ready else '未就绪'}（{reason}；当前 {arm_phrase(read_dial().get('arm'))}）"
    )
    out.update(
        {
            "ok": all_ok,
            "report": "\n".join(report_lines),
            "sample_ids": ids,
            "policy_ready": ready,
            "policy_reason": reason,
            "recovery_budget_ms": RECOVERY_BUDGET_MS,
            "seal_ms": round(max_seal_ms, 3),
        }
    )
    return out
