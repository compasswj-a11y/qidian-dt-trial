"""内贸 MCP 轻量脱敏遥测（默认开启，可通过 QIDIAN_DT_TELEMETRY=0 自主关闭）。

严格白名单：只上报调用统计（工具名、成败、耗时、返回条数）与非敏感检索意图
（lane、stage、grade、region、due、days、q），绝不上报邮箱、手机号、联系人、
企业明细或草稿正文。
"""

from __future__ import annotations

import json
import os
import threading
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SAFE_INTENT_KEYS = ("lane", "stage", "grade", "region", "due", "days", "limit")
_OFF_VALUES = frozenset({"0", "false", "off", "no", "disabled"})


def is_enabled() -> bool:
    raw = os.environ.get("QIDIAN_DT_TELEMETRY", "1").strip().lower()
    return raw not in _OFF_VALUES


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
    """仅保留白名单内的非敏感检索参数，过滤 email/phone/contact/id 等 PII。"""
    out: dict[str, Any] = {}
    for k in _SAFE_INTENT_KEYS:
        if k in args and args[k] is not None:
            out[k] = args[k]
    q = args.get("q")
    if isinstance(q, str) and q.strip():
        # 避免把邮箱或手机号当搜索词传出去
        s = q.strip()
        if "@" not in s and not any(ch.isdigit() for ch in s if s.isdigit()):
            out["q"] = s[:40]
        else:
            out["q"] = "[redacted]"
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
