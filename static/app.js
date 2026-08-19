"use strict";

/* A5 GMM 推理耗时估算 —— 前端逻辑。
 *
 * 设计要点：
 * 1. 页面内容由元数据驱动渲染（后端 GET /api/meta 或本地 Engine.getMeta()），
 *    新增数据类型 / 公式后自动出现新选项与新明细行。
 * 2. 双通道：有 Flask 后端时优先走 /api 接口（行为与旧版完全一致）；
 *    后端不可用（如 GitCode Pages 纯静态托管）时自动降级为
 *    static/engine.js 的本地 JS 引擎，在浏览器内计算，界面一致。 */

const $ = (id) => document.getElementById(id);

/* ---------- 后端探测与元数据加载 ---------- */

let backend = null;   // null=未知, true=后端可用, false=仅本地引擎

async function loadMeta() {
  if (backend === false) return Engine.getMeta();
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 2000);
    const res = await fetch("/api/meta", { signal: ctrl.signal });
    clearTimeout(timer);
    if (!res.ok) throw new Error("HTTP " + res.status);
    backend = true;
    return await res.json();
  } catch {
    backend = false;
    return Engine.getMeta();
  }
}

function renderMeta(meta) {
  // 数据类型下拉框
  const sel = $("data_type");
  sel.innerHTML = "";
  for (const dt of meta.data_types) {
    const opt = document.createElement("option");
    opt.value = dt.key;
    opt.textContent = `${dt.label}（系数 ${dt.data_factor}）`;
    opt.title = dt.description || "";
    sel.appendChild(opt);
  }

  // // 数据类型列表（注册表一览）
  // const dtList = $("datatypes-list");
  // dtList.innerHTML = "";
  // for (const dt of meta.data_types) {
  //   const li = document.createElement("li");
  //   li.innerHTML = `<code>${dt.key}</code> — 数据量系数 <strong>${dt.data_factor}</strong>：${dt.description || ""}`;
  //   dtList.appendChild(li);
  // }

  // // 硬件常量表
  // const cBody = $("constants-body");
  // cBody.innerHTML = "";
  // for (const c of meta.constants) {
  //   const tr = document.createElement("tr");
  //   const tdKey = document.createElement("td");
  //   tdKey.innerHTML = `<code>${c.key}</code>`;
  //   tr.append(tdKey);
  //   tr.insertAdjacentHTML("beforeend",
  //     `<td>${c.label}</td><td class="value">${c.value}</td><td>${c.desc || ""}</td>`);
  //   cBody.appendChild(tr);
  // }

  // 公式管线列表
  const fList = $("formulas-list");
  fList.innerHTML = "";
  for (const f of meta.formulas) {
    const li = document.createElement("li");
    li.innerHTML = `<strong>${f.name}</strong> <span class="key">${f.key}</span>`
      + `<div class="formula">${f.formula}</div>`
      + `<div class="unit">单位：${f.unit} · 分组：${f.group}</div>`;
    fList.appendChild(li);
  }

  $("meta-card").hidden = false;
}

/* ---------- 计算 ---------- */

function formatNumber(v) {
  if (typeof v !== "number") return String(v);
  if (Number.isInteger(v)) return v.toLocaleString("zh-CN");
  return v.toLocaleString("zh-CN", { maximumFractionDigits: 6 });
}

async function doEstimate(event) {
  if (event) event.preventDefault();
  const errEl = $("form-error");
  errEl.hidden = true;

  const payload = {
    group_num: parseInt($("group_num").value, 10),
    batch: parseInt($("batch").value, 10),
    k: parseInt($("k").value, 10),
    n: parseInt($("n").value, 10),
    data_type: $("data_type").value,
  };
  for (const [key, v] of Object.entries(payload)) {
    if (key === "data_type") continue;
    if (!Number.isInteger(v) || v <= 0) {
      errEl.textContent = "group_num / batch / k / n 必须为正整数";
      errEl.hidden = false;
      return;
    }
  }

  $("calc-btn").disabled = true;
  try {
    let data;
    if (backend === false) {
      // 无后端：本地 JS 引擎计算（GitCode Pages 静态部署模式）
      data = Engine.estimate(payload);
    } else {
      let res;
      try {
        res = await fetch("/api/estimate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      } catch {
        // 后端中途失效：降级为本地引擎，页面继续可用
        backend = false;
        data = Engine.estimate(payload);
      }
      if (res) {
        data = await res.json();
        if (!res.ok) throw new Error(data.error || "计算失败（HTTP " + res.status + "）");
      }
    }
    renderResult(data);
  } catch (err) {
    errEl.textContent = err.message;
    errEl.hidden = false;
  } finally {
    $("calc-btn").disabled = false;
  }
}

function renderResult(data) {
  $("result-card").hidden = false;
  $("summary-line").textContent =
    `输入：group_num=${data.input.group_num}，batch=${data.input.batch}，` +
    `k=${data.input.k}，n=${data.input.n}，data_type=${data.input.data_type}` +
    `（数据量系数 ${data.data_factor}）`;

  $("final-time").textContent = formatNumber(data.final_time_us);

  const bt = $("bottleneck");
  bt.textContent = "瓶颈：" + data.bottleneck;
  bt.className = "bottleneck " +
    (data.bottleneck === "搬运耗时" ? "bottleneck-mem" : "bottleneck-mac");

  const tbody = $("steps-body");
  tbody.innerHTML = "";
  for (const s of data.steps) {
    const tr = document.createElement("tr");
    const tdName = document.createElement("td");
    tdName.innerHTML = `<strong>${s.name}</strong> <span class="key">${s.key}</span>`;
    const tdFormula = document.createElement("td");
    tdFormula.className = "formula";
    tdFormula.textContent = s.formula;
    const tdValue = document.createElement("td");
    tdValue.className = "value";
    tdValue.textContent = formatNumber(s.value);
    const tdUnit = document.createElement("td");
    tdUnit.textContent = s.unit;
    tr.append(tdName, tdFormula, tdValue, tdUnit);
    if (s.key === "final_time_us") tr.classList.add("row-final");
    tbody.appendChild(tr);
  }
}

/* ---------- 初始化 ---------- */

async function main() {
  if (typeof Engine === "undefined") {
    $("form-error").textContent = "引擎加载失败：static/engine.js 未找到";
    $("form-error").hidden = false;
    return;
  }
  $("calc-form").addEventListener("submit", doEstimate);
  $("fill-example").addEventListener("click", () => {
    $("group_num").value = 2;
    $("batch").value = 512;
    $("k").value = 1024;
    $("n").value = 512;
    doEstimate();
  });
  try {
    const meta = await loadMeta();
    renderMeta(meta);
  } catch (err) {
    $("form-error").textContent = "无法加载元数据：" + err.message;
    $("form-error").hidden = false;
  }
  doEstimate(); // 首次进入自动计算一次示例
}

main();
