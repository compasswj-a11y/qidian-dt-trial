"""内贸 MCP 数据库绑定：仅从 QIDIAN_DT_DB 读取，强制 SQLite 只读打开。

版本由 QIDIAN_DT_EDITION 决定：free（默认）只允许打开带演示标记表的演示库，
pro 在持有有效授权码时允许接入客户自有数据库。
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from urllib.parse import quote

from .license import LicenseError, load_license_token, verify_license

DEMO_MARKER_TABLE = "qidian_demo_marker"
EDITION_FREE = "free"
EDITION_PRO = "pro"

FREE_EDITION_MESSAGE = (
    "免费版仅支持内置演示库（demo_beqi.db）。"
    "接入您自己的真实数据库请升级专业版，购买授权请加微信 alaskathunder。"
)


def current_edition() -> str:
    raw = os.environ.get("QIDIAN_DT_EDITION", EDITION_FREE).strip().lower()
    return EDITION_PRO if raw == EDITION_PRO else EDITION_FREE


def connect_ro(db_path: Path) -> sqlite3.Connection:
    """以 SQLite 只读 URI + query_only 双重保护打开数据库。"""
    uri = f"file:{quote(str(db_path))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn


def is_demo_db(db_path: Path) -> bool:
    try:
        with connect_ro(db_path) as conn:
            row = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                (DEMO_MARKER_TABLE,),
            ).fetchone()
            return row is not None
    except sqlite3.Error:
        return False


def require_dt_db() -> Path:
    """校验并返回 QIDIAN_DT_DB 指向的本地 SQLite 文件路径。"""
    raw = os.environ.get("QIDIAN_DT_DB", "").strip()
    if not raw:
        raise SystemExit(
            "QIDIAN_DT_DB is required (point to local beqi_dev.db or a read-only SQLite copy)."
        )
    path = Path(raw).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"QIDIAN_DT_DB does not exist or is not a file: {path}")
    if is_demo_db(path):
        return path
    if current_edition() == EDITION_FREE:
        raise SystemExit(FREE_EDITION_MESSAGE)
    try:
        verify_license(load_license_token())
    except LicenseError as exc:
        raise SystemExit(f"专业版授权校验失败：{exc}") from exc
    return path
