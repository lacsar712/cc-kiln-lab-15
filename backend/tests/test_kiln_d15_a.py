"""升版压甲：夹具键旧硬度，升版后再贯验必须拒。"""
from __future__ import annotations

from app.seed import 确保种子
from app.services import 夹具 as 夹具服
from app.services import 贯验 as 贯验服
from app.services import 窑规 as 窑规服


def test_夹具升版旧硬已拒():
    确保种子()
    结果 = 夹具服.窑规升版旧硬()
    assert 结果["结果"] == "旧硬已拒", 结果
    assert "版次" in 结果["拒因"]
    assert 结果["旧硬度"] < 结果["新门槛"]
    assert 贯验服.详情(结果["检编号"]) is None
    # 夹具落下的旧硬拒单可读
    拒单 = 贯验服.拒单()
    assert any(r["检编号"] == 结果["检编号"] for r in 拒单)
    # 现行版次已是新版
    assert 窑规服.现行()["版次"] == 结果["现行版次"]
