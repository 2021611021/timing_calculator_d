/* A5 GMM 推理耗时估算 —— 纯前端估算引擎（GitCode Pages 静态部署用）。
 *
 * 本文件是 engine/*.py（Python 引擎）的 JavaScript 移植，结构与 Python 一一镜像：
 *   engine/config.py      -> CONSTANTS / CONSTANT_META
 *   engine/data_types.py  -> DATA_TYPES
 *   engine/formulas.py    -> formula() 注册器 + validate() 拓扑排序
 *   engine/estimator.py   -> estimate() / validateInput()
 *   engine/__init__.py    -> getMeta()
 *
 * 页面逻辑（app.js）自动探测后端：有 Flask 后端走 /api 接口，没有后端（如
 * GitCode Pages）则调用本引擎在浏览器本地计算，两种模式界面完全一致。
 *
 * 【扩展同步规范】新增/修改公式或数据类型时，必须同步修改 engine/（Python）
 * 与 static/engine.js（JS）两处；tests/test_js_engine.py 会自动对比校验
 * 两套引擎的输出一致。
 */
(function (global) {
  "use strict";

  /* ---------------- 常量注册表（镜像 engine/config.py） ---------------- */

  var CONSTANTS = {
    hbm_bw_tbps: 4.0,          // HBM 理论带宽（TB/s）
    hbm_eff: 0.85,             // HBM 有效带宽系数（4 × 0.85 = 3.4 TB/s）
    l2_bw_tbps: 5.25,          // L2 理论带宽（TB/s）
    l2_eff: 0.85,              // L2 有效带宽系数（5.25 × 0.85 = 4.4625 TB/s）
    mac_m: 16,                 // MAC 阵列形状 m
    mac_k: 32,                 // MAC 阵列形状 k
    mac_n1: 16,                // MAC 阵列形状 n1
    mac_n2: 32,                // MAC 阵列形状 n2
    mac_freq_mhz: 1650,        // MAC 主频（MHz）
    mac_eff: 0.95,             // MAC 效率系数
    block_size: 256,           // n / batch 维度分块大小
    fixed_overhead_us: 2.5,    // 固定开销（µs）
    mb_factor: 1e6,            // 字节 -> MB 换算系数
  };

  var CONSTANT_META = {
    hbm_bw_tbps:       { label: "HBM 理论带宽",     desc: "TB/s" },
    hbm_eff:           { label: "HBM 有效带宽系数", desc: "4 × 0.85 = 3.4 TB/s" },
    l2_bw_tbps:        { label: "L2 理论带宽",      desc: "TB/s" },
    l2_eff:            { label: "L2 有效带宽系数",  desc: "5.25 × 0.85 = 4.4625 TB/s" },
    mac_m:             { label: "MAC 阵列形状 m",   desc: "" },
    mac_k:             { label: "MAC 阵列形状 k",   desc: "" },
    mac_n1:            { label: "MAC 阵列形状 n1",  desc: "" },
    mac_n2:            { label: "MAC 阵列形状 n2",  desc: "" },
    mac_freq_mhz:      { label: "MAC 主频",         desc: "MHz" },
    mac_eff:           { label: "MAC 效率系数",     desc: "" },
    block_size:        { label: "分块大小",         desc: "n / batch 维度按 256 分块" },
    fixed_overhead_us: { label: "固定开销",         desc: "µs" },
    mb_factor:         { label: "字节→MB 系数",     desc: "1e6" },
  };

  /* ---------------- 数据类型注册表（镜像 engine/data_types.py） ---------------- */

  var DATA_TYPES = {
    mxfloat8: {
      label: "mxfloat8",
      data_factor: 1.03125,  // 1 + 1/32：每 32 个 fp8 元素额外带 1 个 scale
      description: "fp8 数据，每 32 个元素额外带 1 个 scale，搬运量多 1/32",
    },
  };

  var INPUT_KEYS = ["group_num", "batch", "k", "n", "data_type"];

  /* ---------------- 公式注册器（镜像 engine/formulas.py） ---------------- */

  var _formulas = {};   // key -> record
  var _order = [];      // 注册顺序（用于稳定的拓扑排序）
  var _topoCache = null;

  function formula(key, name, formulaStr, unit, group, inputs, func) {
    if (_formulas[key]) throw new Error("公式 key 重复: " + key);
    _formulas[key] = { key: key, name: name, formula: formulaStr, unit: unit, group: group, inputs: inputs, func: func };
    _order.push(key);
  }

  function validate() {
    if (_topoCache) return _topoCache;
    var known = {};
    INPUT_KEYS.forEach(function (k) { known[k] = true; });
    Object.keys(CONSTANTS).forEach(function (k) { known[k] = true; });
    Object.keys(_formulas).forEach(function (k) { known[k] = true; });

    Object.keys(_formulas).forEach(function (key) {
      var rec = _formulas[key];
      var unknown = rec.inputs.filter(function (i) { return !known[i]; });
      if (unknown.length) throw new Error("公式 " + key + " 引用了未知输入: " + unknown.join(", "));
    });

    var order = [];
    var available = {};
    INPUT_KEYS.forEach(function (k) { available[k] = true; });
    Object.keys(CONSTANTS).forEach(function (k) { available[k] = true; });
    var pending = Object.keys(_formulas);

    while (pending.length) {
      var progressed = false;
      for (var idx = 0; idx < _order.length; idx++) {
        var key = _order[idx];
        var rec = _formulas[key];
        if (pending.indexOf(key) !== -1 && rec.inputs.every(function (i) { return available[i]; })) {
          order.push(key);
          pending.splice(pending.indexOf(key), 1);
          available[key] = true;
          progressed = true;
        }
      }
      if (!progressed) {
        var stuck = {};
        pending.forEach(function (k) {
          stuck[k] = _formulas[k].inputs.filter(function (i) { return !available[i]; });
        });
        throw new Error("公式依赖无法满足或存在循环依赖: " + JSON.stringify(stuck));
      }
    }
    _topoCache = order;
    return order;
  }

  /* ---------------- 公式定义（镜像 engine/estimator.py，顺序与 key 完全一致） ---------------- */

  formula("data_factor", "数据量系数",
    "按数据类型查表（mxfloat8: 1 + 1/32 = 1.03125）", "—", "数据量",
    ["data_type"],
    function (ctx) { return DATA_TYPES[ctx.data_type].data_factor; });

  formula("hbm_bytes", "HBM 搬运数据量",
    "batch × k × data_factor × group_num + k × n × group_num × data_factor", "字节", "数据量",
    ["group_num", "batch", "k", "n", "data_factor"],
    function (ctx) {
      return ctx.batch * ctx.k * ctx.data_factor * ctx.group_num
           + ctx.k * ctx.n * ctx.group_num * ctx.data_factor;
    });

  formula("l2_bytes", "L2 额外搬运数据量",
    "max(0, ceil(n/block_size)−1) × batch × group_num × k × data_factor"
    + " + max(0, ceil(batch/block_size)−1) × group_num × k × n × data_factor",
    "字节", "数据量",
    ["n", "batch", "group_num", "k", "data_factor", "block_size"],
    function (ctx) {
      var bs = ctx.block_size;
      var nExtra = Math.max(0, Math.ceil(ctx.n / bs) - 1);
      var bExtra = Math.max(0, Math.ceil(ctx.batch / bs) - 1);
      return nExtra * ctx.batch * ctx.group_num * ctx.k * ctx.data_factor
           + bExtra * ctx.group_num * ctx.k * ctx.n * ctx.data_factor;
    });

  formula("transfer_time_us", "理论搬运耗时",
    "hbm_bytes / (mb_factor × hbm_bw_tbps × hbm_eff)"
    + " + l2_bytes / (mb_factor × l2_bw_tbps × l2_eff)",
    "µs", "耗时",
    ["hbm_bytes", "l2_bytes", "mb_factor", "hbm_bw_tbps", "hbm_eff", "l2_bw_tbps", "l2_eff"],
    function (ctx) {
      return ctx.hbm_bytes / (ctx.mb_factor * ctx.hbm_bw_tbps * ctx.hbm_eff)
           + ctx.l2_bytes / (ctx.mb_factor * ctx.l2_bw_tbps * ctx.l2_eff);
    });

  formula("mac_time_us", "理论 MAC 耗时",
    "group_num × batch × k × n / (mac_m × mac_k × mac_n1 × mac_n2 × mac_freq_mhz × mac_eff)",
    "µs", "耗时",
    ["group_num", "batch", "k", "n", "mac_m", "mac_k", "mac_n1", "mac_n2", "mac_freq_mhz", "mac_eff"],
    function (ctx) {
      var macs = ctx.group_num * ctx.batch * ctx.k * ctx.n;
      var peak = ctx.mac_m * ctx.mac_k * ctx.mac_n1 * ctx.mac_n2 * ctx.mac_freq_mhz * ctx.mac_eff;
      return macs / peak;
    });

  formula("bottleneck", "瓶颈判断",
    "transfer_time_us ≥ mac_time_us ? 搬运耗时 : MAC耗时", "—", "结论",
    ["transfer_time_us", "mac_time_us"],
    function (ctx) {
      return ctx.transfer_time_us >= ctx.mac_time_us ? "搬运耗时" : "MAC耗时";
    });

  formula("final_time_us", "最终理论耗时",
    "max(transfer_time_us, mac_time_us) + fixed_overhead_us", "µs", "结论",
    ["transfer_time_us", "mac_time_us", "fixed_overhead_us"],
    function (ctx) {
      return Math.max(ctx.transfer_time_us, ctx.mac_time_us) + ctx.fixed_overhead_us;
    });

  /* ---------------- 输入校验（镜像 engine/estimator.py） ---------------- */

  function InputError(message) {
    this.message = message;
    this.name = "InputError";
  }
  InputError.prototype = Object.create(Error.prototype);
  InputError.prototype.constructor = InputError;

  function validateInput(payload) {
    if (payload === null || typeof payload !== "object" || Array.isArray(payload)) {
      throw new InputError("请求体必须是 JSON 对象");
    }
    var errors = [];
    ["group_num", "batch", "k", "n"].forEach(function (key) {
      var v = payload[key];
      if (typeof v !== "number" || !Number.isInteger(v) || v <= 0) {
        errors.push(key + " 必须为正整数（当前值：" + JSON.stringify(v) + "）");
      }
    });
    var dt = payload.data_type;
    if (!Object.prototype.hasOwnProperty.call(DATA_TYPES, dt)) {
      errors.push("data_type 必须是以下之一：" + Object.keys(DATA_TYPES).join(", ")
        + "（当前值：" + JSON.stringify(dt) + "）");
    }
    if (errors.length) throw new InputError(errors.join("；"));
    var out = {};
    INPUT_KEYS.forEach(function (key) { out[key] = payload[key]; });
    return out;
  }

  /* ---------------- 估算入口（镜像 engine/estimator.py::estimate） ---------------- */

  function estimate(payload) {
    var inputs = validateInput(payload);
    var ctx = {};
    Object.keys(inputs).forEach(function (k) { ctx[k] = inputs[k]; });
    Object.keys(CONSTANTS).forEach(function (k) { ctx[k] = CONSTANTS[k]; });
    var steps = [];
    validate().forEach(function (key) {
      var rec = _formulas[key];
      var value = rec.func(ctx);
      ctx[key] = value;
      steps.push({ key: key, name: rec.name, formula: rec.formula, unit: rec.unit, group: rec.group, value: value });
    });
    return {
      input: inputs,
      data_factor: ctx.data_factor,
      steps: steps,
      transfer_time_us: ctx.transfer_time_us,
      mac_time_us: ctx.mac_time_us,
      bottleneck: ctx.bottleneck,
      final_time_us: ctx.final_time_us,
    };
  }

  /* ---------------- 元数据（镜像 engine/__init__.py::get_meta） ---------------- */

  function getMeta() {
    return {
      data_types: Object.keys(DATA_TYPES).map(function (key) {
        return Object.assign({ key: key }, DATA_TYPES[key]);
      }),
      constants: Object.keys(CONSTANTS).map(function (key) {
        var meta = CONSTANT_META[key] || {};
        return { key: key, label: meta.label || key, value: CONSTANTS[key], desc: meta.desc || "" };
      }),
      formulas: validate().map(function (key) {
        var rec = _formulas[key];
        return { key: rec.key, name: rec.name, formula: rec.formula, unit: rec.unit, group: rec.group };
      }),
    };
  }

  global.Engine = {
    estimate: estimate,
    getMeta: getMeta,
    validateInput: validateInput,
    InputError: InputError,
    CONSTANTS: CONSTANTS,
    DATA_TYPES: DATA_TYPES,
  };
})(typeof window !== "undefined" ? window : globalThis);
