"""按阶段前缀拼残文。

只采信「从正文起点开始连续不断」的那一段：一旦前缀里出现缺口，
缺口之后的阶段贡献一律不计（宁可欠申领，也不把没对齐的片段当正文）。
"""

from __future__ import annotations

from typing import Dict, Iterable, List

from engine.catalog import stage_text_plan


def prefix_coverage(names: Iterable[str], plan: Dict[str, Dict[str, int]]) -> int:
    """给定已完整落盘的阶段前缀，返回正文从 0 开始可连续覆盖的字节数。"""
    covered = 0
    for name in names:
        seg = plan.get(str(name))
        if not seg:
            continue
        dst = int(seg.get("dst") or 0)
        length = int(seg.get("length") or 0)
        if length <= 0:
            continue
        if dst != covered:
            # 缺口或重排：后续贡献不可信，停止延伸。
            break
        covered = dst + length
    return covered


def reconstruct(
    stage_hexes: Dict[str, str],
    names: Iterable[str],
    plan: Dict[str, Dict[str, int]],
) -> str:
    """从阶段十六进制片拼出前缀残文；未覆盖到的正文一律不补。"""
    names = [str(n) for n in names]
    covered = prefix_coverage(names, plan)
    if covered <= 0:
        return ""
    pieces: List[bytes] = []
    for name in names:
        seg = plan.get(name)
        if not seg:
            continue
        src = int(seg.get("src") or 0)
        dst = int(seg.get("dst") or 0)
        length = int(seg.get("length") or 0)
        if length <= 0 or dst > covered:
            continue
        hex_str = stage_hexes.get(name) or ""
        need = (src + length) * 2
        if len(hex_str) < need:
            break
        pieces.append(bytes.fromhex(hex_str[src * 2 : src * 2 + length * 2]))
        if dst + length >= covered:
            break
    return b"".join(pieces).decode("utf-8", errors="replace")


def payload_prefix(sample_id: str, names: Iterable[str]) -> int:
    return prefix_coverage(names, stage_text_plan(sample_id))
