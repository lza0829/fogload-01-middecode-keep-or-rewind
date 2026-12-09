from __future__ import annotations

"""半截收口：外部杀掉抽取进程后，页面必须仍可读，且收口耗时进恢复预算。

只靠扫文件（不读账本、不读裁决）必须挂掉——这里用「把 data/runs 搬走」模拟。
"""

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)


def main() -> int:
    from engine.dial_store import write_dial, topic
    from engine.keypoint import compare_keypoints
    from engine.live import RECOVERY_BUDGET_MS, current_bundle
    from engine.payload_recover import recover
    from engine.policy_runtime import surface_ready

    t = topic()
    arm = "midcut_keep_prefix"
    write_dial(arm, (t.get("labels") or {}).get(arm))

    env = os.environ.copy()
    # 不靠样本自觉：让引擎在 xor_decode 之后留一个慢窗口，
    # 外部进程在这里以 SIGTERM 掐断，账本停在 running。
    env.pop("FOGLOAD_FORCE_MIDCUT", None)
    env["FOGLOAD_STALL_STAGE"] = "xor_decode"
    env["FOGLOAD_STALL_S"] = "0.5"
    proc = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "from engine.dynamic_trace import run_dynamic; run_dynamic('alpha')",
        ],
        cwd=str(ROOT),
        env=env,
    )
    # 等账本真正落出前缀阶段（进入 xor_decode 后的慢窗口），再外部掐断。
    from engine import ledger

    deadline = time.time() + 6.0
    while time.time() < deadline:
        led = ledger.read_current_ledger("alpha")
        if led and len(led.get("stages") or []) >= 2:
            break
        if proc.poll() is not None:
            break
        time.sleep(0.02)
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

    started = time.perf_counter()
    rec = recover("alpha")
    keys = compare_keypoints("alpha")
    seal_ms = round((time.perf_counter() - started) * 1000, 3)
    dyn = current_bundle("alpha")
    ready, reason = surface_ready()
    print("midcut_recover", "state", dyn.get("state"), "seal_ms", seal_ms, "budget", RECOVERY_BUDGET_MS)
    print("visible", dyn.get("visible_stages"), "residual", bool(rec.get("got")), "keys", keys.get("got"))

    # 控制面不崩：两个页面都出得来结论，且裁决面就绪。
    if not ready:
        return 2
    if not rec.get("policy_applied") or not keys.get("active_arm"):
        return 3
    # 半截样本按裁决收口成 cut，不补跑成完整运行。
    if dyn.get("state") != "cut":
        return 4
    # 收口耗时压进恢复预算。
    if seal_ms > RECOVERY_BUDGET_MS:
        return 5
    # 只靠扫文件（静态扫读）仍要挂掉：样本文件里不该出现明文与关键点。
    from engine.static_scan import scan_sample

    static = scan_sample("alpha")
    print("static_failed", static.get("static_failed"))
    if not static.get("static_failed"):
        return 6
    if static.get("string_count", 0) and "FOGLOAD-ALPHA" in (static.get("summary") or ""):
        return 7
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
