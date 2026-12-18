"""内贸 MCP 数据库绑定：仅从 QIDIAN_DT_DB 读取，强制 SQLite 只读打开。"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from urllib.parse import quote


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
    return path


def connect_ro(db_path: Path) -> sqlite3.Connection:
    """以 SQLite 只读 URI + query_only 双重保护打开数据库。"""
    uri = f"file:{quote(str(db_path))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON")
    return conn
