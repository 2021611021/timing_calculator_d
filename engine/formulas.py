# -*- coding: utf-8 -*-
"""公式注册表 —— 扩展性的核心。

模型中的每一个计算步骤都是一个公式函数，用 @formula 装饰器注册。
【修改公式】直接改对应函数体；
【新增公式】在本文件任意位置新增一个带装饰器的函数即可。

注册表自动完成三件事：
  1. 校验：公式 key 唯一、引用的输入均存在、无循环依赖（启动即 fail fast）；
  2. 排序：按声明的依赖关系自动拓扑排序后执行（新公式写在哪里都行）；
  3. 暴露：通过 GET /api/meta 把公式的名称/公式字符串/单位/分组推给前端，
     前端结果表自动多出一行，无需改动前端代码。

装饰器参数：
  key      公式唯一标识，也是其它公式可引用的输入名
  name     中文名称（前端展示）
  formula  公式的数学表达式字符串（前端展示）
  unit     结果单位
  group    展示分组：数据量 / 耗时 / 结论
  inputs   依赖输入：输入参数名（group_num/batch/k/n/data_type）、
           常量名（见 config.CONSTANTS）或其它公式的 key
"""

from .config import CONSTANTS

#: 用户输入参数名（见 estimator.INPUT_KEYS，保持一致）
INPUT_KEYS = ("group_num", "batch", "k", "n", "data_type")


class FormulaRecord:
    """一条公式的注册信息。"""

    __slots__ = ("key", "name", "formula", "unit", "group", "inputs", "func")

    def __init__(self, key, name, formula, unit, group, inputs, func):
        self.key = key
        self.name = name
        self.formula = formula
        self.unit = unit
        self.group = group
        self.inputs = tuple(inputs)
        self.func = func


_FORMULAS = {}   # key -> FormulaRecord
_ORDER = []      # 注册顺序（用于稳定的拓扑排序）
_TOPO_CACHE = None


def formula(key, name, formula, unit, group="中间量", inputs=()):
    """注册一个公式函数。用法见模块 docstring。"""

    def deco(func):
        if key in _FORMULAS:
            raise ValueError(f"公式 key 重复: {key!r}")
        _FORMULAS[key] = FormulaRecord(key, name, formula, unit, group, inputs, func)
        _ORDER.append(key)
        return func

    return deco


def record(key):
    """按 key 取公式记录。"""
    return _FORMULAS[key]


def validate():
    """校验注册表并返回拓扑执行顺序（带缓存，重复调用零开销）。"""
    global _TOPO_CACHE
    if _TOPO_CACHE is not None:
        return _TOPO_CACHE

    known = set(INPUT_KEYS) | set(CONSTANTS) | set(_FORMULAS)
    for key, rec in _FORMULAS.items():
        unknown = [i for i in rec.inputs if i not in known]
        if unknown:
            raise RuntimeError(f"公式 {key!r} 引用了未知输入: {unknown}")

    order, available = [], set(INPUT_KEYS) | set(CONSTANTS)
    pending = set(_FORMULAS)
    while pending:
        progressed = False
        for key in _ORDER:                      # 保持注册顺序，结果稳定
            rec = _FORMULAS[key]
            if key in pending and all(i in available for i in rec.inputs):
                order.append(key)
                pending.discard(key)
                available.add(key)
                progressed = True
        if not progressed:                      # 有公式永远无法满足 -> 循环依赖
            stuck = {
                k: [i for i in _FORMULAS[k].inputs if i not in available]
                for k in pending
            }
            raise RuntimeError(f"公式依赖无法满足或存在循环依赖: {stuck}")

    _TOPO_CACHE = order
    return order
