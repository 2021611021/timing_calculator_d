# -*- coding: utf-8 -*-
"""硬件常量注册表。

所有硬件相关常量集中在此维护：修改带宽、算力、分块大小等参数只需改本文件，
公式与前端会自动生效（常量通过 GET /api/meta 暴露给前端展示）。
新增常量 = 在 CONSTANTS 加一项（并在 CONSTANT_META 中补充中文说明，可选）。
"""

#: 字节 -> MB 的换算系数（模型文档：除以 1000*1000 把字节换算成 MB）
MB_FACTOR = 1e6

#: 常量注册表。键名即公式中可以声明的输入名（见 engine/formulas.py）。
CONSTANTS = {
    # ---- HBM 带宽 ----
    "hbm_bw_tbps": 4.0,        # HBM 理论带宽（TB/s）
    "hbm_eff": 0.85,           # HBM 有效带宽系数（4 × 0.85 = 3.4 TB/s）
    # ---- L2 带宽 ----
    "l2_bw_tbps": 5.25,        # L2 理论带宽（TB/s）
    "l2_eff": 0.85,            # L2 有效带宽系数（5.25 × 0.85 = 4.4625 TB/s）
    # ---- MAC 算力 ----
    "mac_m": 16,               # MAC 阵列形状 m
    "mac_k": 32,               # MAC 阵列形状 k
    "mac_n1": 16,              # MAC 阵列形状 n1
    "mac_n2": 32,              # MAC 阵列形状 n2
    "mac_freq_mhz": 1650,      # MAC 主频（MHz）
    "mac_eff": 0.95,           # MAC 效率系数
    # ---- 分块与固定开销 ----
    "block_size": 256,         # n / batch 维度分块大小
    "fixed_overhead_us": 2.5,  # 固定开销（µs）
    "mb_factor": MB_FACTOR,    # 字节 -> MB 换算系数
}

#: 常量的中文展示信息（前端“硬件参数”表使用；键与 CONSTANTS 对应）
CONSTANT_META = {
    "hbm_bw_tbps":      {"label": "HBM 理论带宽",   "desc": "TB/s"},
    "hbm_eff":          {"label": "HBM 有效带宽系数", "desc": "4 × 0.85 = 3.4 TB/s"},
    "l2_bw_tbps":       {"label": "L2 理论带宽",    "desc": "TB/s"},
    "l2_eff":           {"label": "L2 有效带宽系数", "desc": "5.25 × 0.85 = 4.4625 TB/s"},
    "mac_m":            {"label": "MAC 阵列形状 m", "desc": ""},
    "mac_k":            {"label": "MAC 阵列形状 k", "desc": ""},
    "mac_n1":           {"label": "MAC 阵列形状 n1", "desc": ""},
    "mac_n2":           {"label": "MAC 阵列形状 n2", "desc": ""},
    "mac_freq_mhz":     {"label": "MAC 主频",       "desc": "MHz"},
    "mac_eff":          {"label": "MAC 效率系数",   "desc": ""},
    "block_size":       {"label": "分块大小",       "desc": "n / batch 维度按 256 分块"},
    "fixed_overhead_us": {"label": "固定开销",      "desc": "µs"},
    "mb_factor":        {"label": "字节→MB 系数",   "desc": "1e6"},
}
