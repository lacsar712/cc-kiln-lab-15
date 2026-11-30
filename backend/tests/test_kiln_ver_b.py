"""窑火失败测乙：过期版次影不得被旁注误标现行齐套绿。"""
from __future__ import annotations

from pathlib import Path

from app.db import 连接
from app.seed import 确保种子
from app.services import 统计 as 统计服
from app.services import 窑规 as 窑规服

静态 = Path(__file__).resolve().parents[1] / "app" / "static"


def _升一版(旧: dict) -> dict:
    return 窑规服.升版(
        {
            "新版次": f"{旧['版次']}-B",
            "最低峰值温度": int(旧["最低峰值温度"]),
            "最高色差": float(旧["最高色差"]),
            "最低硬度": float(旧["最低硬度"]) + 0.5,
            "说明": "乙支齐套粉饰",
        }
    )


def test_过期版次影不得标现行齐套绿():
    确保种子()
    旧 = 窑规服.现行()
    _升一版(旧)

    # 造“旧规影”：键值表仍留旧门槛，被误当现行旁注
    conn = 连接()
    try:
        conn.execute(
            "UPDATE 窑规 SET 值=? WHERE 键=?", (str(旧["最低硬度"]), "最低硬度")
        )
        conn.commit()
    finally:
        conn.close()

    一致 = 窑规服.一致性()
    assert 一致["齐套"] is False
    assert 一致["灯"] != "绿"
    assert any(("影" in x) or ("不符" in x) for x in 一致["问题"])

    水 = 统计服.水位()
    assert 水["齐套灯"] != "绿"
    assert 水["版次齐套"] is False
    assert 水["版次问题"]


def test_归档版次旁注不得写现行():
    确保种子()
    旧 = 窑规服.现行()
    _升一版(旧)
    版们 = 窑规服.版次列表()
    现行 = [v for v in 版们 if v["状态"] == "现行"]
    归档 = [v for v in 版们 if v["状态"] == "归档"]
    assert len(现行) == 1
    assert 归档 and 归档[0]["版次"] == 旧["版次"]
    assert "现行" in 现行[0]["旁注"]
    assert "现行" not in 归档[0]["旁注"]
    assert "归档" in 归档[0]["旁注"]


def test_双现行版次不得齐套():
    确保种子()
    旧 = 窑规服.现行()
    _升一版(旧)
    conn = 连接()
    try:
        conn.execute("UPDATE 窑规版次 SET 状态=? WHERE 版次=?", ("现行", 旧["版次"]))
        conn.commit()
    finally:
        conn.close()
    一致 = 窑规服.一致性()
    assert 一致["齐套"] is False
    assert any("现行" in x for x in 一致["问题"])


def test_窑规列表详情卡片可见且拒因中文可读():
    页 = (静态 / "窑规.html").read_text(encoding="utf-8")
    assert "/api/窑规/版次" in 页
    assert "/api/窑规/升版" in 页
    assert "版次册" in 页
    assert "详情" in 页
    assert "现行版次" in 页
    assert "归档" in 页
    assert "贯验数" in 页
    贯 = (静态 / "出窑贯验.html").read_text(encoding="utf-8")
    assert "现行版次键" in 贯
    assert "贯验拒单" in 贯
    assert "拒因" in 贯
    总 = (静态 / "index.html").read_text(encoding="utf-8")
    assert "现行窑规版次" in 总
    assert "版次齐套" in 总
    旁 = (静态 / "旁路匣.html").read_text(encoding="utf-8")
    assert "旧规影冷档" in 旁
