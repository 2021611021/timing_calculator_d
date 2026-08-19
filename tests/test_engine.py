# -*- coding: utf-8 -*-
"""引擎单元测试：以手工验算的参考值验证公式实现（对应《A5 GMM推理耗时估算模型.md》）。"""

import pytest

from engine import InputError, estimate, get_meta

MX = "mxfloat8"


def step(result, key):
    """从估算结果的 steps 中按 key 取单步记录。"""
    for s in result["steps"]:
        if s["key"] == key:
            return s
    raise AssertionError(f"steps 中缺少 {key!r}")


def test_reference_case_a():
    """算例 A：group=1, batch=128, k=64, n=64 → L2=0，瓶颈=搬运耗时。

    HBM = 128×64×1.03125 + 64×64×1.03125 = 8448 + 4224 = 12672 字节
    搬运 = 12672/(1e6×3.4) ≈ 0.003727 µs
    MAC  = 524288/(16×32×16×32×1650×0.95) ≈ 0.001276 µs
    最终 = max(搬运, MAC) + 2.5 ≈ 2.503727 µs
    """
    r = estimate({"group_num": 1, "batch": 128, "k": 64, "n": 64, "data_type": MX})
    assert step(r, "data_factor")["value"] == pytest.approx(1.03125)
    assert step(r, "hbm_bytes")["value"] == pytest.approx(12672)
    assert step(r, "l2_bytes")["value"] == pytest.approx(0)
    assert step(r, "transfer_time_us")["value"] == pytest.approx(0.0037270588, rel=1e-5)
    assert step(r, "mac_time_us")["value"] == pytest.approx(0.001275917, rel=1e-4)
    assert step(r, "bottleneck")["value"] == "搬运耗时"
    assert r["bottleneck"] == "搬运耗时"
    assert r["final_time_us"] == pytest.approx(2.5037270588, rel=1e-6)


def test_reference_case_b():
    """算例 B：group=2, batch=512, k=1024, n=512 → L2>0，瓶颈=MAC耗时。

    HBM = L2 = 2,162,688 字节；搬运 ≈ 1.120721 µs；MAC ≈ 1.306539 µs；
    最终 = 1.306539 + 2.5 ≈ 3.806539 µs。
    """
    r = estimate({"group_num": 2, "batch": 512, "k": 1024, "n": 512, "data_type": MX})
    assert step(r, "hbm_bytes")["value"] == pytest.approx(2162688)
    assert step(r, "l2_bytes")["value"] == pytest.approx(2162688)
    assert step(r, "transfer_time_us")["value"] == pytest.approx(1.1207206723, rel=1e-5)
    assert step(r, "mac_time_us")["value"] == pytest.approx(1.3065390751, rel=1e-5)
    assert r["bottleneck"] == "MAC耗时"
    assert r["final_time_us"] == pytest.approx(3.8065390751, rel=1e-5)


def test_l2_block_boundary():
    """n/batch 恰为 256 的整数倍与略超 256 时的分块行为。"""
    # batch=256 整好一块：L2 第二项为 0；n=256：L2 第一项为 0
    r = estimate({"group_num": 1, "batch": 256, "k": 128, "n": 256, "data_type": MX})
    assert step(r, "l2_bytes")["value"] == pytest.approx(0)
    # n=257 需要 2 块：A 被多读 1 次
    r = estimate({"group_num": 1, "batch": 1, "k": 8, "n": 257, "data_type": MX})
    assert step(r, "l2_bytes")["value"] == pytest.approx(1 * 1 * 1 * 8 * 1.03125)


def test_steps_order_matches_meta():
    """结果 steps 的执行顺序与 /api/meta 中公式列表顺序一致（前端一致性）。"""
    r = estimate({"group_num": 1, "batch": 64, "k": 64, "n": 64, "data_type": MX})
    keys = [s["key"] for s in r["steps"]]
    assert keys.index("data_factor") < keys.index("hbm_bytes")
    assert keys.index("transfer_time_us") < keys.index("final_time_us")
    assert keys.index("mac_time_us") < keys.index("bottleneck")
    assert keys[-1] == "final_time_us"
    meta_keys = [f["key"] for f in get_meta()["formulas"]]
    assert meta_keys == keys


def test_validate_input():
    """非法输入一律抛 InputError。"""
    base = {"group_num": 1, "batch": 128, "k": 64, "n": 64, "data_type": MX}
    with pytest.raises(InputError):
        estimate({**base, "group_num": 0})
    with pytest.raises(InputError):
        estimate({**base, "batch": -3})
    with pytest.raises(InputError):
        estimate({**base, "k": 1.5})
    with pytest.raises(InputError):
        estimate({**base, "n": True})          # bool 是 int 子类，必须拒绝
    with pytest.raises(InputError):
        estimate({**base, "data_type": "fp32"})
    with pytest.raises(InputError):
        estimate({"group_num": 1, "batch": 128, "k": 64, "n": 64})  # 缺 data_type
    with pytest.raises(InputError):
        estimate([1, 2, 3])                    # 非 JSON 对象
    with pytest.raises(InputError):
        estimate(None)


def test_data_type_registry():
    """注册表内每个数据类型都能正常参与计算。"""
    from engine.data_types import DATA_TYPES
    assert "mxfloat8" in DATA_TYPES
    for key, info in DATA_TYPES.items():
        r = estimate({"group_num": 1, "batch": 64, "k": 64, "n": 64, "data_type": key})
        assert step(r, "data_factor")["value"] == pytest.approx(info["data_factor"])
