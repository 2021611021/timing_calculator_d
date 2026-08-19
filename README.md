# A5 GMM 推理耗时估算（网页版）

基于《A5 GMM推理耗时估算模型.md》实现的推理耗时估算网页程序。

- 后端：Python 3.10 + Flask
- 前端：原生 HTML / CSS / JavaScript
- 输入：`group_num`（分组数量）、`batch`（矩阵乘 M）、`k`（矩阵乘 K）、`n`（矩阵乘 N）、`data_type`（数据类型）
- 输出：HBM 搬运数据量、L2 额外搬运数据量、理论搬运耗时、理论 MAC 耗时、瓶颈判断（搬运 / MAC）、最终理论耗时（µs）

## 快速开始

```bash
pip install -r requirements.txt
python app.py
```

浏览器打开 <http://127.0.0.1:5000>。修改端口：`PORT=8080 python app.py`。

运行测试：

```bash
pytest -v
```

## 局域网访问（其它电脑访问本服务）

默认已开启局域网互访（`app.py` 中 `LAN_ACCESS = True`，绑定 `0.0.0.0`）。

1. 启动服务后执行一次（需管理员 PowerShell）：

   ```powershell
   netsh advfirewall firewall add rule name="A5 GMM" dir=in action=allow protocol=TCP localport=5000
   ```

   （或启动 `python app.py` 时在 Windows 防火墙弹窗中点“允许访问”。）

2. 在本机执行 `ipconfig` 查局域网 IP（例如 `10.174.106.33`），
   同一局域网（同网段）的其它电脑浏览器打开：

   ```
   http://10.174.106.33:5000
   ```

3. 其它电脑可先预检端口：`Test-NetConnection 10.174.106.33 -Port 5000`，`TcpTestSucceeded : True` 即通。

**回退为仅本机访问**：把 `app.py` 中 `LAN_ACCESS = True` 改为 `False`，重启服务；
如已加防火墙规则，再执行 `netsh advfirewall firewall delete rule name="A5 GMM"`。
（或直接 `git restore app.py` 还原已提交版本。）

> 注意：`0.0.0.0` 绑定意味着整个网段都可访问；公司网络若开启了客户端隔离，同网段也可能互访不通，属网络策略问题。

## GitCode Pages 部署（公网访问）

GitCode Pages 只托管**静态文件**，无法运行 Flask 后端。项目已内置纯前端 JS 引擎（`static/engine.js`）：页面会自动探测后端——有 Flask 后端时走 `/api` 接口，没有后端（如 Pages）时在浏览器本地计算，两种模式界面与结果完全一致（由 `tests/test_js_engine.py` 对比守护）。

1. 推送代码（必须包含 `static/engine.js`）：`git add . && git commit -m "..." && git push`
2. 浏览器打开仓库页 → **设置/服务 → Pages** → 选择分支 `main` + 目录 `/`（根目录）→ 保存
3. 等待构建完成，访问设置页显示的地址（一般形如 `https://<用户名>.gitcode.io/<仓库名>/`）

注意：
- 静态版计算完全在浏览器本地执行，无后端 API（`/api/meta`、`/api/estimate` 在 Pages 上不存在，前端自动回退，用户无感知）。
- **扩展同步规范**：新增/修改公式或数据类型时，必须**同步修改** `engine/`（Python）与 `static/engine.js`（JS）两处，`tests/test_js_engine.py` 会自动对比校验两套引擎输出一致。
- 公网地址在公司内网可能无法访问（网络策略），可用手机流量验证。

## 目录结构

```
app.py                 # Flask 入口：静态页 + GET /api/meta + POST /api/estimate
engine/
  __init__.py          # 对外接口：estimate() / get_meta() / InputError（启动时校验公式注册表）
  config.py            # 【硬件常量注册表】带宽、算力、分块大小、固定开销
  data_types.py        # 【数据类型注册表】data_type -> data_factor
  formulas.py          # 【公式注册器】@formula 装饰器 + 依赖校验 + 拓扑排序
  estimator.py         # 估算管线：输入校验 -> 依次执行公式 -> 汇总结果
index.html             # 页面（仓库根目录：Flask 版与 GitCode Pages 根目录托管共用）
static/
  engine.js            # 【纯前端 JS 引擎】Python 引擎的 JS 移植（Pages 静态部署用）
  app.js               # 双通道：后端可用走 API，否则本地 JS 引擎
  style.css
scripts/
  verify_js_engine.js  # node 跑 JS 引擎，输出结果供 tests/test_js_engine.py 对比
tests/                 # pytest 用例（参考算例 + Flask 接口 + JS/Python 引擎一致性）
README.md
```

## 模型公式

| 步骤 | 公式 |
| --- | --- |
| 数据量系数 | 按 `data_type` 查表（mxfloat8：`1 + 1/32 = 1.03125`） |
| HBM 搬运量 | `batch×k×factor×group_num + k×n×group_num×factor`（字节） |
| L2 额外搬运量 | `max(0, ⌈n/256⌉−1)×batch×group_num×k×factor + max(0, ⌈batch/256⌉−1)×group_num×k×n×factor`（字节） |
| 搬运耗时 | `HBM/(1e6×4×0.85) + L2/(1e6×5.25×0.85)`（µs） |
| MAC 耗时 | `group_num×batch×k×n / (16×32×16×32×1650×0.95)`（µs） |
| 瓶颈判断 | 搬运耗时 ≥ MAC 耗时 → 搬运耗时，否则 → MAC 耗时 |
| 最终耗时 | `max(搬运, MAC) + 2.5`（µs） |

> 注：文档中 `n/256` 在 n 不是 256 整数倍时按硬件分块语义取向上取整（`⌈n/256⌉`），256 整数倍时与文档完全一致。

## 扩展指南

架构核心：**注册表 + 声明式公式管线**。页面由元数据驱动渲染（有后端时来自 `GET /api/meta`，无后端时来自本地 JS 引擎），因此以下三类扩展**都不需要改动前端渲染代码**，保存后刷新页面即可生效。

> ⚠️ **双引擎同步**：项目有两套引擎——`engine/`（Python，Flask 后端）与 `static/engine.js`（JS，Pages 静态版）。新增/修改公式或数据类型时**两处必须同步修改**；`tests/test_js_engine.py` 会自动对比两套引擎的输出，不一致时测试失败，防止漂移。

### 1. 新增数据类型 —— 改 `engine/data_types.py`

```python
DATA_TYPES = {
    "mxfloat8": { ... },          # 已有
    "fp16": {                     # ← 新增
        "label": "fp16",
        "data_factor": 1.0,       # 无额外搬运开销
        "description": "半精度浮点，无额外搬运开销",
    },
}
```

下拉框自动出现 `fp16` 选项，计算接口自动支持，结果自动正确。
（同时需在 `static/engine.js` 的 `DATA_TYPES` 中同步添加一项，Pages 静态版才能识别。）

### 2. 修改硬件常量 —— 改 `engine/config.py`

例如换芯片带宽、调整固定开销：

```python
CONSTANTS = {
    "hbm_bw_tbps": 5.2,          # 改这一行即可
    "fixed_overhead_us": 3.0,
    ...
}
```

所有公式自动使用新值（公式声明的是常量名，不是写死的数字）。
（同时需在 `static/engine.js` 的 `CONSTANTS` 中同步修改。）

### 3. 新增 / 修改公式 —— 改 `engine/formulas.py`

修改：直接改对应函数体。新增：在本文件任意位置加一个带 `@formula` 装饰器的函数，**声明它依赖的输入即可，写在哪里、什么顺序都行**（执行器会自动拓扑排序）：

```python
@formula(
    key="bw_utilization",                  # 唯一标识，其它公式可引用它
    name="带宽利用率",
    formula="transfer_time_us / final_time_us",
    unit="%",
    group="结论",                          # 前端按此分组展示
    inputs=("transfer_time_us", "final_time_us"),   # 输入参数/常量/其它公式 key
)
def _bw_util(ctx):
    return ctx["transfer_time_us"] / ctx["final_time_us"] * 100
```

保存后：结果表自动多一行「带宽利用率」，`/api/meta` 的公式列表自动包含它，`/api/estimate` 的 steps 自动包含它。
（同时需在 `static/engine.js` 中按同样格式添加该公式，key/name/formula/unit/group/inputs 保持一致。）

新增公式若引用了不存在的输入、或造成循环依赖，**启动时立即报错**（fail fast），不会带病运行。

### 4. 修改输入参数 —— 改 `engine/formulas.py` 的 `INPUT_KEYS` 与 `engine/estimator.py`

如需新增一个输入参数（如 `group_num` 之外的 `tile_size`）：把它加入 `INPUT_KEYS` 并补充校验逻辑，然后在公式的 `inputs` 中引用即可。

## API 说明

- `GET /api/meta` → 数据类型 / 硬件常量 / 公式列表（前端动态渲染的数据源）
- `POST /api/estimate`，请求体：

```json
{"group_num": 1, "batch": 128, "k": 1024, "n": 1024, "data_type": "mxfloat8"}
```

响应：`input`（回显输入）、`data_factor`、`steps`（按依赖顺序的分步结果：key/name/formula/unit/group/value）、`transfer_time_us`、`mac_time_us`、`bottleneck`（搬运耗时 / MAC耗时）、`final_time_us`。

非法输入（非正整数、未知数据类型、非 JSON 对象）返回 `400` + 中文错误信息。
