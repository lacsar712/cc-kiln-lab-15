"""出窑硬度/色差贯验与窑账对拍：只读现行版次键。"""
from __future__ import annotations

from datetime import datetime

from app.db import 连接, 初始化库
from app.services import 入窑 as 入窑服
from app.services import 工艺 as 工艺服
from app.services import 旁路 as 旁路服
from app.services import 窑规 as 窑规服


def 列表() -> list[dict]:
    初始化库()
    conn = 连接()
    try:
        rows = conn.execute("SELECT * FROM 出窑检 ORDER BY 检于 DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 详情(编号: str) -> dict | None:
    conn = 连接()
    try:
        row = conn.execute("SELECT * FROM 出窑检 WHERE 编号=?", (编号,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def 拒单() -> list[dict]:
    初始化库()
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 贯验拒单 ORDER BY 编号 DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _记拒(conn, 检编号: str, 入窑编号: str, 硬度: float, 色差: float,
          拒因: list[str], 提交版次: str, 现行版次: str) -> None:
    conn.execute(
        "INSERT INTO 贯验拒单"
        "(检编号,入窑编号,硬度,色差,拒因,提交版次,现行版次,拒于) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (
            检编号,
            入窑编号,
            硬度,
            色差,
            "；".join(拒因),
            提交版次,
            现行版次,
            datetime.now().isoformat(timespec="seconds"),
        ),
    )


def 提交(payload: dict) -> dict:
    编号 = str(payload.get("编号") or "").strip()
    入窑编号 = str(payload.get("入窑编号") or "").strip()
    硬度 = float(payload.get("硬度") or 0)
    色差 = float(payload.get("色差") or 0)
    提交版次 = str(payload.get("版次") or "").strip()
    备注 = str(payload.get("备注") or "")
    if not 编号 or not 入窑编号:
        raise ValueError("编号与入窑编号必填")
    批 = 入窑服.详情(入窑编号)
    if not 批:
        raise ValueError("入窑批不存在")
    if 批["状态"] not in {"在窑", "待检"}:
        raise ValueError(f"入窑批状态不可贯验：{批['状态']}")
    旁路服.断言可贯验(入窑编号)
    工 = 工艺服.详情(批["工艺编号"])
    if not 工:
        raise ValueError("工艺缺失")

    现 = 窑规服.现行()
    现行版次 = 现["版次"]
    # 换版快照拒旧：读现行版次键；明文提交旧/未知版次当场拒
    if 提交版次 and 提交版次 != 现行版次:
        raise ValueError(
            f"贯验版次 {提交版次} 已被升版取代，现行版次为 {现行版次}，"
            f"旧硬度须当场拒（禁旧版放行）"
        )
    硬度门槛 = max(float(工["最低硬度"]), float(现["最低硬度"]))
    色差上限 = float(现["最高色差"])
    拒因: list[str] = []
    if 硬度 < 硬度门槛:
        拒因.append(
            f"硬度不足：{硬度} 低于现行版次 {现行版次} 门槛 {硬度门槛}"
        )
    if 色差 > 色差上限:
        拒因.append(f"色差超限：{色差} 超出现行版次 {现行版次} 上限 {色差上限}")
    if 拒因:
        conn = 连接()
        try:
            _记拒(conn, 编号, 入窑编号, 硬度, 色差, 拒因, 提交版次, 现行版次)
            conn.commit()
        finally:
            conn.close()
        提示 = "（换版后旧硬度须当场拒，禁旧版放行）" if 提交版次 else ""
        raise ValueError("；".join(拒因) + 提示)

    结论 = "合格"
    检于 = datetime.now().isoformat(timespec="seconds")
    conn = 连接()
    conn.isolation_level = None
    try:
        # 写锁内复核版次与贯验单，防换版静默、防同批互盖
        conn.execute("BEGIN IMMEDIATE")
        当 = 窑规服.读现行(conn)
        if not 当:
            raise ValueError("窑规无现行版次，禁止贯验")
        if 当["版次"] != 现行版次:
            raise ValueError(
                f"贯验期间窑规已升版：现行 {当['版次']} 已取代 {现行版次}，"
                f"旧硬度须当场拒"
            )
        if 提交版次 and 提交版次 != 当["版次"]:
            raise ValueError(f"贯验版次 {提交版次} 非现行 {当['版次']}，旧硬拒")
        if conn.execute("SELECT 1 FROM 出窑检 WHERE 编号=?", (编号,)).fetchone():
            raise ValueError("贯验编号已存在")
        if conn.execute(
            "SELECT 1 FROM 出窑检 WHERE 入窑编号=?", (入窑编号,)
        ).fetchone():
            raise ValueError("该入窑批已贯验，禁重复")
        conn.execute(
            "INSERT INTO 出窑检(编号,入窑编号,硬度,色差,结论,检于,版次,备注) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (编号, 入窑编号, 硬度, 色差, 结论, 检于, 当["版次"], 备注),
        )
        conn.execute("UPDATE 入窑批 SET 状态=? WHERE 编号=?", ("已出", 入窑编号))
        conn.execute(
            "UPDATE 坯批 SET 状态=? WHERE 编号=?", ("已出", 批["坯批编号"])
        )
        conn.execute(
            "INSERT INTO 操作痕(动作,对象,详情,发生于) VALUES (?,?,?,?)",
            ("出窑贯验", 编号, f"版次{当['版次']} 硬度{硬度}/色差{色差}", 检于),
        )
        conn.execute("COMMIT")
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:  # noqa: BLE001
            pass
        raise
    finally:
        conn.close()
    return 详情(编号) or {}


def 对拍(入窑编号: str) -> dict:
    """入窑批与出窑检/旁路匣三面联查。"""
    批 = 入窑服.详情(入窑编号)
    if not 批:
        raise ValueError("入窑批不存在")
    conn = 连接()
    try:
        检 = conn.execute(
            "SELECT * FROM 出窑检 WHERE 入窑编号=?", (入窑编号,)
        ).fetchone()
        匣 = conn.execute(
            "SELECT * FROM 旁路匣 WHERE 入窑编号=?", (入窑编号,)
        ).fetchone()
        return {
            "入窑": 批,
            "出窑检": dict(检) if 检 else None,
            "旁路匣": dict(匣) if 匣 else None,
            "账实": (
                "旁路"
                if 匣
                else ("已出合格" if 检 else "在窑未结")
            ),
        }
    finally:
        conn.close()
