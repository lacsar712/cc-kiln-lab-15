"""离线夹具：读 fixtures 造事故样本。"""
from __future__ import annotations

import json
from pathlib import Path

from app.db import 夹具目录
from app.services import 入窑 as 入窑服
from app.services import 坯批 as 坯批服
from app.services import 工艺 as 工艺服
from app.services import 旁路 as 旁路服
from app.services import 贯验 as 贯验服
from app.services import 窑规 as 窑规服


def _读(名: str) -> dict:
    path = Path(夹具目录) / 名
    if not path.is_file():
        raise ValueError(f"夹具不存在：{名}")
    return json.loads(path.read_text(encoding="utf-8"))


def 装正常() -> dict:
    data = _读("入窑样例_正常.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    return 入窑服.装载(data["装载"])


def 造色差旁路() -> dict:
    data = _读("入窑样例_色差旁路.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    批 = 入窑服.装载(data["装载"])
    匣 = 旁路服.入匣(data["旁路"])
    return {"入窑": 批, "旁路": 匣}


def 造峰值不足() -> dict:
    """夹具意图：装载应被窑规峰值拦住。"""
    data = _读("入窑样例_峰值不足.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    try:
        入窑服.装载(data["装载"])
        return {"结果": "未拦住", "错误": None}
    except ValueError as exc:
        return {"结果": "已拦住", "错误": str(exc)}


def 窑规升版旧硬() -> dict:
    """夹具键旧硬度再贯验：升版后旧硬必须当场拒。"""
    data = _读("窑规升版_旧硬.json")
    if not 坯批服.详情(data["坯批编号"]):
        坯批服.新建(data["坯批"])
    if not 工艺服.详情(data["工艺编号"]):
        工艺服.新建(data["工艺"])
    if not 入窑服.详情(data["装载"]["编号"]):
        入窑服.装载(data["装载"])
    旧 = 窑规服.现行()
    新 = 窑规服.升版(
        {
            "新版次": data["新版次"],
            "最低峰值温度": int(旧["最低峰值温度"]),
            "最高色差": float(旧["最高色差"]),
            "最低硬度": float(旧["最低硬度"]) + float(data["硬度增量"]),
            "说明": "夹具升版旧硬",
        }
    )
    try:
        贯验服.提交(
            {
                "编号": data["检编号"],
                "入窑编号": data["装载"]["编号"],
                "硬度": float(旧["最低硬度"]) + float(data["旧硬余量"]),
                "色差": 1.0,
            }
        )
        return {
            "结果": "旧硬竟放行",
            "拒因": "",
            "旧硬度": float(旧["最低硬度"]) + float(data["旧硬余量"]),
            "新门槛": 新["新门槛"],
            "现行版次": 新["新版次"],
            "检编号": data["检编号"],
        }
    except ValueError as exc:
        return {
            "结果": "旧硬已拒",
            "拒因": str(exc),
            "旧硬度": float(旧["最低硬度"]) + float(data["旧硬余量"]),
            "新门槛": 新["新门槛"],
            "现行版次": 新["新版次"],
            "检编号": data["检编号"],
        }
