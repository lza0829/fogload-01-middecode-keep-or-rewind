"""内存切片：按阶段账出示可见阶段的内存片，不重跑样本。"""

from __future__ import annotations

from engine.catalog import get_sample
from engine.live import current_bundle
from engine.present import arm_phrase, lines_of, table, view


def slices_for(sample_id: str, dynamic: dict | None = None) -> dict:
    meta = get_sample(sample_id)
    dyn = dynamic if dynamic is not None else current_bundle(sample_id)
    rows = []
    for r in dyn.get("stage_rows") or []:
        hx = str(r.get("hex") or "")
        preview = " ".join(hx[i : i + 2] for i in range(0, min(len(hx), 32), 2))
        if len(hx) > 32:
            preview += " …"
        rows.append([str(r.get("name")), str(r.get("bytes") or len(hx) // 2), preview])

    summary = f"{meta['name']} 共整理 {len(rows)} 片内存摘录"
    out = view(
        "内存切片",
        summary,
        lines=lines_of(
            f"裁决：{arm_phrase(dyn.get('active_arm'))}",
            "切片来自当前阶段账，按可见阶段顺序排列。",
            f"运行编号 {dyn.get('run_id') or '-'}",
        ),
        table_data=table(["阶段", "字节数", "十六进制摘录"], rows or [["（无）", "0", "-"]]),
    )
    out["sample_id"] = sample_id
    out["slice_count"] = len(rows)
    out["active_arm"] = dyn.get("active_arm")
    out["state"] = dyn.get("state")
    out["visible_stages"] = [str(s) for s in (dyn.get("visible_stages") or [])]
    return out
