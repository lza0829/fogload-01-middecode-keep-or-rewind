"""动态调试迹：拉起样本并流式收集解码阶段事件（可挂 GDB 摘要）。

阶段一到齐（EVENT + HEX）就立刻单独落盘，因此即使本进程随后被外部掐断，
已完整落盘的前缀阶段也留在磁盘上；未落盘的阶段不进入任何对外视图。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from typing import List, Optional

from engine import ledger
from engine.catalog import binary_path, get_sample, planned_stages
from engine.midcut import forced_cut_stage
from engine.present import lines_of, table, view

POLL_S = 0.005
MAX_WAIT_S = 12.0


def _stall_after(stage: str) -> None:
    """测试用的慢速窗口：让外部进程有机会在一个阶段之后、下一阶段之前掐断。"""
    want = (os.environ.get("FOGLOAD_STALL_STAGE") or "").strip()
    if not want or want != stage:
        return
    try:
        time.sleep(float(os.environ.get("FOGLOAD_STALL_S") or 0.5))
    except ValueError:
        time.sleep(0.5)


def _try_gdb_summary(binary: Path) -> List[str]:
    gdb = shutil.which("gdb")
    if not gdb:
        return ["本机未找到 gdb，本轮仅用运行时转储迹。"]
    try:
        proc = subprocess.run(
            [gdb, "-batch", "-ex", "file " + str(binary), "-ex", "info functions decode"],
            capture_output=True,
            text=True,
            timeout=8,
        )
        snippet = (proc.stdout or proc.stderr or "").strip().splitlines()[:6]
        return ["gdb 符号摘要："] + (snippet or ["（无额外输出）"])
    except Exception as exc:  # noqa: BLE001
        return [f"gdb 试探未完成：{exc}"]


class _TraceIngest:
    """增量解析 trace：只认 EVENT 之后紧跟的第一条 HEX 为阶段完整落盘。"""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.offset = 0
        self.pending: Optional[str] = None
        self.payload = ""
        self.keypoints: List[str] = []

    def poll(self) -> List[dict]:
        """返回本轮新落盘的完整阶段。"""
        done: List[dict] = []
        try:
            size = self.path.stat().st_size
        except FileNotFoundError:
            return done
        if size <= self.offset:
            return done
        with open(self.path, "rb") as fh:
            fh.seek(self.offset)
            chunk = fh.read(size - self.offset)
        text = chunk.decode("utf-8", errors="replace")
        lines = text.split("\n")
        tail = lines.pop()  # 末尾半行留给下一轮
        self.offset += len(chunk) - len(tail.encode("utf-8"))
        for line in lines:
            if line.startswith("EVENT "):
                parts = dict(p.split("=", 1) for p in line[6:].split() if "=" in p)
                self.pending = parts.get("stage") or "-"
            elif line.startswith("HEX "):
                hx = line[4:].strip()
                if self.pending and hx:
                    done.append({"name": self.pending, "hex": hx})
                    self.pending = None
            elif line.startswith("PAYLOAD "):
                self.payload = line[8:]
            elif line.startswith("KEYPOINT "):
                self.keypoints.append(line[9:])
        return done


def _run_streaming(
    sample_id: str, run_id: str, binary: Path, env: dict, cut_at: Optional[str]
) -> dict:
    trace_file = ledger.trace_path(sample_id, run_id)
    if trace_file.exists():
        trace_file.unlink()
    ledger.begin_run(sample_id, run_id, planned_stages(sample_id))

    ingest = _TraceIngest(trace_file)
    started = time.time()
    rendered: List[dict] = []
    interrupted: Optional[str] = None
    stdout = ""
    stderr = ""
    proc = subprocess.Popen(
        [str(binary)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    deadline = started + MAX_WAIT_S
    try:
        while True:
            batch = ingest.poll()
            for st in batch:
                # 中断点之后的阶段一律不落盘：批次里排在注入点后面的直接丢弃。
                if cut_at and interrupted:
                    break
                ledger.append_stage(sample_id, run_id, st["name"], st["hex"])
                rendered.append(st)
                if cut_at and st["name"] == cut_at:
                    interrupted = st["name"]
                _stall_after(st["name"])
            if interrupted:
                break
            if proc.poll() is not None:
                for st in ingest.poll():
                    if interrupted:
                        break
                    ledger.append_stage(sample_id, run_id, st["name"], st["hex"])
                    rendered.append(st)
                    if cut_at and st["name"] == cut_at:
                        interrupted = st["name"]
                break
            if time.time() > deadline:
                proc.kill()
                break
            time.sleep(POLL_S)
    finally:
        if interrupted:
            try:
                proc.kill()
            except Exception:  # noqa: BLE001
                pass
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except Exception:  # noqa: BLE001
            pass
    elapsed_ms = round((time.time() - started) * 1000, 2)

    # 进程收尾后把 trace 末尾（可能没换行）再吃干净。
    # 中断点一旦落盘，之后出现的阶段属于未完成阶段，一律不落盘。
    tail = ingest.poll()
    if tail and interrupted is None:
        for st in tail:
            ledger.append_stage(sample_id, run_id, st["name"], st["hex"])
            if not any(r["name"] == st["name"] for r in rendered):
                rendered.append(st)
            if cut_at and st["name"] == cut_at:
                interrupted = st["name"]
                break

    if interrupted:
        ledger.mark_cut(sample_id, run_id, interrupted, "injected")
        return {
            "run_id": run_id,
            "trace_file": trace_file,
            "ingested": rendered,
            "elapsed_ms": elapsed_ms,
            "returncode": proc.returncode,
            "stdout": stdout or "",
            "stderr": stderr or "",
            "state": "cut",
        }

    complete = proc.returncode == 0 and bool(ingest.payload)
    if complete:
        ledger.finish_run(sample_id, run_id, ingest.payload, list(ingest.keypoints))
        state = "complete"
    else:
        last = rendered[-1]["name"] if rendered else None
        ledger.mark_cut(sample_id, run_id, last, "natural")
        state = "cut"
    return {
        "run_id": run_id,
        "trace_file": trace_file,
        "ingested": rendered,
        "elapsed_ms": elapsed_ms,
        "returncode": proc.returncode,
        "stdout": stdout or "",
        "stderr": stderr or "",
        "payload": ingest.payload if complete else "",
        "keypoints": list(ingest.keypoints) if complete else [],
        "state": state,
    }


def run_dynamic(sample_id: str) -> dict:
    meta = get_sample(sample_id)
    binary = binary_path(sample_id)
    if not binary.is_file():
        return view("动态调试迹", f"{meta['name']} 二进制缺失。", lines=["请先编译样本"])

    run_id = uuid.uuid4().hex[:10]
    env = os.environ.copy()
    env["FOGLOAD_DUMP"] = "1"
    env["FOGLOAD_TRACE"] = str(ledger.trace_path(sample_id, run_id))
    cut_at = forced_cut_stage(sample_id)
    if cut_at:
        # 新版样本会按这个阶段名主动停手；旧版样本则由引擎在阶段落盘后掐断。
        env["FOGLOAD_MIDCUT_STAGE"] = cut_at
    else:
        env.pop("FOGLOAD_MIDCUT_STAGE", None)

    res = _run_streaming(sample_id, run_id, binary, env, cut_at)
    if cut_at or res.get("state") != "complete":
        led = ledger.read_ledger(sample_id, run_id) or {}
        return ledger.bundle_from_ledger(sample_id, led)

    stages = res["ingested"]
    payload = res.get("payload") or ""
    keypoints = list(res.get("keypoints") or [])
    gdb_lines = _try_gdb_summary(binary)
    summary = (
        f"{meta['name']} 动态跑完，退出码 {res['returncode']}，耗时 {res['elapsed_ms']} ms；"
        f"已完整落盘阶段 {len(stages)} 个；荷载{'已出现' if payload else '未出现'}"
    )
    out = view(
        "动态调试迹",
        summary,
        lines=lines_of(
            f"运行编号 {run_id}",
            f"标准输出：{(res.get('stdout') or '').strip() or '（空）'}",
            *gdb_lines,
        ),
        table_data=table(
            ["阶段", "内存片十六进制摘录"],
            [
                [st["name"], (st["hex"][:48] + "…") if len(st["hex"]) > 48 else st["hex"]]
                for st in stages
            ]
            or [["（无）", "-"]],
        ),
    )
    out.update(
        {
            "ok": True,
            "sample_id": sample_id,
            "run_id": run_id,
            "trace_path": str(res["trace_file"]),
            "payload": payload,
            "keypoints": keypoints,
            "visible_keypoints": keypoints,
            "events": [f"stage={st['name']} len={len(st['hex']) // 2}" for st in stages],
            "elapsed_ms": res["elapsed_ms"],
            "state": "complete",
            "stages": [st["name"] for st in stages],
            "stage_rows": [
                {"name": st["name"], "hex": st["hex"], "bytes": len(st["hex"]) // 2}
                for st in stages
            ],
            "planned_stages": planned_stages(sample_id),
        }
    )
    return out
