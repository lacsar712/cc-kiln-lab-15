"""争用失败测：换版与旧硬贯验并行，不得静默吃旧规，贯验单不得互盖。"""
from __future__ import annotations

import threading

import pytest

from app.db import 连接
from app.seed import 确保种子
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 贯验 as 贯验服
from app.services import 窑规 as 窑规服


def _装一窑(标: str, 工艺硬度: float = 6.0) -> None:
    坯批服.新建(
        {"编号": f"BP-{标}", "釉系": "青瓷", "泥料": "高岭泥", "件数": 4, "备注": 标}
    )
    工艺服.新建(
        {
            "编号": f"CRV-{标}",
            "名称": f"测争{标}",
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
            "窑位": f"窑位-争{标}",
            "实测峰值": 1242,
        }
    )


def _升版(旧: dict, 标: str) -> dict:
    return 窑规服.升版(
        {
            "新版次": f"{旧['版次']}-{标}",
            "最低峰值温度": int(旧["最低峰值温度"]),
            "最高色差": float(旧["最高色差"]),
            "最低硬度": float(旧["最低硬度"]) + 0.5,
            "说明": f"争用{标}",
        }
    )


def test_换版与旧硬不得同时双成功():
    确保种子()
    _装一窑("VC")
    旧 = 窑规服.现行()
    旧硬度 = float(旧["最低硬度"]) + 0.1
    栅栏 = threading.Barrier(2)
    结果: dict = {}

    def 升():
        栅栏.wait()
        try:
            结果["升"] = _升版(旧, "C")
        except Exception as exc:  # noqa: BLE001
            结果["升错"] = exc

    def 验():
        栅栏.wait()
        try:
            结果["验"] = 贯验服.提交(
                {"编号": "CK-VC", "入窑编号": "IN-VC", "硬度": 旧硬度, "色差": 1.0}
            )
        except Exception as exc:  # noqa: BLE001
            结果["验错"] = exc

    线程们 = [threading.Thread(target=升), threading.Thread(target=验)]
    for t in 线程们:
        t.start()
    for t in 线程们:
        t.join()

    assert "升" in 结果, f"升版应成功：{结果.get('升错')}"
    行 = 贯验服.详情("CK-VC")
    if 行:
        # 只允许在升版生效前按旧版落账，绝不允许升版后旧硬放行
        新 = [
            v for v in 窑规服.版次列表() if v["版次"] == 结果["升"]["新版次"]
        ][0]
        assert 行["版次"] == 旧["版次"]
        assert 行["检于"] < 新["生效于"]
        assert float(行["硬度"]) < float(新["最低硬度"])

    # 升版落定后，再拿旧硬来贯验必须拒
    with pytest.raises(ValueError):
        贯验服.提交(
            {"编号": "CK-VC-后", "入窑编号": "IN-VC", "硬度": 旧硬度, "色差": 1.0}
        )


def test_升版后并发旧硬全拒且零落账():
    确保种子()
    _装一窑("VC2")
    旧 = 窑规服.现行()
    新 = _升版(旧, "C2")
    旧硬度 = float(旧["最低硬度"]) + 0.1
    栅栏 = threading.Barrier(8)
    错误: list = []

    def 验(i: int):
        栅栏.wait()
        try:
            贯验服.提交(
                {
                    "编号": f"CK-VC2-{i}",
                    "入窑编号": "IN-VC2",
                    "硬度": 旧硬度,
                    "色差": 1.0,
                }
            )
            错误.append(f"{i} 竟然放行")
        except ValueError:
            pass

    线程们 = [threading.Thread(target=验, args=(i,)) for i in range(8)]
    for t in 线程们:
        t.start()
    for t in 线程们:
        t.join()
    assert not 错误
    conn = 连接()
    try:
        数 = conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", ("IN-VC2",)
        ).fetchone()[0]
    finally:
        conn.close()
    assert 数 == 0
    assert 新["新版次"] == 窑规服.现行()["版次"]


def test_同批贯验单不得互盖():
    确保种子()
    _装一窑("VC3")
    栅栏 = threading.Barrier(2)
    成败: list = []

    def 验(号: str):
        栅栏.wait()
        try:
            贯验服.提交(
                {"编号": 号, "入窑编号": "IN-VC3", "硬度": 7.2, "色差": 1.0}
            )
            成败.append(("成", 号))
        except ValueError:
            成败.append(("拒", 号))

    Ａ, Ｂ = threading.Thread(target=验, args=("CK-VC3-A",)), threading.Thread(
        target=验, args=("CK-VC3-B",)
    )
    Ａ.start()
    Ｂ.start()
    Ａ.join()
    Ｂ.join()
    assert sorted(x[0] for x in 成败) == ["成", "拒"]
    conn = 连接()
    try:
        数 = conn.execute(
            "SELECT COUNT(*) FROM 出窑检 WHERE 入窑编号=?", ("IN-VC3",)
        ).fetchone()[0]
    finally:
        conn.close()
    assert 数 == 1
