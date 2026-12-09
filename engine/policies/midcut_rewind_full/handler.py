"""整段回卷：中断运行从最近一次全量成功抽取点整段作废本样本。"""

from __future__ import annotations

from typing import Any

from engine.midcut_resolve import resolve

ARM = "midcut_rewind_full"


def apply(bundle: dict[str, Any]) -> dict[str, Any]:
    out = resolve(bundle, ARM)
    if bundle.get("state") == "cut":
        sample_id = str(bundle.get("sample_id") or "")
        from engine.ledger import read_last_full

        base = read_last_full(sample_id)
        out["rewound"] = True
        out["last_full_run"] = (base or {}).get("run_id")
        out["last_full_at"] = (base or {}).get("finished_at")
        out["policy_note"] = (
            "中断运行已整段回卷"
            + (f"；基线取 {out['last_full_run']} 的全量成功抽取点。" if out.get("last_full_run") else "；无历史全量成功点，本样本本轮无可出示内容。")
        )
    out["active_arm"] = ARM
    return out
