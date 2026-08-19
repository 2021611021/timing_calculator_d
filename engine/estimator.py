# -*- coding: utf-8 -*-
"""估算管线：输入校验 → 按依赖顺序执行公式注册表 → 汇总结构化结果。

业务层（app.py）只调用 estimate()，引擎内部如何编排公式对它不可见。
"""

import math

from . import formulas
from .formulas import formula
from .config import CONSTANTS
from .data_types import DATA_TYPES

INPUT_KEYS = ("group_num", "batch", "k", "n", "data_type")


class InputError(ValueError):
    """输入参数校验失败（业务层映射为 HTTP 400）。"""


# ---------------------------------------------------------------------------
# 公式定义（严格对应《A5 GMM推理耗时估算模型.md》）
# ---------------------------------------------------------------------------

@formula(
    key="data_factor",
    name="数据量系数",
    formula="按数据类型查表（mxfloat8: 1 + 1/32 = 1.03125）",
    unit="—",
    group="数据量",
    inputs=("data_type",),
)
def _data_factor(ctx):
    return DATA_TYPES[ctx["data_type"]]["data_factor"]


@formula(
    key="hbm_bytes",
    name="HBM 搬运数据量",
    formula="batch × k × data_factor × group_num + k × n × group_num × data_factor",
    unit="字节",
    group="数据量",
    inputs=("group_num", "batch", "k", "n", "data_factor"),
)
def _hbm_bytes(ctx):
    g, b, k, n, f = (
        ctx["group_num"], ctx["batch"], ctx["k"], ctx["n"], ctx["data_factor"],
    )
    return b * k * f * g + k * n * g * f


@formula(
    key="l2_bytes",
    name="L2 额外搬运数据量",
    formula="max(0, ceil(n/block_size)−1) × batch × group_num × k × data_factor"
            " + max(0, ceil(batch/block_size)−1) × group_num × k × n × data_factor",
    unit="字节",
    group="数据量",
    inputs=("n", "batch", "group_num", "k", "data_factor", "block_size"),
)
def _l2_bytes(ctx):
    bs = ctx["block_size"]
    g, b, k, n, f = (
        ctx["group_num"], ctx["batch"], ctx["k"], ctx["n"], ctx["data_factor"],
    )
    n_extra = max(0, math.ceil(n / bs) - 1)     # n 维分块导致的 A 重复搬运次数
    b_extra = max(0, math.ceil(b / bs) - 1)     # batch 维分块导致的 B 重复搬运次数
    return n_extra * b * g * k * f + b_extra * g * k * n * f


@formula(
    key="transfer_time_us",
    name="理论搬运耗时",
    formula="hbm_bytes / (mb_factor × hbm_bw_tbps × hbm_eff)"
            " + l2_bytes / (mb_factor × l2_bw_tbps × l2_eff)",
    unit="µs",
    group="耗时",
    inputs=("hbm_bytes", "l2_bytes", "mb_factor",
            "hbm_bw_tbps", "hbm_eff", "l2_bw_tbps", "l2_eff"),
)
def _transfer_time_us(ctx):
    hbm = ctx["hbm_bytes"] / (ctx["mb_factor"] * ctx["hbm_bw_tbps"] * ctx["hbm_eff"])
    l2 = ctx["l2_bytes"] / (ctx["mb_factor"] * ctx["l2_bw_tbps"] * ctx["l2_eff"])
    return hbm + l2


@formula(
    key="mac_time_us",
    name="理论 MAC 耗时",
    formula="group_num × batch × k × n / (mac_m × mac_k × mac_n1 × mac_n2"
            " × mac_freq_mhz × mac_eff)",
    unit="µs",
    group="耗时",
    inputs=("group_num", "batch", "k", "n",
            "mac_m", "mac_k", "mac_n1", "mac_n2", "mac_freq_mhz", "mac_eff"),
)
def _mac_time_us(ctx):
    macs = ctx["group_num"] * ctx["batch"] * ctx["k"] * ctx["n"]
    peak_per_us = (
        ctx["mac_m"] * ctx["mac_k"] * ctx["mac_n1"] * ctx["mac_n2"]
        * ctx["mac_freq_mhz"] * ctx["mac_eff"]
    )
    return macs / peak_per_us


@formula(
    key="bottleneck",
    name="瓶颈判断",
    formula="transfer_time_us ≥ mac_time_us ? 搬运耗时 : MAC耗时",
    unit="—",
    group="结论",
    inputs=("transfer_time_us", "mac_time_us"),
)
def _bottleneck(ctx):
    return "搬运耗时" if ctx["transfer_time_us"] >= ctx["mac_time_us"] else "MAC耗时"


@formula(
    key="final_time_us",
    name="最终理论耗时",
    formula="max(transfer_time_us, mac_time_us) + fixed_overhead_us",
    unit="µs",
    group="结论",
    inputs=("transfer_time_us", "mac_time_us", "fixed_overhead_us"),
)
def _final_time_us(ctx):
    return max(ctx["transfer_time_us"], ctx["mac_time_us"]) + ctx["fixed_overhead_us"]


# ---------------------------------------------------------------------------
# 输入校验与估算入口
# ---------------------------------------------------------------------------

def validate_input(payload):
    """校验请求参数，返回规范化后的输入字典；失败抛 InputError。"""
    if not isinstance(payload, dict):
        raise InputError("请求体必须是 JSON 对象")
    errors = []
    for key in ("group_num", "batch", "k", "n"):
        value = payload.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            errors.append(f"{key} 必须为正整数（当前值：{value!r}）")
    dt = payload.get("data_type")
    if dt not in DATA_TYPES:
        errors.append(
            f"data_type 必须是以下之一：{', '.join(DATA_TYPES)}（当前值：{dt!r}）"
        )
    if errors:
        raise InputError("；".join(errors))
    return {key: payload[key] for key in INPUT_KEYS}


def estimate(payload):
    """执行完整估算，返回结构化结果（steps 顺序即公式依赖执行顺序）。"""
    inputs = validate_input(payload)
    ctx = dict(inputs)
    ctx.update(CONSTANTS)
    steps = []
    for key in formulas.validate():
        rec = formulas.record(key)
        value = rec.func(ctx)
        ctx[key] = value
        steps.append({
            "key": key,
            "name": rec.name,
            "formula": rec.formula,
            "unit": rec.unit,
            "group": rec.group,
            "value": value,
        })
    return {
        "input": inputs,
        "data_factor": ctx["data_factor"],
        "steps": steps,
        "transfer_time_us": ctx["transfer_time_us"],
        "mac_time_us": ctx["mac_time_us"],
        "bottleneck": ctx["bottleneck"],
        "final_time_us": ctx["final_time_us"],
    }
