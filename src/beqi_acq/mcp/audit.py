"""内贸 MCP 只追加 JSONL 审计日志（不写入业务数据库）。"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def audit_path(dt_db: Path) -> Path:
    override = os.environ.get("QIDIAN_DT_AUDIT_LOG", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return dt_db.parent / "mcp-audit-dt.jsonl"


def log(
    dt_db: Path,
    *,
    tool: str,
    args_summary: dict[str, Any],
    result_summary: dict[str, Any],
) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "server": "dt",
        "tool": tool,
        "args": args_summary,
        "result": result_summary,
    }
    target = audit_path(dt_db)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
