# -*- coding: utf-8 -*-
"""A5 GMM 推理耗时估算引擎 —— 对外接口。

业务层（app.py）只需要使用：
  estimate(payload) -> 完整估算结果
  get_meta()        -> 数据类型 / 硬件常量 / 公式元数据（前端动态渲染用）
  InputError        -> 输入校验异常（映射为 HTTP 400）

扩展点（详见各模块 docstring）：
  engine/data_types.py  新增数据类型（加一条字典项）
  engine/config.py      修改硬件常量
  engine/formulas.py    新增 / 修改公式（加一个带 @formula 的函数）
"""

from . import formulas
from .config import CONSTANTS, CONSTANT_META
from .data_types import DATA_TYPES
from .estimator import InputError, estimate

# 启动即校验公式注册表（key 重复 / 未知输入 / 循环依赖），fail fast
formulas.validate()


def get_meta():
    """返回前端动态渲染所需的全部元数据。"""
    return {
        "data_types": [
            {"key": key, **value} for key, value in DATA_TYPES.items()
        ],
        "constants": [
            {
                "key": key,
                "label": CONSTANT_META.get(key, {}).get("label", key),
                "value": value,
                "desc": CONSTANT_META.get(key, {}).get("desc", ""),
            }
            for key, value in CONSTANTS.items()
        ],
        "formulas": [
            {
                "key": rec.key,
                "name": rec.name,
                "formula": rec.formula,
                "unit": rec.unit,
                "group": rec.group,
            }
            for rec in (formulas.record(k) for k in formulas.validate())
        ],
    }


__all__ = ["estimate", "get_meta", "InputError"]
