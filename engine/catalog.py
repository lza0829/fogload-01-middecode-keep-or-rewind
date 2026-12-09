"""样本目录：登记可分析样本与期望明文/关键点（期望不进静态扫读路径）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from engine.paths import BIN_DIR, EXPECTED_DIR
from engine.present import table, view

# 阶段文本计划：各阶段内存片对荷载正文的贡献。
#   src = 该阶段内存片内的起始字节；dst = 荷载正文内的起始偏移；length = 贡献长度。
# 只登记真正承载正文的阶段；密文阶段与重复镜像阶段不贡献文本。
# 贡献按 dst 连续拼接，前缀一旦出现缺口，后面的文本一律不采信（保守欠申领）。
STAGE_TEXT_PLAN: Dict[str, Dict[str, Dict[str, int]]] = {
    "alpha": {
        # 解码阶段只申领开头 15 字节；完整阶段补齐剩余 28 字节。
        "xor_decode": {"src": 0, "dst": 0, "length": 15},
        "after_decode": {"src": 15, "dst": 15, "length": 28},
    },
    "beta": {
        # 两段延迟合并：各自解出自己那一段，合并阶段只是镜像。
        "part_a": {"src": 0, "dst": 0, "length": 11},
        "part_b": {"src": 0, "dst": 11, "length": 14},
    },
}

# 样本元数据：观测用白话说明；真正明文在 expected/ 且仅合取/动态路径使用
SAMPLES: List[Dict[str, Any]] = [
    {
        "id": "alpha",
        "name": "晨雾样本",
        "binary": "sample_alpha",
        "blurb": "入口附近看不到可读正文，运行后才在堆上拼出一段说明文字。",
        "obfuscation": "逐字节异或 + 运行时拼表",
    },
    {
        "id": "beta",
        "name": "夜雾样本",
        "binary": "sample_beta",
        "blurb": "关键口令与标志串被拆成两段延迟合并，静态扫字符串会落空。",
        "obfuscation": "分段延迟合并",
    },
]


def _expected_path(sample_id: str) -> Path:
    return EXPECTED_DIR / f"{sample_id}.json"


def load_expected(sample_id: str) -> dict:
    path = _expected_path(sample_id)
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def planned_stages(sample_id: str) -> List[str]:
    expected = load_expected(sample_id)
    return [str(s) for s in (expected.get("stages") or [])]


def stage_text_plan(sample_id: str) -> Dict[str, Dict[str, int]]:
    return {str(k): dict(v) for k, v in (STAGE_TEXT_PLAN.get(sample_id) or {}).items()}


def default_cut_stage(sample_id: str) -> str:
    """默认中断点：前缀仍然拼不出完整正文时，最靠后的那个文本阶段。

    选在这里中断，前缀阶段能完整落盘，荷载正文尚未齐备；
    这样「保留前缀」出示的是真残文，而不是伪装成完整的全文。
    """
    plan = stage_text_plan(sample_id)
    stages = planned_stages(sample_id)
    want = len((load_expected(sample_id).get("payload_text") or ""))
    covered = 0
    candidate = None
    for name in stages:
        seg = plan.get(name)
        if not seg:
            continue
        dst = int(seg.get("dst") or 0)
        length = int(seg.get("length") or 0)
        if dst != covered or length <= 0:
            continue
        covered = dst + length
        if covered < want:
            candidate = name
    return candidate or (stages[0] if stages else "enter_main")


def binary_path(sample_id: str) -> Path:
    meta = get_sample(sample_id)
    return BIN_DIR / meta["binary"]


def get_sample(sample_id: str) -> dict:
    for s in SAMPLES:
        if s["id"] == sample_id:
            return dict(s)
    raise KeyError(sample_id)


def list_samples_view() -> dict:
    rows = []
    for s in SAMPLES:
        b = BIN_DIR / s["binary"]
        rows.append(
            [
                s["name"],
                s["id"],
                "已编译" if b.is_file() else "待编译",
                s["obfuscation"],
            ]
        )
    return view(
        "样本目录",
        f"共 {len(SAMPLES)} 份混淆样本，静态路径看不到明文。",
        lines=[f"{s['name']}：{s['blurb']}" for s in SAMPLES],
        table_data=table(["名称", "编号", "二进制", "混淆手法"], rows),
    )
