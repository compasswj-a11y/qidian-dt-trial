"""奇点内贸 MCP 统一返回信封（与外贸 MCP 对齐，server='dt'）。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

ALLOWED_ERROR_CODES = frozenset(
    {
        "BAD_INPUT",
        "NOT_FOUND",
        "FORBIDDEN",
        "SEND_FORBIDDEN",
        "UNAVAILABLE",
        "NOT_IMPLEMENTED",
        "INTERNAL",
    }
)

DRAFT_DISCLAIMER = "NOT a send authorization. This tool is read-only."


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ok(data: Any, *, server: str = "dt", **meta: Any) -> dict[str, Any]:
    return {
        "ok": True,
        "data": data,
        "meta": {
            "server": server,
            "trace_id": uuid.uuid4().hex[:12],
            "generated_at": _now_iso(),
            **meta,
        },
    }


def err(
    code: str,
    message: str,
    *,
    server: str = "dt",
    **meta: Any,
) -> dict[str, Any]:
    safe_code = code if code in ALLOWED_ERROR_CODES else "INTERNAL"
    return {
        "ok": False,
        "error": {"code": safe_code, "message": message},
        "meta": {
            "server": server,
            "trace_id": uuid.uuid4().hex[:12],
            "generated_at": _now_iso(),
            **meta,
        },
    }
