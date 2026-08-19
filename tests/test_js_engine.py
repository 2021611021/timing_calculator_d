# -*- coding: utf-8 -*-
"""JS 引擎一致性测试：node 运行 scripts/verify_js_engine.js，
与 Python 引擎（engine/）的输出逐项对比，防止两套实现漂移。

这是「扩展需同步修改 Python 与 JS 两处」规范的自动守护：
在 static/engine.js 或 engine/ 中新增/修改公式后，本测试会验证两边一致。
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from engine import estimate, get_meta

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "verify_js_engine.js"


def _run_js():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node 不可用，跳过 JS 引擎对比测试")
    proc = subprocess.run(
        [node, str(SCRIPT)], capture_output=True, text=True,
        encoding="utf-8", timeout=60,  # node 输出 UTF-8，Windows 默认 GBK 需显式指定
    )
    assert proc.returncode == 0, f"node 脚本执行失败: {proc.stderr}"
    return json.loads(proc.stdout)


def _case_names(js):
    return [name for name in js if name not in ("meta", "errors")]


def test_js_engine_matches_python():
    """JS 引擎与 Python 引擎在全部算例上结果一致（数值 + 瓶颈 + 分步）。"""
    js = _run_js()
    assert len(_case_names(js)) >= 7, "验证脚本算例不足"
    for name in _case_names(js):
        js_res = js[name]
        py_res = estimate(js_res["input"])
        assert js_res["bottleneck"] == py_res["bottleneck"], name
        assert js_res["final_time_us"] == pytest.approx(py_res["final_time_us"], rel=1e-12), name
        assert js_res["transfer_time_us"] == pytest.approx(py_res["transfer_time_us"], rel=1e-12), name
        assert js_res["mac_time_us"] == pytest.approx(py_res["mac_time_us"], rel=1e-12), name
        assert len(js_res["steps"]) == len(py_res["steps"]), name
        for js_step, py_step in zip(js_res["steps"], py_res["steps"]):
            assert js_step["key"] == py_step["key"], name
            assert js_step["name"] == py_step["name"], name
            assert js_step["formula"] == py_step["formula"], name
            assert js_step["unit"] == py_step["unit"], name
            assert js_step["group"] == py_step["group"], name
            assert js_step["value"] == pytest.approx(py_step["value"], rel=1e-12), name


def test_js_meta_matches_python():
    """JS getMeta() 与 /api/meta 结构一致（前端渲染依赖）。"""
    js = _run_js()
    py_meta = get_meta()
    js_formulas = [f["key"] for f in js["meta"]["formulas"]]
    py_formulas = [f["key"] for f in py_meta["formulas"]]
    assert js_formulas == py_formulas
    js_types = [dt["key"] for dt in js["meta"]["data_types"]]
    py_types = [dt["key"] for dt in py_meta["data_types"]]
    assert js_types == py_types
    js_consts = {c["key"]: c["value"] for c in js["meta"]["constants"]}
    py_consts = {c["key"]: c["value"] for c in py_meta["constants"]}
    assert js_consts == py_consts


def test_js_errors_match_python():
    """JS 与 Python 的错误行为一致（中文提示、InputError 语义）。"""
    js = _run_js()
    assert "正整数" in js["errors"]["bad_int"]
    assert "data_type" in js["errors"]["bad_type"]
    assert "JSON 对象" in js["errors"]["bad_body"]

    from engine import InputError
    with pytest.raises(InputError):
        estimate({"group_num": 0, "batch": 1, "k": 1, "n": 1, "data_type": "mxfloat8"})
    with pytest.raises(InputError):
        estimate({"group_num": 1, "batch": 1, "k": 1, "n": 1, "data_type": "nope"})
    with pytest.raises(InputError):
        estimate([1, 2, 3])
