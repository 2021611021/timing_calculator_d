# -*- coding: utf-8 -*-
"""A5 GMM 推理耗时估算 —— Flask 入口。

运行：python app.py
访问：http://127.0.0.1:5000 （可用环境变量 PORT 修改端口）

接口：
  GET  /               网页界面
  GET  /api/meta       数据类型 / 硬件常量 / 公式元数据（前端动态渲染）
  POST /api/estimate   估算请求 {"group_num","batch","k","n","data_type"}
"""

import os

from flask import Flask, jsonify, request, send_from_directory

from engine import InputError, estimate, get_meta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")


@app.get("/")
def index():
    # index.html 位于仓库根目录：Flask 版与 GitCode Pages（根目录托管）共用同一页面
    return send_from_directory(BASE_DIR, "index.html")


@app.get("/api/meta")
def meta():
    """返回前端动态渲染所需的元数据（数据类型 / 常量 / 公式列表）。"""
    return jsonify(get_meta())


@app.post("/api/estimate")
def api_estimate():
    """执行一次推理耗时估算。非法输入返回 400 + 中文错误信息。"""
    try:
        return jsonify(estimate(request.get_json(silent=True) or {}))
    except InputError as exc:
        return jsonify({"error": str(exc)}), 400


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    # 局域网互访：LAN_ACCESS = True 时绑定 0.0.0.0（同一局域网其它电脑可访问）
    # 仅本机访问（回退原版）：把 LAN_ACCESS 改成 False 即可
    LAN_ACCESS = True
    host = "0.0.0.0" if LAN_ACCESS else "127.0.0.1"
    app.run(host=host, port=port, debug=False)
