"""按裁决把阶段账收口成对外可见集合。

两条纪律都必须从「磁盘上已完整落盘的前缀」出发：
- 保留前缀：可见阶段 = 前缀阶段，残文 = 前缀能覆盖的那一段，关键点只对得上覆盖子集。
- 整段回卷：可见阶段 = 空，残文 = 无，任何「部分已齐」的宣称都不许留下。
未完成阶段在两条纪律下都不可见。

同一份中断账，两档必须「相反」：可见阶段非空 / 为空，残文有 / 无。
"""

from __future__ import annotations

from typing import Any, Dict, List

from engine.catalog import load_expected, stage_text_plan
from engine.stage_text import prefix_coverage, reconstruct

STATE_CUT = "cut"
ARM_KEEP = "midcut_keep_prefix"
ARM_REWIND = "midcut_rewind_full"


def _expected_payload(sample_id: str) -> str:
    return (load_expected(sample_id).get("payload_text") or "")


def _expected_keypoints(sample_id: str) -> List[str]:
    return [str(k) for k in (load_expected(sample_id).get("keypoints") or [])]


def _visible_table(rows: List[dict]) -> dict:
    if not rows:
        return {"headers": ["阶段", "内存片十六进制摘录"], "rows": [["（空）", "-"]]}
    out_rows = []
    for r in rows:
        hx = str(r.get("hex") or "")
        preview = " ".join(hx[i : i + 2] for i in range(0, min(len(hx), 48), 2))
        if len(hx) > 48:
            preview += " …"
        out_rows.append([str(r.get("name")), preview])
    return {"headers": ["阶段", "内存片十六进制摘录"], "rows": out_rows}


def resolve(bundle: Dict[str, Any], arm: str) -> Dict[str, Any]:
    out = dict(bundle)
    sample_id = str(bundle.get("sample_id") or "")
    state = str(bundle.get("state") or "")

    if state != STATE_CUT:
        # 完整落盘的运行，两档都原样通过；可见集合就是已落盘集合。
        out["visible_stages"] = [str(s) for s in (bundle.get("stages") or [])]
        out["payload"] = str(bundle.get("payload") or "")
        out["visible_keypoints"] = list(bundle.get("visible_keypoints") or [])
        out["residual_present"] = bool(out["payload"].strip())
        out["partial"] = False
        out["coverage"] = len(out["payload"])
        out["covered_keypoints"] = list(out["visible_keypoints"])
        out["uncovered_keypoints"] = []
        out["active_arm"] = arm
        out["policy_applied"] = True
        return out

    prefix_names = [str(s) for s in (bundle.get("stages") or [])]
    stage_hexes = {
        str(r.get("name")): str(r.get("hex") or "") for r in (bundle.get("stage_rows") or [])
    }
    plan = stage_text_plan(sample_id)
    coverage = prefix_coverage(prefix_names, plan)
    want = _expected_payload(sample_id)
    expected_keys = _expected_keypoints(sample_id)

    if arm == ARM_KEEP:
        residual = reconstruct(stage_hexes, prefix_names, plan)
        residual = residual[:coverage]
        covered_keys = [
            k for k in expected_keys if 0 <= want.find(k) and want.find(k) + len(k) <= coverage and k in residual
        ]
        uncovered_keys = [k for k in expected_keys if k not in covered_keys]
        out["visible_stages"] = prefix_names
        out["stage_rows"] = [
            r for r in (bundle.get("stage_rows") or []) if str(r.get("name")) in prefix_names
        ]
        out["table"] = _visible_table(out["stage_rows"])
        out["events"] = [
            e for e in (bundle.get("events") or [])
            if any(str(r.get("name")) in e for r in out["stage_rows"])
        ]
        out["payload"] = residual
        out["visible_keypoints"] = covered_keys
        out["keypoints"] = covered_keys
        out["residual_present"] = bool(residual)
        out["partial"] = True
        out["coverage"] = coverage
        out["covered_keypoints"] = covered_keys
        out["uncovered_keypoints"] = uncovered_keys
        out["ok"] = False
        out["policy_applied"] = True
        out["active_arm"] = arm
        out["summary"] = (
            f"保留前缀：可见阶段 {len(prefix_names)} 个，"
            f"残文覆盖 {coverage} 字节；未完成阶段不可见。"
        )
        out["lines"] = [
            f"运行编号 {bundle.get('run_id') or '-'}",
            f"可见阶段：{'、'.join(prefix_names) if prefix_names else '（空）'}",
            "未完成阶段不进入可见集合。",
        ]
        out["policy_note"] = "中断运行按保留前缀收口：只出示中断前已完整落盘的前缀阶段。"
        return out

    # 整段回卷：从最近一次全量成功抽取点整段作废本样本。
    out["visible_stages"] = []
    out["stage_rows"] = []
    out["table"] = _visible_table([])
    out["events"] = []
    out["payload"] = ""
    out["visible_keypoints"] = []
    out["keypoints"] = []
    out["residual_present"] = False
    out["partial"] = False
    out["coverage"] = 0
    out["covered_keypoints"] = []
    out["uncovered_keypoints"] = list(expected_keys)
    out["ok"] = False
    out["policy_applied"] = True
    out["active_arm"] = arm
    out["rewound"] = True
    out["summary"] = "整段回卷：本样本半截阶段片与残文均不出示，出现集合为空。"
    out["lines"] = [
        f"运行编号 {bundle.get('run_id') or '-'}",
        "可见阶段：（空）",
        "半截阶段片与任何「部分关键点已齐」的宣称一律不留。",
    ]
    out["policy_note"] = "中断运行已整段回卷：半截阶段片与部分关键点宣称均不进可见集合。"
    return out
