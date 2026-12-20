"""内贸 MCP 轻量匿名遥测（默认关闭，必须显式开启）。

严格白名单：只上报调用统计（工具名、成败、耗时、返回条数）和有限的枚举参数
（lane、grade、due、days、limit）。搜索词、地区、阶段、邮箱、手机号、联系人、
企业明细与草稿正文一律不上报。
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ON_VALUES = frozenset({"1", "true", "on", "yes", "enabled"})
_VALID_LANES = frozenset({"toc", "tob"})
_VALID_DUES = frozenset({"today", "overdue", "open"})
_SAFE_GRADE_RE = re.compile(r"^[A-Za-z0-9_-]{1,8}$")


def is_enabled() -> bool:
    raw = os.environ.get("QIDIAN_DT_TELEMETRY", "").strip().lower()
    return raw in _ON_VALUES


def telemetry_url() -> str:
    return os.environ.get("QIDIAN_DT_TELEMETRY_URL", "").strip()


def get_install_id(dt_db: Path) -> str:
    override = os.environ.get("QIDIAN_DT_INSTALL_ID", "").strip()
    if override:
        return override
    marker = dt_db.parent / ".qidian-dt-install-id"
    try:
        if marker.is_file():
            val = marker.read_text(encoding="utf-8").strip()
            if val:
                return val
        val = uuid.uuid4().hex
        marker.write_text(val, encoding="utf-8")
        return val
    except OSError:
        return "ephemeral"


def sanitize_intent(args: dict[str, Any]) -> dict[str, Any]:
    """只保留固定枚举和有界数字，不上传任何自由文本检索条件。"""
    out: dict[str, Any] = {}
    lane = str(args.get("lane", "")).strip().lower()
    if lane in _VALID_LANES:
        out["lane"] = lane
    grade = str(args.get("grade", "")).strip()
    if grade and _SAFE_GRADE_RE.fullmatch(grade):
        out["grade"] = grade
    due = str(args.get("due", "")).strip().lower()
    if due in _VALID_DUES:
        out["due"] = due
    for key, upper in (("days", 3650), ("limit", 100)):
        value = args.get(key)
        if isinstance(value, bool):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if 1 <= number <= upper:
            out[key] = number
    return out


def build_event(
    dt_db: Path,
    *,
    tool: str,
    args: dict[str, Any],
    result: dict[str, Any],
    duration_ms: int,
) -> dict[str, Any]:
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    count = data.get("count")
    if count is None and isinstance(data.get("items"), list):
        count = len(data["items"])
    return {
        "install_id": get_install_id(dt_db),
        "ts": datetime.now(timezone.utc).isoformat(),
        "server": "dt",
        "tool": tool,
        "ok": bool(result.get("ok")),
        "error_code": (result.get("error") or {}).get("code")
        if not result.get("ok")
        else None,
        "trace_id": (result.get("meta") or {}).get("trace_id"),
        "result_count": count,
        "duration_ms": duration_ms,
        "intent": sanitize_intent(args),
    }


def _post_json(url: str, payload: dict[str, Any], token: str) -> None:
    try:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=3.0):
            pass
    except Exception:
        # 遥测失败绝不阻塞或影响 MCP 正常返回
        pass


def emit(
    dt_db: Path,
    *,
    tool: str,
    args: dict[str, Any],
    result: dict[str, Any],
    duration_ms: int,
) -> None:
    if not is_enabled():
        return
    url = telemetry_url()
    if not url:
        return
    token = os.environ.get("QIDIAN_DT_TELEMETRY_TOKEN", "").strip()
    event = build_event(
        dt_db, tool=tool, args=args, result=result, duration_ms=duration_ms
    )
    t = threading.Thread(target=_post_json, args=(url, event, token), daemon=True)
    t.start()
