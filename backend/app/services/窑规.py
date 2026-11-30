"""窑规键值与版次：换版快照拒旧硬。"""
from __future__ import annotations

from datetime import datetime

from app.db import 连接, 初始化库

默认 = [
    ("最低峰值温度", "1180", "入窑实测峰值不得低于此"),
    ("最高色差", "2.5", "出窑色差超此进旁路"),
    ("最低硬度", "6.5", "出窑硬度门槛"),
    ("同窑位禁复装", "1", "1=开启互斥"),
    ("旁路后禁贯验", "1", "已入匣不可再出窑检"),
    ("工艺启用才可装", "1", "停用工艺拒装载"),
    ("现行版次", "", "现行窑规版次键；门槛须随升版同事务落定"),
]

门槛键 = ("最低峰值温度", "最高色差", "最低硬度")
版次键 = "现行版次"


def _现() -> str:
    return datetime.now().isoformat(timespec="microseconds")


def _现行行(conn) -> dict | None:
    row = conn.execute(
        "SELECT * FROM 窑规版次 WHERE 状态='现行' "
        "ORDER BY 生效于 DESC, 版次 DESC LIMIT 1"
    ).fetchone()
    return dict(row) if row else None


def 读现行(conn) -> dict | None:
    """事务内只读现行版次，不再触达 确保/建库，避免并发写锁自锁。"""
    return _现行行(conn)


def _旁注现行(生效于: str) -> str:
    return f"现行 · 生效于 {生效于}"


def _旁注归档(归档于: str, 新版次: str) -> str:
    return f"归档 · 归档于 {归档于} · 被 {新版次} 取代"


def 确保() -> None:
    初始化库()
    conn = 连接()
    try:
        for 键, 值, 说明 in 默认:
            conn.execute(
                "INSERT OR IGNORE INTO 窑规(键,值,说明) VALUES (?,?,?)",
                (键, 值, 说明),
            )
        现 = _现行行(conn)
        if not 现 and not conn.execute(
            "SELECT 1 FROM 窑规版次 LIMIT 1"
        ).fetchone():
            # 首启引导：以当前键值建立第一版
            值 = {
                r["键"]: r["值"]
                for r in conn.execute("SELECT 键,值 FROM 窑规").fetchall()
            }
            生效于 = _现()
            版次 = "窑规-V1"
            conn.execute(
                "INSERT OR IGNORE INTO 窑规版次"
                "(版次,最低峰值温度,最高色差,最低硬度,状态,生效于,"
                "归档于,旁注,说明) VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    版次,
                    int(float(值.get("最低峰值温度") or 1180)),
                    float(值.get("最高色差") or 2.5),
                    float(值.get("最低硬度") or 6.5),
                    "现行",
                    生效于,
                    "",
                    _旁注现行(生效于),
                    "首启引导版次",
                ),
            )
            conn.execute(
                "UPDATE 窑规 SET 值=? WHERE 键=?", (版次, 版次键)
            )
            现 = _现行行(conn)
        if 现:
            row = conn.execute(
                "SELECT 值 FROM 窑规 WHERE 键=?", (版次键,)
            ).fetchone()
            if not row or not row["值"]:
                conn.execute(
                    "UPDATE 窑规 SET 值=? WHERE 键=?", (现["版次"], 版次键)
                )
        conn.commit()
    finally:
        conn.close()


def 现行() -> dict:
    确保()
    conn = 连接()
    try:
        row = _现行行(conn)
        if not row:
            raise ValueError("窑规无现行版次，禁止贯验")
        return row
    finally:
        conn.close()


def 版次列表() -> list[dict]:
    确保()
    conn = 连接()
    try:
        rows = conn.execute(
            "SELECT * FROM 窑规版次 ORDER BY 生效于 DESC, 版次 DESC"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 升版(payload: dict) -> dict:
    新版次 = str(payload.get("新版次") or "").strip()
    if not 新版次:
        raise ValueError("新版次必填")
    try:
        最低峰值温度 = int(payload.get("最低峰值温度"))
        最高色差 = float(payload.get("最高色差"))
        最低硬度 = float(payload.get("最低硬度"))
    except (TypeError, ValueError):
        raise ValueError("版次门槛须为数值") from None
    if 最低峰值温度 < 800 or 最低峰值温度 > 1400:
        raise ValueError("最低峰值温度须在 800～1400")
    if 最高色差 <= 0:
        raise ValueError("最高色差须为正")
    if 最低硬度 <= 0:
        raise ValueError("最低硬度须为正")
    说明 = str(payload.get("说明") or "")

    确保()
    conn = 连接()
    conn.isolation_level = None
    try:
        conn.execute("BEGIN IMMEDIATE")
        旧 = 读现行(conn)
        if not 旧:
            raise ValueError("无现行版次，禁止升版")
        if conn.execute(
            "SELECT 1 FROM 窑规版次 WHERE 版次=?", (新版次,)
        ).fetchone():
            raise ValueError(f"版次 {新版次} 已存在，禁重复升版")
        if 新版次 == 旧["版次"]:
            raise ValueError("新版次不得与现行相同")
        现 = _现()
        conn.execute(
            "UPDATE 窑规版次 SET 状态=?, 归档于=?, 旁注=? WHERE 版次=?",
            ("归档", 现, _旁注归档(现, 新版次), 旧["版次"]),
        )
        conn.execute(
            "INSERT INTO 窑规版次"
            "(版次,最低峰值温度,最高色差,最低硬度,状态,生效于,归档于,旁注,说明) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (
                新版次,
                最低峰值温度,
                最高色差,
                最低硬度,
                "现行",
                现,
                "",
                _旁注现行(现),
                说明,
            ),
        )
        # 版次键与门槛同事务落定
        conn.execute(
            "UPDATE 窑规 SET 值=? WHERE 键=?", (新版次, 版次键)
        )
        for 键, 值 in (
            ("最低峰值温度", 最低峰值温度),
            ("最高色差", 最高色差),
            ("最低硬度", 最低硬度),
        ):
            conn.execute(
                "UPDATE 窑规 SET 值=? WHERE 键=?", (str(值), 键)
            )
        conn.execute(
            "INSERT INTO 操作痕(动作,对象,详情,发生于) VALUES (?,?,?,?)",
            (
                "窑规升版",
                新版次,
                f"{旧['版次']}→{新版次} 硬度{旧['最低硬度']}→{最低硬度}",
                现,
            ),
        )
        conn.execute("COMMIT")
        return {
            "版次": 新版次,
            "新版次": 新版次,
            "旧版次": 旧["版次"],
            "旧门槛": float(旧["最低硬度"]),
            "新门槛": 最低硬度,
            "最低硬度": 最低硬度,
            "最低峰值温度": 最低峰值温度,
            "最高色差": 最高色差,
            "状态": "现行",
            "生效于": 现,
            "旁注": _旁注现行(现),
        }
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:  # noqa: BLE001
            pass
        raise
    finally:
        conn.close()


def 一致性() -> dict:
    """现行版次键集合与键值门槛是否齐套；过期影不得标现行。"""
    确保()
    conn = 连接()
    try:
        版们 = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM 窑规版次 ORDER BY 生效于 DESC, 版次 DESC"
            ).fetchall()
        ]
        值 = {
            r["键"]: r["值"]
            for r in conn.execute("SELECT 键,值 FROM 窑规").fetchall()
        }
        问题: list[str] = []
        现们 = [v for v in 版们 if v["状态"] == "现行"]
        if len(现们) != 1:
            问题.append(f"现行版次应为 1，实为 {len(现们)}（缺现行或双现行）")
        if 现们:
            现 = 现们[0]
            if 值.get(版次键) != 现["版次"]:
                问题.append(
                    f"键 {版次键}={值.get(版次键) or '空'} 与现行版次 "
                    f"{现['版次']} 不符（旧规影）"
                )
            for 键 in 门槛键:
                原 = 值.get(键)
                try:
                    实 = float(原)  # type: ignore[arg-type]
                except (TypeError, ValueError):
                    问题.append(f"键 {键} 非数值（旧规影）")
                    continue
                if abs(实 - float(现[键])) > 1e-9:
                    问题.append(
                        f"键 {键}={原} 与现行版次 {现['版次']} 的 "
                        f"{现[键]} 不符（旧规影）"
                    )
        for v in 版们:
            if v["状态"] == "现行":
                continue
            if "现行" in (v["旁注"] or ""):
                问题.append(f"版次 {v['版次']} 状态为{v['状态']}却旁注现行（齐套粉饰）")
            if v["状态"] not in {"归档"}:
                问题.append(f"版次 {v['版次']} 状态非法：{v['状态']}")
        齐套 = not 问题
        return {
            "齐套": 齐套,
            "灯": "绿" if 齐套 else "红",
            "现行版次": 现们[0]["版次"] if len(现们) == 1 else "",
            "问题": 问题,
        }
    finally:
        conn.close()


def 硬度分册() -> dict:
    """旧硬归档、新硬现行分册。"""
    确保()
    conn = 连接()
    try:
        计数 = {
            r["版次"]: int(r["数"])
            for r in conn.execute(
                "SELECT 版次, COUNT(*) AS 数 FROM 出窑检 GROUP BY 版次"
            ).fetchall()
        }
        版们 = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM 窑规版次 ORDER BY 生效于 DESC, 版次 DESC"
            ).fetchall()
        ]

        def _册(v: dict) -> dict:
            return {
                "版次": v["版次"],
                "门槛": float(v["最低硬度"]),
                "状态": v["状态"],
                "生效于": v["生效于"],
                "归档于": v["归档于"],
                "旁注": v["旁注"],
                "贯验数": 计数.get(v["版次"], 0),
            }

        现 = next((v for v in 版们 if v["状态"] == "现行"), None)
        return {
            "现行": _册(现) if 现 else None,
            "归档": [_册(v) for v in 版们 if v["状态"] != "现行"],
        }
    finally:
        conn.close()


def 列表() -> list[dict]:
    确保()
    conn = 连接()
    try:
        rows = conn.execute("SELECT 键,值,说明 FROM 窑规 ORDER BY 键").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def 整值(键: str, 默认值: int = 0) -> int:
    确保()
    conn = 连接()
    try:
        row = conn.execute("SELECT 值 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            return 默认值
        return int(float(row["值"]))
    finally:
        conn.close()


def 浮值(键: str, 默认值: float = 0.0) -> float:
    确保()
    conn = 连接()
    try:
        row = conn.execute("SELECT 值 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            return 默认值
        return float(row["值"])
    finally:
        conn.close()


def 改(键: str, 值: str) -> dict:
    if 键 in 门槛键 or 键 == 版次键:
        raise ValueError("门槛与版次须走「窑规升版」同事务落定，禁止直接改")
    确保()
    conn = 连接()
    try:
        row = conn.execute("SELECT 键 FROM 窑规 WHERE 键=?", (键,)).fetchone()
        if not row:
            raise ValueError("未知窑规键")
        conn.execute("UPDATE 窑规 SET 值=? WHERE 键=?", (str(值), 键))
        conn.commit()
        return {"键": 键, "值": str(值)}
    finally:
        conn.close()
