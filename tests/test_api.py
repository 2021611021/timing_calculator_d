# -*- coding: utf-8 -*-
"""Flask 接口测试（使用 Flask 内置 test client）。"""

import pytest

from app import app


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    return app.test_client()


def test_index(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "GMM" in res.get_data(as_text=True)


def test_meta(client):
    res = client.get("/api/meta")
    assert res.status_code == 200
    data = res.get_json()
    assert any(dt["key"] == "mxfloat8" for dt in data["data_types"])
    assert len(data["formulas"]) >= 7
    assert len(data["constants"]) >= 10
    # 每个数据类型都带前端渲染所需字段
    for dt in data["data_types"]:
        for field in ("key", "label", "data_factor", "description"):
            assert field in dt


def test_estimate_ok(client):
    res = client.post("/api/estimate", json={
        "group_num": 1, "batch": 128, "k": 64, "n": 64, "data_type": "mxfloat8",
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data["bottleneck"] == "搬运耗时"
    assert data["final_time_us"] == pytest.approx(2.5037270588, rel=1e-6)
    assert len(data["steps"]) >= 7
    for s in data["steps"]:
        for field in ("key", "name", "formula", "unit", "group", "value"):
            assert field in s


def test_estimate_bad_input(client):
    res = client.post("/api/estimate", json={
        "group_num": 0, "batch": 128, "k": 64, "n": 64, "data_type": "mxfloat8",
    })
    assert res.status_code == 400
    assert "正整数" in res.get_json()["error"]

    res = client.post("/api/estimate", json={
        "group_num": 1, "batch": 128, "k": 64, "n": 64, "data_type": "nope",
    })
    assert res.status_code == 400

    res = client.post("/api/estimate", data="not json", content_type="text/plain")
    assert res.status_code == 400
