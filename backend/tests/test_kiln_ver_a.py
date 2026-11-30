"""窑火失败测甲：窑规最低硬度升版后，旧硬度不得再被出窑贯验放行。"""
from __future__ import annotations

import pytest

from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服
from app.services import 窑规 as 窑规服


def _装一窑(标: str, 工艺硬度: float = 6.0) -> None:
    坯批服.新建(
        {"编号": f"BP-{标}", "釉系": "青瓷", "泥料": "高岭泥", "件数": 6, "备注": 标}
    )
    工艺服.新建(
        {
            "编号": f"CRV-{标}",
            "名称": f"测版{标}",
            "峰值温度": 1240,
            "保温分钟": 40,
            "升温斜率": 2.0,
            "最低硬度": 工艺硬度,
        }
    )
    入窑服.装载(
        {
            "编号": f"IN-{标}",
            "坯批编号": f"BP-{标}",
            "工艺编号": f"CRV-{标}",
            "窑位": f"窑位-版{标}",
            "实测峰值": 1242,
        }
    )


def test_换版后旧硬度必须当场拒():
    确保种子()
    _装一窑("VA")
    旧 = 窑规服.现行()
    assert 旧 and 旧["版次"]
    新门槛 = float(旧["最低硬度"]) + 0.5
    旧硬度 = float(旧["最低硬度"]) + 0.1  # 旧版能过、新版过不了
    窑规服.升版(
        {
            "新版次": f"{旧['版次']}-A",
            "最低峰值温度": int(旧["最低峰值温度"]),
            "最高色差": float(旧["最高色差"]),
            "最低硬度": 新门槛,
            "说明": "甲支升版拒旧硬",
        }
    )
    with pytest.raises(ValueError) as 捕获:
        贯验服.提交(
            {"编号": "CK-VA", "入窑编号": "IN-VA", "硬度": 旧硬度, "色差": 1.0}
        )
    文 = str(捕获.value)
    assert "版次" in 文
    assert "门槛" in 文
    assert 贯验服.详情("CK-VA") is None
    拒单 = 贯验服.拒单()
    assert any("版次" in r["拒因"] for r in 拒单)


def test_明文提交旧版次同样拒():
    确保种子()
    _装一窑("VA2")
    旧 = 窑规服.现行()
    窑规服.升版(
        {
            "新版次": f"{旧['版次']}-A2",
            "最低峰值温度": int(旧["最低峰值温度"]),
            "最高色差": float(旧["最高色差"]),
            "最低硬度": float(旧["最低硬度"]) + 0.5,
            "说明": "甲支旧版回刷",
        }
    )
    with pytest.raises(ValueError) as 捕获:
        贯验服.提交(
            {
                "编号": "CK-VA2",
                "入窑编号": "IN-VA2",
                "硬度": float(旧["最低硬度"]) + 1.0,
                "色差": 1.0,
                "版次": 旧["版次"],
            }
        )
    assert "版次" in str(捕获.value)
    assert 贯验服.详情("CK-VA2") is None
