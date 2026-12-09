"""阶段账：逐阶段落盘、样本当前指针、最近一次全量成功点。

中断注入或进程被真实掐断时，已经完整落盘的前缀阶段必须还能从磁盘读回来；
未落盘的阶段不得出现在任何对外视图里。所有写盘都用临时文件 + fsync + replace，
保证冷启后读到的是一份自洽的阶段账。
"""

from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from engine.paths import RUNS_DIR

STATE_RUNNING = "running"
STATE_COMPLETE = "complete"
STATE_CUT = "cut"


def runs_dir() -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    return RUNS_DIR


def _atomic_write(path: Path, obj: Dict[str, Any]) -> None:
    data = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(path.name + f".tmp-{os.getpid()}-{uuid.uuid4().hex[:6]}")
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - 半截/损坏账按不存在处理
        return None


def _drop_stale_tmp(directory: Path, min_age_s: float = 60.0) -> None:
    """清理上次中断留下的临时文件：它们都不是完整账，冷启直接丢弃。

    只删「明显过期」的临时文件——正在写的进程可能刚建好同名临时文件，
    读路径上误删会把正常抽取也带崩。
    """
    now = time.time()
    for p in directory.glob("*.stages.json.tmp-*"):
        try:
            if now - p.stat().st_mtime < min_age_s:
                continue
            p.unlink()
        except OSError:
            pass


def ledger_path(sample_id: str, run_id: str) -> Path:
    return runs_dir() / f"{sample_id}-{run_id}.stages.json"


def trace_path(sample_id: str, run_id: str) -> Path:
    return runs_dir() / f"{sample_id}-{run_id}.trace"


def current_path(sample_id: str) -> Path:
    return runs_dir() / f"{sample_id}-current.json"


def last_full_path(sample_id: str) -> Path:
    return runs_dir() / f"{sample_id}-lastfull.json"


def begin_run(sample_id: str, run_id: str, planned_stages: Optional[List[str]] = None) -> dict:
    now = time.time()
    ledger = {
        "sample_id": sample_id,
        "run_id": run_id,
        "state": STATE_RUNNING,
        "pid": os.getpid(),
        "started_at": now,
        "updated_at": now,
        "planned_stages": list(planned_stages or []),
        "stages": [],
        "payload": "",
        "keypoints": [],
        "interrupted_stage": None,
        "cut_reason": None,
    }
    _atomic_write(ledger_path(sample_id, run_id), ledger)
    # 指针先落盘：即使进程随后被掐断，冷启也能找到这次半截运行。
    _atomic_write(current_path(sample_id), {"run_id": run_id, "started_at": now})
    return ledger


def read_ledger(sample_id: str, run_id: str) -> Optional[dict]:
    return _read_json(ledger_path(sample_id, run_id))


def append_stage(sample_id: str, run_id: str, name: str, hex_str: str) -> dict:
    ledger = read_ledger(sample_id, run_id) or {
        "sample_id": sample_id,
        "run_id": run_id,
        "state": STATE_RUNNING,
        "pid": os.getpid(),
        "started_at": time.time(),
        "planned_stages": [],
        "stages": [],
        "payload": "",
        "keypoints": [],
        "interrupted_stage": None,
        "cut_reason": None,
    }
    stages: List[dict] = list(ledger.get("stages") or [])
    if any(s.get("name") == name for s in stages):
        return ledger
    stages.append(
        {
            "name": name,
            "status": "complete",
            "bytes": len(hex_str) // 2,
            "hex": hex_str,
            "at": round(time.time(), 4),
        }
    )
    ledger["stages"] = stages
    ledger["state"] = STATE_RUNNING
    ledger["updated_at"] = time.time()
    _atomic_write(ledger_path(sample_id, run_id), ledger)
    return ledger


def mark_cut(
    sample_id: str,
    run_id: str,
    interrupted_stage: Optional[str],
    reason: str = "injected",
) -> dict:
    ledger = read_ledger(sample_id, run_id) or {
        "sample_id": sample_id,
        "run_id": run_id,
        "state": STATE_RUNNING,
        "planned_stages": [],
        "stages": [],
        "payload": "",
        "keypoints": [],
    }
    ledger["state"] = STATE_CUT
    ledger["interrupted_stage"] = interrupted_stage
    ledger["cut_reason"] = reason
    ledger["updated_at"] = time.time()
    _atomic_write(ledger_path(sample_id, run_id), ledger)
    return ledger


def finish_run(sample_id: str, run_id: str, payload: str, keypoints: List[str]) -> dict:
    ledger = read_ledger(sample_id, run_id) or {
        "sample_id": sample_id,
        "run_id": run_id,
        "planned_stages": [],
        "stages": [],
    }
    ledger["state"] = STATE_COMPLETE
    ledger["payload"] = payload
    ledger["keypoints"] = list(keypoints)
    ledger["interrupted_stage"] = None
    ledger["cut_reason"] = None
    ledger["updated_at"] = time.time()
    _atomic_write(ledger_path(sample_id, run_id), ledger)
    _atomic_write(
        last_full_path(sample_id),
        {
            "sample_id": sample_id,
            "run_id": run_id,
            "finished_at": ledger["updated_at"],
            "planned_stages": list(ledger.get("planned_stages") or []),
            "stages": ledger.get("stages") or [],
            "payload": payload,
            "keypoints": list(keypoints),
        },
    )
    return ledger


def current_run_id(sample_id: str) -> Optional[str]:
    _drop_stale_tmp(runs_dir())
    ptr = _read_json(current_path(sample_id))
    if ptr and ptr.get("run_id"):
        rid = str(ptr["run_id"])
        if ledger_path(sample_id, rid).is_file():
            return rid
    # 指针丢失/损坏时按启动时间回退扫描，冷启仍能找到最后的半截账。
    best: Optional[dict] = None
    for p in runs_dir().glob(f"{sample_id}-*.stages.json"):
        led = _read_json(p)
        if not led or str(led.get("sample_id")) != sample_id:
            continue
        if best is None or float(led.get("started_at") or 0) > float(best.get("started_at") or 0):
            best = led
    return str(best.get("run_id")) if best else None


def read_current_ledger(sample_id: str) -> Optional[dict]:
    rid = current_run_id(sample_id)
    if not rid:
        return None
    return read_ledger(sample_id, rid)


def read_last_full(sample_id: str) -> Optional[dict]:
    led = _read_json(last_full_path(sample_id))
    if not led or str(led.get("sample_id")) != sample_id:
        return None
    return led


def _hex_preview(hex_str: str, limit: int = 32) -> str:
    preview = " ".join(hex_str[i : i + 2] for i in range(0, min(len(hex_str), limit), 2))
    if len(hex_str) > limit:
        preview += " …"
    return preview


def bundle_from_ledger(sample_id: str, ledger: dict) -> dict:
    """把磁盘阶段账还原成动态迹同一形状的 bundle，供各页面统一收口。"""
    stages = [s for s in (ledger.get("stages") or []) if str(s.get("hex") or "")]
    names = [str(s.get("name")) for s in stages]
    state = str(ledger.get("state") or STATE_RUNNING)
    rows = [[str(s.get("name")), _hex_preview(str(s.get("hex") or ""))] for s in stages]
    rid = str(ledger.get("run_id") or "")
    if state == STATE_COMPLETE:
        summary = f"运行 {rid} 已完整落盘，阶段 {len(stages)} 个。"
    else:
        summary = (
            f"运行 {rid} 在阶段 {ledger.get('interrupted_stage') or '未知'} 前被中断；"
            f"已完整落盘 {len(stages)} 个阶段。"
        )
    out = {
        "kind": "dynamic",
        "title": "动态调试迹",
        "summary": summary,
        "lines": [
            f"运行编号 {rid}",
            f"账本状态 {state}",
        ],
        "table": {"headers": ["阶段", "内存片十六进制摘录"], "rows": rows or [["（无）", "-"]]},
        "ok": state == STATE_COMPLETE and bool(ledger.get("payload")),
        "sample_id": sample_id,
        "run_id": rid,
        "trace_path": str(trace_path(sample_id, rid)),
        "payload": (ledger.get("payload") or "") if state == STATE_COMPLETE else "",
        "keypoints": list(ledger.get("keypoints") or []) if state == STATE_COMPLETE else [],
        "visible_keypoints": list(ledger.get("keypoints") or []) if state == STATE_COMPLETE else [],
        "events": [f"stage={s.get('name')} len={s.get('bytes')}" for s in stages],
        "elapsed_ms": 0.0,
        "state": state,
        "stages": names,
        "stage_rows": [
            {"name": str(s.get("name")), "hex": str(s.get("hex") or ""), "bytes": int(s.get("bytes") or 0)}
            for s in stages
        ],
        "planned_stages": list(ledger.get("planned_stages") or []),
        "interrupted_stage": ledger.get("interrupted_stage"),
        "cut_reason": ledger.get("cut_reason"),
    }
    return out
