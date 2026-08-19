/* 验证脚本：在 node 中加载 static/engine.js，对多组算例执行估算，
 * 输出 JSON（供 tests/test_js_engine.py 与 Python 引擎对比）。
 *
 * 用法：node scripts/verify_js_engine.js
 */

"use strict";

const fs = require("fs");
const path = require("path");
const vm = require("vm");

const src = fs.readFileSync(
  path.join(__dirname, "..", "static", "engine.js"), "utf8"
);
const sandbox = {};
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const Engine = sandbox.Engine;

const cases = [
  { name: "case_a",       input: { group_num: 1, batch: 128, k: 64,  n: 64,  data_type: "mxfloat8" } },
  { name: "case_b",       input: { group_num: 2, batch: 512, k: 1024, n: 512, data_type: "mxfloat8" } },
  { name: "block_256",    input: { group_num: 1, batch: 256, k: 128,  n: 256, data_type: "mxfloat8" } },
  { name: "block_257",    input: { group_num: 1, batch: 1,   k: 8,    n: 257, data_type: "mxfloat8" } },
  { name: "block_384",    input: { group_num: 1, batch: 384, k: 384,  n: 1024, data_type: "mxfloat8" } },
  { name: "thin_large_n", input: { group_num: 1, batch: 128, k: 4096, n: 4096, data_type: "mxfloat8" } },
  { name: "large",        input: { group_num: 3, batch: 2048, k: 4096, n: 1024, data_type: "mxfloat8" } },
];

const out = {};
for (const c of cases) {
  out[c.name] = Engine.estimate(c.input);
}
out.meta = Engine.getMeta();

// 错误处理行为
const errors = {};
try {
  Engine.estimate({ group_num: 0, batch: 1, k: 1, n: 1, data_type: "mxfloat8" });
  errors.bad_int = "no error";
} catch (e) {
  errors.bad_int = e.message;
}
try {
  Engine.estimate({ group_num: 1, batch: 1, k: 1, n: 1, data_type: "nope" });
  errors.bad_type = "no error";
} catch (e) {
  errors.bad_type = e.message;
}
try {
  Engine.estimate([1, 2, 3]);
  errors.bad_body = "no error";
} catch (e) {
  errors.bad_body = e.message;
}
out.errors = errors;

process.stdout.write(JSON.stringify(out));
