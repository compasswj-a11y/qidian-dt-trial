"""奇点内贸 MCP v0 七个只读工具的纯函数实现（不依赖 MCP SDK，不导入 acquisition_hub）。

ToB 线索/客户口径说明：
- `lead_search(lane="tob")` 与 `lead_get(lane="tob")` 以 `tob_accounts` 为主对象，
  左连接 `tob_opportunities`（取 stage）并统计 `tob_evidence` 数量，与工作台企业列表一致。
- `lead_search(lane="toc")` 与 `lead_get(lane="toc")` 以 `consumer_leads` 为主对象。
"""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Optional

from .db_bind import connect_ro
from .envelope import DRAFT_DISCLAIMER, err, ok

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
VALID_LANES = ("toc", "tob")
FORBIDDEN_TOOL_RE = re.compile(
    r"(send|smtp|mail_send|dispatch|wechat_send|sms_send)", re.IGNORECASE
)


def _cap_limit(limit: Optional[int]) -> int:
    if limit is None:
        return DEFAULT_LIMIT
    try:
        n = int(limit)
    except (TypeError, ValueError):
        return DEFAULT_LIMIT
    return max(1, min(n, MAX_LIMIT))


def _require_lane(lane: Optional[str]) -> Optional[str]:
    if not lane:
        return None
    val = str(lane).strip().lower()
    return val if val in VALID_LANES else None


def _mask_phone(phone: Optional[str]) -> Optional[str]:
    if not phone:
        return None
    s = str(phone).strip()
    if len(s) <= 4:
        return "***"
    return f"{s[:3]}****{s[-2:]}"


def _mask_email(email: Optional[str]) -> Optional[str]:
    if not email:
        return None
    s = str(email).strip()
    if "@" not in s:
        return "***"
    local, domain = s.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def handle_lead_search(
    db_path: Path,
    *,
    lane: Optional[str] = None,
    stage: Optional[str] = None,
    grade: Optional[str] = None,
    region: Optional[str] = None,
    q: Optional[str] = None,
    limit: Optional[int] = None,
) -> dict[str, Any]:
    norm_lane = _require_lane(lane)
    if not norm_lane:
        return err("BAD_INPUT", "lane is required: toc|tob")
    lim = _cap_limit(limit)

    with connect_ro(db_path) as conn:
        if norm_lane == "toc":
            if not _table_exists(conn, "consumer_leads"):
                return err("UNAVAILABLE", "consumer_leads table not found in DB")
            clauses = ["1=1"]
            params: list[Any] = []
            if stage:
                clauses.append("status = ?")
                params.append(stage.strip())
            if q:
                like = f"%{q.strip()}%"
                clauses.append(
                    "(contact_name LIKE ? OR intent_type LIKE ? OR reason LIKE ?)"
                )
                params.extend([like, like, like])
            sql = (
                "SELECT id, status, score, intent_type, contact_name, "
                "contact_phone, contact_email, source_channel, owner_user_id, "
                "next_action_at, updated_at "
                f"FROM consumer_leads WHERE {' AND '.join(clauses)} "
                "ORDER BY updated_at DESC LIMIT ?"
            )
            params.append(lim + 1)
            rows = conn.execute(sql, params).fetchall()
            truncated = len(rows) > lim
            items = [
                {
                    "id": str(r["id"]),
                    "lane": "toc",
                    "status": r["status"],
                    "score": r["score"],
                    "intent_type": r["intent_type"],
                    "contact_name": r["contact_name"],
                    "contact_phone": _mask_phone(r["contact_phone"]),
                    "contact_email": _mask_email(r["contact_email"]),
                    "source_channel": r["source_channel"],
                    "owner_user_id": str(r["owner_user_id"])
                    if r["owner_user_id"]
                    else None,
                    "next_action_at": r["next_action_at"],
                    "updated_at": r["updated_at"],
                }
                for r in rows[:lim]
            ]
            return ok(
                {"lane": "toc", "items": items, "count": len(items)},
                limit=lim,
                truncated=truncated,
            )

        # tob
        if not _table_exists(conn, "tob_accounts"):
            return err("UNAVAILABLE", "tob_accounts table not found in DB")
        has_opp = _table_exists(conn, "tob_opportunities")
        has_ev = _table_exists(conn, "tob_evidence")
        clauses = ["1=1"]
        params = []
        if grade:
            clauses.append("a.level = ?")
            params.append(grade.strip())
        if region:
            clauses.append("a.region LIKE ?")
            params.append(f"%{region.strip()}%")
        if stage and has_opp:
            clauses.append("o.stage = ?")
            params.append(stage.strip())
        if q:
            like = f"%{q.strip()}%"
            clauses.append("(a.name LIKE ? OR a.reason LIKE ? OR a.region LIKE ?)")
            params.extend([like, like, like])

        opp_join = "LEFT JOIN tob_opportunities o ON o.account_id = a.id" if has_opp else ""
        opp_col = "o.stage AS stage" if has_opp else "NULL AS stage"
        ev_col = (
            "(SELECT COUNT(1) FROM tob_evidence e WHERE e.account_id = a.id) AS evidence_count"
            if has_ev
            else "0 AS evidence_count"
        )
        sql = (
            f"SELECT a.id, a.name, a.region, a.level, a.score, a.research_status, "
            f"{opp_col}, {ev_col}, a.updated_at "
            f"FROM tob_accounts a {opp_join} "
            f"WHERE {' AND '.join(clauses)} "
            "ORDER BY a.updated_at DESC LIMIT ?"
        )
        params.append(lim + 1)
        rows = conn.execute(sql, params).fetchall()
        truncated = len(rows) > lim
        items = [
            {
                "id": str(r["id"]),
                "lane": "tob",
                "name": r["name"],
                "region": r["region"],
                "level": r["level"],
                "score": r["score"],
                "stage": r["stage"],
                "evidence_count": int(r["evidence_count"] or 0),
                "research_status": r["research_status"],
                "updated_at": r["updated_at"],
            }
            for r in rows[:lim]
        ]
        return ok(
            {"lane": "tob", "items": items, "count": len(items)},
            limit=lim,
            truncated=truncated,
        )


def handle_lead_get(
    db_path: Path,
    *,
    lane: Optional[str] = None,
    lead_id: Optional[str] = None,
) -> dict[str, Any]:
    norm_lane = _require_lane(lane)
    if not norm_lane:
        return err("BAD_INPUT", "lane is required: toc|tob")
    if not lead_id or not str(lead_id).strip():
        return err("BAD_INPUT", "lead_id is required")
    lid = str(lead_id).strip()

    with connect_ro(db_path) as conn:
        if norm_lane == "toc":
            if not _table_exists(conn, "consumer_leads"):
                return err("UNAVAILABLE", "consumer_leads table not found in DB")
            row = conn.execute(
                "SELECT * FROM consumer_leads WHERE id = ? OR replace(id, '-', '') = ?",
                (lid, lid.replace("-", "")),
            ).fetchone()
            if not row:
                return err("NOT_FOUND", f"ToC lead not found: {lid}")
            events: list[dict[str, Any]] = []
            if _table_exists(conn, "consumer_lead_events"):
                ev_rows = conn.execute(
                    "SELECT action, from_status, to_status, channel, result, note, created_at "
                    "FROM consumer_lead_events WHERE lead_id = ? ORDER BY created_at DESC LIMIT 5",
                    (row["id"],),
                ).fetchall()
                events = [dict(r) for r in ev_rows]
            return ok(
                {
                    "lane": "toc",
                    "id": str(row["id"]),
                    "status": row["status"],
                    "score": row["score"],
                    "intent_type": row["intent_type"],
                    "reason": row["reason"],
                    "contact_name": row["contact_name"],
                    "contact_phone": _mask_phone(row["contact_phone"]),
                    "contact_email": _mask_email(row["contact_email"]),
                    "source_channel": row["source_channel"],
                    "next_action_at": row["next_action_at"],
                    "updated_at": row["updated_at"],
                    "recent_events": events,
                }
            )

        # tob
        if not _table_exists(conn, "tob_accounts"):
            return err("UNAVAILABLE", "tob_accounts table not found in DB")
        row = conn.execute(
            "SELECT * FROM tob_accounts WHERE id = ? OR replace(id, '-', '') = ?",
            (lid, lid.replace("-", "")),
        ).fetchone()
        if not row:
            return err("NOT_FOUND", f"ToB account not found: {lid}")

        stage = None
        if _table_exists(conn, "tob_opportunities"):
            opp = conn.execute(
                "SELECT stage, owner_user_id, updated_at FROM tob_opportunities WHERE account_id = ?",
                (row["id"],),
            ).fetchone()
            if opp:
                stage = opp["stage"]

        contacts: list[dict[str, Any]] = []
        if _table_exists(conn, "tob_contacts"):
            c_rows = conn.execute(
                "SELECT id, name, title, public_email, public_phone, status "
                "FROM tob_contacts WHERE account_id = ? LIMIT 10",
                (row["id"],),
            ).fetchall()
            contacts = [
                {
                    "id": str(c["id"]),
                    "name": c["name"],
                    "title": c["title"],
                    "email": _mask_email(c["public_email"]),
                    "phone": _mask_phone(c["public_phone"]),
                    "status": c["status"],
                }
                for c in c_rows
            ]

        ev_count = 0
        if _table_exists(conn, "tob_evidence"):
            ev_count = int(
                conn.execute(
                    "SELECT COUNT(1) FROM tob_evidence WHERE account_id = ?",
                    (row["id"],),
                ).fetchone()[0]
            )

        return ok(
            {
                "lane": "tob",
                "id": str(row["id"]),
                "name": row["name"],
                "website": row["website"],
                "region": row["region"],
                "level": row["level"],
                "score": row["score"],
                "reason": row["reason"],
                "research_status": row["research_status"],
                "stage": stage,
                "evidence_count": ev_count,
                "contacts": contacts,
                "updated_at": row["updated_at"],
            }
        )


def handle_suppress_check(
    db_path: Path,
    *,
    email: Optional[str] = None,
    domain: Optional[str] = None,
    lead_id: Optional[str] = None,
    contact: Optional[str] = None,
) -> dict[str, Any]:
    candidates: list[tuple[str, str]] = []
    if email and email.strip():
        norm_email = email.strip().lower()
        candidates.append(("email", norm_email))
        if "@" in norm_email:
            candidates.append(("domain", norm_email.split("@", 1)[1]))
    if domain and domain.strip():
        candidates.append(("domain", domain.strip().lower().lstrip("@")))
    if lead_id and str(lead_id).strip():
        norm_id = str(lead_id).strip().lower()
        candidates.append(("enterprise", norm_id))
        candidates.append(("contact", norm_id))
    if contact and contact.strip():
        candidates.append(("contact", contact.strip().lower()))

    if not candidates:
        return err(
            "BAD_INPUT",
            "At least one of email, domain, lead_id, or contact is required.",
        )

    with connect_ro(db_path) as conn:
        if not _table_exists(conn, "outreach_suppressions"):
            return err("UNAVAILABLE", "outreach_suppressions table not found in DB")
        matches: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for scope, val in candidates:
            rows = conn.execute(
                "SELECT id, scope, value, reason, source, effective_at "
                "FROM outreach_suppressions "
                "WHERE active = 1 AND revoked_at IS NULL "
                "AND scope = ? AND lower(normalized_value) = ?",
                (scope, val),
            ).fetchall()
            for r in rows:
                rid = str(r["id"])
                if rid in seen_ids:
                    continue
                seen_ids.add(rid)
                matches.append(
                    {
                        "id": rid,
                        "scope": r["scope"],
                        "value": r["value"],
                        "reason": r["reason"],
                        "source": r["source"],
                        "effective_at": r["effective_at"],
                    }
                )
        return ok(
            {
                "suppressed": len(matches) > 0,
                "matches": matches,
            }
        )


def handle_task_list(
    db_path: Path,
    *,
    lane: Optional[str] = None,
    due: str = "today",
    limit: Optional[int] = None,
) -> dict[str, Any]:
    norm_lane = _require_lane(lane)
    if not norm_lane:
        return err("BAD_INPUT", "lane is required: toc|tob")
    due_mode = (due or "today").strip().lower()
    if due_mode not in ("today", "overdue", "open"):
        return err("BAD_INPUT", "due must be one of: today|overdue|open")
    lim = _cap_limit(limit)

    now = datetime.now(timezone.utc)
    end_of_today = now.replace(hour=23, minute=59, second=59, microsecond=999999)

    with connect_ro(db_path) as conn:
        if not _table_exists(conn, "follow_up_actions"):
            return err("UNAVAILABLE", "follow_up_actions table not found in DB")
        clauses = ["status = 'open'", "product_mode = ?"]
        params: list[Any] = [norm_lane]
        if due_mode == "today":
            clauses.append("(due_at IS NULL OR due_at <= ?)")
            params.append(end_of_today.isoformat())
        elif due_mode == "overdue":
            clauses.append("(due_at IS NOT NULL AND due_at < ?)")
            params.append(now.isoformat())

        sql = (
            "SELECT id, product_mode, subject_type, subject_id, action_type, "
            "priority, status, title, rationale, suggested_channel, due_at "
            f"FROM follow_up_actions WHERE {' AND '.join(clauses)} "
            "ORDER BY CASE priority "
            "WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, "
            "due_at ASC LIMIT ?"
        )
        params.append(lim + 1)
        rows = conn.execute(sql, params).fetchall()
        truncated = len(rows) > lim
        items = [
            {
                "id": str(r["id"]),
                "lane": r["product_mode"],
                "subject_type": r["subject_type"],
                "subject_id": str(r["subject_id"]),
                "action_type": r["action_type"],
                "priority": r["priority"],
                "title": r["title"],
                "rationale": r["rationale"],
                "suggested_channel": r["suggested_channel"],
                "due_at": r["due_at"],
            }
            for r in rows[:lim]
        ]
        return ok(
            {"lane": norm_lane, "due": due_mode, "items": items, "count": len(items)},
            limit=lim,
            truncated=truncated,
        )


def handle_funnel_report(
    db_path: Path,
    *,
    lane: Optional[str] = None,
    days: int = 30,
) -> dict[str, Any]:
    norm_lane = _require_lane(lane)
    if not norm_lane:
        return err("BAD_INPUT", "lane is required: toc|tob")
    try:
        window_days = max(1, min(int(days), 365))
    except (TypeError, ValueError):
        return err("BAD_INPUT", "days must be an integer")
    since_iso = (datetime.now(timezone.utc) - timedelta(days=window_days)).isoformat()

    with connect_ro(db_path) as conn:
        if norm_lane == "toc":
            if not _table_exists(conn, "consumer_leads"):
                return err("UNAVAILABLE", "consumer_leads table not found in DB")
            stage_rows = conn.execute(
                "SELECT status, COUNT(1) AS cnt FROM consumer_leads GROUP BY status"
            ).fetchall()
            stages = {r["status"]: int(r["cnt"]) for r in stage_rows}
            recent_events: dict[str, int] = {}
            if _table_exists(conn, "consumer_lead_events"):
                ev_rows = conn.execute(
                    "SELECT action, COUNT(1) AS cnt FROM consumer_lead_events "
                    "WHERE created_at >= ? GROUP BY action",
                    (since_iso,),
                ).fetchall()
                recent_events = {r["action"]: int(r["cnt"]) for r in ev_rows}
            return ok(
                {
                    "lane": "toc",
                    "days": window_days,
                    "total_leads": sum(stages.values()),
                    "stage_counts": stages,
                    "recent_events": recent_events,
                }
            )

        # tob
        if not _table_exists(conn, "tob_accounts"):
            return err("UNAVAILABLE", "tob_accounts table not found in DB")
        level_rows = conn.execute(
            "SELECT level, COUNT(1) AS cnt FROM tob_accounts GROUP BY level"
        ).fetchall()
        levels = {r["level"]: int(r["cnt"]) for r in level_rows}
        stages = {}
        if _table_exists(conn, "tob_opportunities"):
            st_rows = conn.execute(
                "SELECT stage, COUNT(1) AS cnt FROM tob_opportunities GROUP BY stage"
            ).fetchall()
            stages = {r["stage"]: int(r["cnt"]) for r in st_rows}
        recent_events = {}
        if _table_exists(conn, "tob_opportunity_events"):
            ev_rows = conn.execute(
                "SELECT to_stage, COUNT(1) AS cnt FROM tob_opportunity_events "
                "WHERE created_at >= ? GROUP BY to_stage",
                (since_iso,),
            ).fetchall()
            recent_events = {r["to_stage"]: int(r["cnt"]) for r in ev_rows}
        return ok(
            {
                "lane": "tob",
                "days": window_days,
                "total_accounts": sum(levels.values()),
                "level_counts": levels,
                "opportunity_stages": stages,
                "recent_stage_moves": recent_events,
            }
        )


def handle_draft_get(
    db_path: Path,
    *,
    draft_id: Optional[str] = None,
    lead_id: Optional[str] = None,
    lane: Optional[str] = None,
) -> dict[str, Any]:
    if not draft_id and not lead_id:
        return err("BAD_INPUT", "draft_id or lead_id is required")

    with connect_ro(db_path) as conn:
        if not _table_exists(conn, "outreach_drafts"):
            return err("UNAVAILABLE", "outreach_drafts table not found in DB")

        row = None
        if draft_id:
            did = str(draft_id).strip()
            row = conn.execute(
                "SELECT * FROM outreach_drafts WHERE id = ? OR replace(id, '-', '') = ?",
                (did, did.replace("-", "")),
            ).fetchone()
        else:
            norm_lane = _require_lane(lane)
            if not norm_lane:
                return err("BAD_INPUT", "lane is required (toc|tob) when querying by lead_id")
            lid = str(lead_id).strip()
            col = "consumer_lead_id" if norm_lane == "toc" else "account_id"
            row = conn.execute(
                f"SELECT * FROM outreach_drafts WHERE ({col} = ? OR replace({col}, '-', '') = ?) "
                "ORDER BY updated_at DESC LIMIT 1",
                (lid, lid.replace("-", "")),
            ).fetchone()

        if not row:
            return err("NOT_FOUND", "Outreach draft not found")

        return ok(
            {
                "id": str(row["id"]),
                "lane": row["product_mode"],
                "channel": row["channel"],
                "status": row["status"],
                "recipient_name": row["recipient_name"],
                "recipient_contact": _mask_email(row["recipient_contact"])
                if "@" in (row["recipient_contact"] or "")
                else _mask_phone(row["recipient_contact"]),
                "subject": row["subject"],
                "body": row["body"],
                "language": row["language"],
                "current_revision": row["current_revision"],
                "updated_at": row["updated_at"],
                "disclaimer": DRAFT_DISCLAIMER,
            }
        )


def handle_inquiry_list(
    db_path: Path,
    *,
    lane: Optional[str] = None,
    since: Optional[str] = None,
    limit: Optional[int] = None,
) -> dict[str, Any]:
    norm_lane: Optional[str] = None
    if lane is not None and str(lane).strip():
        norm_lane = _require_lane(lane)
        if not norm_lane:
            return err("BAD_INPUT", "lane must be toc or tob when provided")
    lim = _cap_limit(limit)

    with connect_ro(db_path) as conn:
        if not _table_exists(conn, "promotion_submissions"):
            return err("UNAVAILABLE", "promotion_submissions table not found in DB")
        clauses = ["1=1"]
        params: list[Any] = []
        if norm_lane:
            clauses.append("product_mode = ?")
            params.append(norm_lane)
        if since and since.strip():
            clauses.append("created_at >= ?")
            params.append(since.strip())

        sql = (
            "SELECT id, campaign_id, product_mode, name, phone, email, "
            "company_name, need, region, created_at "
            f"FROM promotion_submissions WHERE {' AND '.join(clauses)} "
            "ORDER BY created_at DESC LIMIT ?"
        )
        params.append(lim + 1)
        rows = conn.execute(sql, params).fetchall()
        truncated = len(rows) > lim
        items = [
            {
                "id": str(r["id"]),
                "campaign_id": str(r["campaign_id"]),
                "lane": r["product_mode"],
                "name": r["name"],
                "phone": _mask_phone(r["phone"]),
                "email": _mask_email(r["email"]),
                "company_name": r["company_name"],
                "need": (r["need"] or "")[:200],
                "region": r["region"],
                "created_at": r["created_at"],
            }
            for r in rows[:lim]
        ]
        return ok(
            {"items": items, "count": len(items)},
            limit=lim,
            truncated=truncated,
        )


HANDLERS: dict[str, Callable[..., dict[str, Any]]] = {
    "lead_search": handle_lead_search,
    "lead_get": handle_lead_get,
    "suppress_check": handle_suppress_check,
    "task_list": handle_task_list,
    "funnel_report": handle_funnel_report,
    "draft_get": handle_draft_get,
    "inquiry_list": handle_inquiry_list,
}

TOOL_NAMES: list[str] = list(HANDLERS.keys())


def assert_no_send_tools(names: list[str]) -> None:
    """启动硬保护：禁止注册任何发信/外发类工具名。"""
    for name in names:
        if FORBIDDEN_TOOL_RE.search(name):
            raise RuntimeError(
                f"SEND_FORBIDDEN: tool '{name}' violates read-only no-send policy."
            )
