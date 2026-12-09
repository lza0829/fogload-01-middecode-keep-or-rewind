from __future__ import annotations

"""冷启探针：只从磁盘账本 + 裁决读出对外可见集合，供新进程对拍用。"""

import os
import sys
from pathlib import Path

ROOT = str(Path(__file__).resolve().parents[2])
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def snapshot() -> dict:
    from engine.dial_store import read_dial
    from engine.keypoint import compare_keypoints
    from engine.live import current_bundle
    from engine.memslice import slices_for
    from engine.payload_recover import recover

    dyn = current_bundle("alpha")
    rec = recover("alpha", dynamic=dyn)
    keys = compare_keypoints("alpha", dynamic=dyn)
    mem = slices_for("alpha", dynamic=dyn)
    return {
        "state": dyn.get("state"),
        "arm": read_dial().get("arm"),
        "visible_stages": list(dyn.get("visible_stages") or []),
        "table_stages": [r[0] for r in (dyn.get("table") or {}).get("rows") or [] if r and r[0] != "（空）"],
        "payload": rec.get("got"),
        "recover_visible": list(rec.get("visible_stages") or []),
        "keys": list(keys.get("got") or []),
        "key_visible": list(keys.get("visible_stages") or []),
        "slices": mem.get("slice_count"),
    }


if __name__ == "__main__":
    import json

    print(json.dumps(snapshot(), ensure_ascii=False))
