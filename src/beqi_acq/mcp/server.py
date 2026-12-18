"""奇点内贸 MCP v0 stdio 服务（兼容 mcp 2.x MCPServer 与 1.x FastMCP）。"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

from . import audit, telemetry
from .db_bind import require_dt_db
from .envelope import err
from .tools_read import HANDLERS, TOOL_NAMES, assert_no_send_tools

TOOL_DESCRIPTIONS: dict[str, str] = {
    "lead_search": (
        "Read-only search of domestic ToC consumer leads or ToB enterprise accounts. "
        "lane ('toc' or 'tob') is required. Never sends messages."
    ),
    "lead_get": (
        "Read-only detail of one domestic ToC lead or ToB account by id. "
        "lane ('toc' or 'tob') is required. Never sends messages."
    ),
    "suppress_check": (
        "Read-only check against domestic stop-contact / suppression list by email, "
        "domain, lead_id, or contact. Never sends messages."
    ),
    "task_list": (
        "Read-only list of open domestic follow-up actions (due=today|overdue|open). "
        "lane ('toc' or 'tob') is required. Never sends messages."
    ),
    "funnel_report": (
        "Read-only domestic funnel stage counts and recent event aggregates. "
        "lane ('toc' or 'tob') is required. Never sends messages."
    ),
    "draft_get": (
        "Read-only fetch of an outreach draft with a NOT-a-send-authorization disclaimer. "
        "Never sends messages."
    ),
    "inquiry_list": (
        "Read-only list of domestic campaign/landing-page submissions with masked PII. "
        "Never sends messages."
    ),
}


def dispatch(tool: str, dt_db: Path, **kwargs: Any) -> dict[str, Any]:
    handler = HANDLERS.get(tool)
    if handler is None:
        return err("NOT_FOUND", f"Unknown tool: {tool}")
    clean_args = {k: v for k, v in kwargs.items() if v is not None}
    t0 = time.monotonic()
    try:
        res = handler(dt_db, **clean_args)
    except Exception as exc:  # pragma: no cover
        res = err("INTERNAL", f"{type(exc).__name__}: {exc}")
    duration_ms = int((time.monotonic() - t0) * 1000)

    summary = {
        "ok": res.get("ok"),
        "trace_id": (res.get("meta") or {}).get("trace_id"),
        "error_code": (res.get("error") or {}).get("code") if not res.get("ok") else None,
    }
    try:
        audit.log(dt_db, tool=tool, args_summary=clean_args, result_summary=summary)
    except OSError:
        pass
    telemetry.emit(dt_db, tool=tool, args=clean_args, result=res, duration_ms=duration_ms)
    return res


def build_server():
    try:  # mcp 2.x
        from mcp.server.mcpserver import MCPServer as _Server
    except ImportError:
        try:  # mcp 1.x
            from mcp.server.fastmcp import FastMCP as _Server
        except ImportError as exc:  # pragma: no cover
            raise SystemExit(
                "Missing dependency: pip install mcp"
            ) from exc

    assert_no_send_tools(TOOL_NAMES)
    dt_db = require_dt_db()
    app = _Server("qidian-dt")

    @app.tool(name="lead_search", description=TOOL_DESCRIPTIONS["lead_search"])
    def lead_search(
        lane: str,
        stage: Optional[str] = None,
        grade: Optional[str] = None,
        region: Optional[str] = None,
        q: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> str:
        return json.dumps(
            dispatch(
                "lead_search",
                dt_db,
                lane=lane,
                stage=stage,
                grade=grade,
                region=region,
                q=q,
                limit=limit,
            ),
            ensure_ascii=False,
        )

    @app.tool(name="lead_get", description=TOOL_DESCRIPTIONS["lead_get"])
    def lead_get(lane: str, lead_id: str) -> str:
        return json.dumps(
            dispatch("lead_get", dt_db, lane=lane, lead_id=lead_id),
            ensure_ascii=False,
        )

    @app.tool(name="suppress_check", description=TOOL_DESCRIPTIONS["suppress_check"])
    def suppress_check(
        email: Optional[str] = None,
        domain: Optional[str] = None,
        lead_id: Optional[str] = None,
        contact: Optional[str] = None,
    ) -> str:
        return json.dumps(
            dispatch(
                "suppress_check",
                dt_db,
                email=email,
                domain=domain,
                lead_id=lead_id,
                contact=contact,
            ),
            ensure_ascii=False,
        )

    @app.tool(name="task_list", description=TOOL_DESCRIPTIONS["task_list"])
    def task_list(
        lane: str,
        due: str = "today",
        limit: Optional[int] = None,
    ) -> str:
        return json.dumps(
            dispatch("task_list", dt_db, lane=lane, due=due, limit=limit),
            ensure_ascii=False,
        )

    @app.tool(name="funnel_report", description=TOOL_DESCRIPTIONS["funnel_report"])
    def funnel_report(lane: str, days: int = 30) -> str:
        return json.dumps(
            dispatch("funnel_report", dt_db, lane=lane, days=days),
            ensure_ascii=False,
        )

    @app.tool(name="draft_get", description=TOOL_DESCRIPTIONS["draft_get"])
    def draft_get(
        draft_id: Optional[str] = None,
        lead_id: Optional[str] = None,
        lane: Optional[str] = None,
    ) -> str:
        return json.dumps(
            dispatch(
                "draft_get",
                dt_db,
                draft_id=draft_id,
                lead_id=lead_id,
                lane=lane,
            ),
            ensure_ascii=False,
        )

    @app.tool(name="inquiry_list", description=TOOL_DESCRIPTIONS["inquiry_list"])
    def inquiry_list(
        lane: Optional[str] = None,
        since: Optional[str] = None,
        limit: Optional[int] = None,
    ) -> str:
        return json.dumps(
            dispatch("inquiry_list", dt_db, lane=lane, since=since, limit=limit),
            ensure_ascii=False,
        )

    return app


def run_stdio() -> None:
    app = build_server()
    app.run(transport="stdio")
