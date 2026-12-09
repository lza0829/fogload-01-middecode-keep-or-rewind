from __future__ import annotations

"""冷启对拍：冷启后再读阶段表与还原页，必须仍是同一套可见集合。

冷启 = 换一个新进程只读磁盘账本，不沿用任何内存态；再核账本没被改写。
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

ARM = "midcut_keep_prefix"


def snapshot() -> dict:
    from fixtures.midcut.cold_start_probe import snapshot as probe

    return probe()


def main() -> int:
    from engine.dial_store import write_dial, topic
    from engine.dynamic_trace import run_dynamic

    t = topic()
    write_dial(ARM, (t.get("labels") or {}).get(ARM))
    run_dynamic("alpha")
    prev = os.environ.get("FOGLOAD_FORCE_MIDCUT")
    os.environ["FOGLOAD_FORCE_MIDCUT"] = "default"
    try:
        run_dynamic("alpha")
    finally:
        if prev is None:
            os.environ.pop("FOGLOAD_FORCE_MIDCUT", None)
        else:
            os.environ["FOGLOAD_FORCE_MIDCUT"] = prev

    before = snapshot()
    print("before", json.dumps(before, ensure_ascii=False))

    # 冷启：全新解释器进程，只读同一份 data/runs。
    code = (
        "import json,sys;"
        "from fixtures.midcut.cold_start_probe import snapshot;"
        "print(json.dumps(snapshot(), ensure_ascii=False))"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        print("cold_start_failed", proc.stderr.strip()[:400])
        return 2
    after = json.loads(proc.stdout.strip().splitlines()[-1])
    print("after ", json.dumps(after, ensure_ascii=False))

    # 冷启前后同一套可见集合；阶段表与还原页也必须彼此一致。
    if before != after:
        return 3
    if before["visible_stages"] != before["table_stages"]:
        return 4
    if before["visible_stages"] != before["recover_visible"]:
        return 5
    if before["visible_stages"] != before["key_visible"]:
        return 6
    if before["arm"] != ARM:
        return 7
    if not before["visible_stages"]:
        return 8
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
