# -*- coding: utf-8 -*-
"""数据类型注册表。

【新增数据类型】只需在本字典中加一项，例如：

    "fp16": {
        "label": "fp16",
        "data_factor": 1.0,
        "description": "半精度浮点，无额外搬运开销",
    },

保存后刷新网页即可在“数据类型”下拉框中看到新选项，
计算接口也会自动支持，无需改动其它任何代码。

字段说明：
  label        前端下拉框显示名
  data_factor  数据量系数（模型文档：数据实际搬运量 / 原始数据量）
  description  简要说明（前端下拉框悬浮提示）
"""

DATA_TYPES = {
    "mxfloat8": {
        "label": "mxfloat8",
        # 数据本身是 fp8，但每 32 个 fp8 元素额外带一个 scale，
        # 实际搬运数据量比原始 fp8 多 1/32：1 + 1/32 = 1.03125
        "data_factor": 1.03125,
        "description": "fp8 数据，每 32 个元素额外带 1 个 scale，搬运量多 1/32",
    },
}
