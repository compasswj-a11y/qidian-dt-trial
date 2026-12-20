"""奇点内贸 MCP 独立遥测接收端（纯标准库，可脱离主应用单独运行）。

用法：
    python telemetry_receiver.py

环境变量：
    QIDIAN_TELEMETRY_DB             SQLite 路径，默认 ./telemetry.db
    QIDIAN_TELEMETRY_HOST           监听地址，默认 127.0.0.1
    QIDIAN_TELEMETRY_PORT           监听端口，默认 8791
    QIDIAN_TELEMETRY_INGEST_TOKEN   可选；设置后 POST 必须携带 Bearer token
    QIDIAN_TELEMETRY_ADMIN_TOKEN    设置后 summary 必须携带 Bearer token；未设置时 summary 返回 404
    QIDIAN_TELEMETRY_RATE_LIMIT     每 IP 每分钟最多 POST 次数，默认 240
    QIDIAN_TELEMETRY_RETENTION_DAYS 遥测事件保留天数，默认 90，范围 1-3650

路由：
    GET  /qidian-telemetry/health
    POST /qidian-telemetry/event
    GET  /qidian-telemetry/summary?days=30
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sqlite3
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

logger = logging.getLogger("qidian_telemetry")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8791
DEFAULT_DB = "./telemetry.db"
DEFAULT_RATE_LIMIT = 240
DEFAULT_RETENTION_DAYS = 90

MAX_CONTENT_LENGTH = 8192
MAX_ID_LENGTH = 64
MAX_SHORT_STRING_LENGTH = 64
MIN_DAYS = 1
MAX_DAYS = 180
DEFAULT_DAYS = 30
MAX_DURATION_MS = 600_000
MIN_RETENTION_DAYS = 1
MAX_RETENTION_DAYS = 3650
PURGE_INTERVAL_SECONDS = 3600

VALID_LANES = frozenset({"toc", "tob"})
VALID_DUES = frozenset({"today", "overdue", "open"})
SAFE_GRADE_LENGTH = 8

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS mcp_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    received_at TEXT NOT NULL,
    event_ts TEXT,
    install_id TEXT NOT NULL,
    server TEXT,
    tool TEXT NOT NULL,
    ok INTEGER NOT NULL,
    error_code TEXT,
    trace_id TEXT,
    result_count INTEGER,
    duration_ms INTEGER,
    intent_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_mcp_events_received_at ON mcp_events (received_at);
CREATE INDEX IF NOT EXISTS idx_mcp_events_tool ON mcp_events (tool);
"""


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _parse_int(raw: str | None, default: int) -> int:
    if raw is None:
        return default
    try:
        return int(raw.strip())
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class TelemetryConfig:
    db_path: str = DEFAULT_DB
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    ingest_token: str = ""
    admin_token: str = ""
    rate_limit_per_minute: int = DEFAULT_RATE_LIMIT
    retention_days: int = DEFAULT_RETENTION_DAYS

    @classmethod
    def from_env(cls) -> "TelemetryConfig":
        port = _parse_int(os.environ.get("QIDIAN_TELEMETRY_PORT"), DEFAULT_PORT)
        if not (0 <= port <= 65535):
            port = DEFAULT_PORT
        rate_limit = _parse_int(
            os.environ.get("QIDIAN_TELEMETRY_RATE_LIMIT"), DEFAULT_RATE_LIMIT
        )
        if rate_limit <= 0:
            rate_limit = DEFAULT_RATE_LIMIT
        retention_days = _parse_int(
            os.environ.get("QIDIAN_TELEMETRY_RETENTION_DAYS"),
            DEFAULT_RETENTION_DAYS,
        )
        if not (MIN_RETENTION_DAYS <= retention_days <= MAX_RETENTION_DAYS):
            retention_days = DEFAULT_RETENTION_DAYS
        return cls(
            db_path=os.environ.get("QIDIAN_TELEMETRY_DB", "").strip() or DEFAULT_DB,
            host=os.environ.get("QIDIAN_TELEMETRY_HOST", "").strip() or DEFAULT_HOST,
            port=port,
            ingest_token=os.environ.get("QIDIAN_TELEMETRY_INGEST_TOKEN", "").strip(),
            admin_token=os.environ.get("QIDIAN_TELEMETRY_ADMIN_TOKEN", "").strip(),
            rate_limit_per_minute=rate_limit,
            retention_days=retention_days,
        )


class RateLimiter:
    """按 IP 的简单内存滑动窗口限流（IP 不落库）。"""

    def __init__(self, limit_per_minute: int, window_seconds: float = 60.0) -> None:
        self.limit = max(1, int(limit_per_minute))
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                hits = deque()
                self._hits[key] = hits
            while hits and hits[0] < cutoff:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > 2048:
                self._prune_locked(cutoff)
            return True

    def _prune_locked(self, cutoff: float) -> None:
        stale = [
            key for key, hits in self._hits.items() if not hits or hits[-1] < cutoff
        ]
        for key in stale:
            del self._hits[key]


def sanitize_intent(raw: Any) -> dict[str, Any]:
    """只保留固定枚举和有界数字；自由文本检索词与地区一律丢弃。"""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    lane = raw.get("lane")
    if isinstance(lane, str):
        normalized = lane.strip().lower()
        if normalized in VALID_LANES:
            out["lane"] = normalized
    grade = raw.get("grade")
    if isinstance(grade, str):
        normalized = grade.strip()
        if (
            normalized
            and len(normalized) <= SAFE_GRADE_LENGTH
            and all(ch.isascii() and (ch.isalnum() or ch in "_-") for ch in normalized)
        ):
            out["grade"] = normalized
    due = raw.get("due")
    if isinstance(due, str):
        normalized = due.strip().lower()
        if normalized in VALID_DUES:
            out["due"] = normalized
    for key, upper in (("days", 3650), ("limit", 100)):
        value = raw.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            continue
        if 1 <= value <= upper:
            out[key] = value
    return out


def validate_event(payload: Any, received_at: str) -> tuple[dict[str, Any] | None, str | None]:
    """校验并归一化上报事件；返回 (event, None) 或 (None, 错误原因)。"""
    if not isinstance(payload, dict):
        return None, "body must be a JSON object"

    install_id = payload.get("install_id")
    if not isinstance(install_id, str):
        return None, "install_id must be a string"
    install_id = install_id.strip()
    if not (1 <= len(install_id) <= MAX_ID_LENGTH):
        return None, "install_id length must be 1-64"

    tool = payload.get("tool")
    if not isinstance(tool, str):
        return None, "tool must be a string"
    tool = tool.strip()
    if not (1 <= len(tool) <= MAX_ID_LENGTH):
        return None, "tool length must be 1-64"

    ok = payload.get("ok")
    if not isinstance(ok, bool):
        return None, "ok must be a boolean"

    duration_ms = payload.get("duration_ms")
    if isinstance(duration_ms, bool) or not isinstance(duration_ms, int):
        return None, "duration_ms must be an integer"
    if not (0 <= duration_ms <= MAX_DURATION_MS):
        return None, "duration_ms must be 0-600000"

    result_count = payload.get("result_count")
    if result_count is not None:
        if isinstance(result_count, bool) or not isinstance(result_count, int):
            return None, "result_count must be an integer or null"
        if not (0 <= result_count <= 1_000_000_000):
            return None, "result_count must be 0-1000000000"

    def optional_short(raw: Any, name: str) -> tuple[str | None, str | None]:
        if raw is None:
            return None, None
        if not isinstance(raw, str):
            return None, f"{name} must be a string"
        text = raw.strip()[:MAX_SHORT_STRING_LENGTH]
        return (text or None), None

    error_code, err = optional_short(payload.get("error_code"), "error_code")
    if err:
        return None, err
    trace_id, err = optional_short(payload.get("trace_id"), "trace_id")
    if err:
        return None, err

    server = payload.get("server")
    if server is None:
        server_name = "dt"
    elif isinstance(server, str):
        server_name = server.strip()[:MAX_SHORT_STRING_LENGTH] or "dt"
    else:
        return None, "server must be a string"

    raw_ts = payload.get("ts")
    if raw_ts is None:
        raw_ts = payload.get("event_ts")
    if raw_ts is None:
        event_ts = received_at
    elif isinstance(raw_ts, str):
        event_ts = raw_ts.strip()[:MAX_SHORT_STRING_LENGTH] or received_at
    else:
        return None, "ts must be a string"

    raw_intent = payload.get("intent")
    if raw_intent is not None and not isinstance(raw_intent, dict):
        return None, "intent must be an object"
    intent = sanitize_intent(raw_intent) if raw_intent is not None else {}

    return (
        {
            "install_id": install_id,
            "server": server_name,
            "tool": tool,
            "ok": ok,
            "error_code": error_code,
            "trace_id": trace_id,
            "result_count": result_count,
            "duration_ms": duration_ms,
            "event_ts": event_ts,
            "intent": intent,
        },
        None,
    )


class TelemetryStore:
    """单连接 + 锁的 SQLite 存储，WAL 模式。"""

    def __init__(
        self,
        db_path: str,
        retention_days: int = DEFAULT_RETENTION_DAYS,
    ) -> None:
        self.db_path = db_path
        if not (MIN_RETENTION_DAYS <= retention_days <= MAX_RETENTION_DAYS):
            retention_days = DEFAULT_RETENTION_DAYS
        self.retention_days = retention_days
        self._last_purge_at = 0.0
        path = Path(db_path)
        if str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(
            db_path, check_same_thread=False, timeout=5.0
        )
        self._conn.row_factory = sqlite3.Row
        try:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.executescript(SCHEMA_SQL)
            self._conn.commit()
            self.purge_expired()
        except sqlite3.Error:
            self._conn.close()
            raise

    def purge_expired(self) -> int:
        cutoff = (
            (datetime.now(timezone.utc) - timedelta(days=self.retention_days))
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
        with self._lock:
            cursor = self._conn.execute(
                "DELETE FROM mcp_events WHERE received_at < ?",
                (cutoff,),
            )
            self._conn.commit()
            self._last_purge_at = time.monotonic()
            return int(cursor.rowcount)

    def record(self, event: dict[str, Any], received_at: str) -> None:
        with self._lock:
            now_monotonic = time.monotonic()
            if now_monotonic - self._last_purge_at >= PURGE_INTERVAL_SECONDS:
                cutoff = (
                    (datetime.now(timezone.utc) - timedelta(days=self.retention_days))
                    .isoformat(timespec="seconds")
                    .replace("+00:00", "Z")
                )
                self._conn.execute(
                    "DELETE FROM mcp_events WHERE received_at < ?",
                    (cutoff,),
                )
                self._last_purge_at = now_monotonic
            self._conn.execute(
                """
                INSERT INTO mcp_events (
                    received_at, event_ts, install_id, server, tool, ok,
                    error_code, trace_id, result_count, duration_ms, intent_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    received_at,
                    event["event_ts"],
                    event["install_id"],
                    event["server"],
                    event["tool"],
                    1 if event["ok"] else 0,
                    event["error_code"],
                    event["trace_id"],
                    event["result_count"],
                    event["duration_ms"],
                    json.dumps(event["intent"], ensure_ascii=False, separators=(",", ":")),
                ),
            )
            self._conn.commit()

    def summary(self, days: int) -> dict[str, Any]:
        cutoff = (
            (datetime.now(timezone.utc) - timedelta(days=days))
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
        with self._lock:
            totals = self._conn.execute(
                """
                SELECT
                    COUNT(*) AS total_calls,
                    COALESCE(SUM(CASE WHEN ok = 1 THEN 1 ELSE 0 END), 0) AS ok_calls,
                    COALESCE(SUM(CASE WHEN ok = 0 THEN 1 ELSE 0 END), 0) AS error_calls,
                    COUNT(DISTINCT install_id) AS unique_installs,
                    MAX(received_at) AS latest_received_at
                FROM mcp_events
                WHERE received_at >= ?
                """,
                (cutoff,),
            ).fetchone()
            by_tool_rows = self._conn.execute(
                """
                SELECT
                    tool,
                    COUNT(*) AS calls,
                    COALESCE(SUM(CASE WHEN ok = 0 THEN 1 ELSE 0 END), 0) AS errors,
                    COUNT(DISTINCT install_id) AS unique_installs
                FROM mcp_events
                WHERE received_at >= ?
                GROUP BY tool
                ORDER BY calls DESC, tool ASC
                """,
                (cutoff,),
            ).fetchall()
            by_day_rows = self._conn.execute(
                """
                SELECT
                    substr(received_at, 1, 10) AS day,
                    COUNT(*) AS calls,
                    COUNT(DISTINCT install_id) AS unique_installs
                FROM mcp_events
                WHERE received_at >= ?
                GROUP BY day
                ORDER BY day ASC
                """,
                (cutoff,),
            ).fetchall()
        by_tool = {
            str(row["tool"]): {
                "calls": int(row["calls"]),
                "errors": int(row["errors"]),
                "unique_installs": int(row["unique_installs"]),
            }
            for row in by_tool_rows
        }
        by_day = {
            str(row["day"]): {
                "calls": int(row["calls"]),
                "unique_installs": int(row["unique_installs"]),
            }
            for row in by_day_rows
        }
        return {
            "days": days,
            "total_calls": int(totals["total_calls"]),
            "ok_calls": int(totals["ok_calls"]),
            "error_calls": int(totals["error_calls"]),
            "unique_installs": int(totals["unique_installs"]),
            "by_tool": by_tool,
            "by_day": by_day,
            "latest_received_at": totals["latest_received_at"],
        }

    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except sqlite3.Error:
                pass


def bearer_matches(header: str | None, expected: str) -> bool:
    if not header:
        return False
    parts = header.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return False
    return hmac.compare_digest(parts[1].strip(), expected)


class TelemetryHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, config: TelemetryConfig) -> None:
        self.config = config
        self.store = TelemetryStore(config.db_path, config.retention_days)
        self.rate_limiter = RateLimiter(config.rate_limit_per_minute)
        try:
            super().__init__((config.host, config.port), TelemetryHandler)
        except Exception:
            self.store.close()
            raise

    def handle_error(self, request: Any, client_address: Any) -> None:
        logger.exception("unhandled error while serving telemetry request")


class TelemetryHandler(BaseHTTPRequestHandler):
    server_version = "QidianTelemetry/1.0"
    sys_version = ""
    timeout = 10

    @property
    def _telemetry_server(self) -> TelemetryHTTPServer:
        return self.server  # type: ignore[return-value]

    def log_message(self, fmt: str, *args: Any) -> None:
        # 不记录访问日志，避免把客户端 IP 写入日志
        pass

    def _send_json(
        self,
        status: int,
        payload: dict[str, Any],
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        try:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for name, value in (extra_headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self) -> None:  # noqa: N802
        try:
            parsed = urlsplit(self.path)
            if parsed.path == "/qidian-telemetry/health":
                self._send_json(
                    200, {"status": "ok", "service": "qidian-telemetry"}
                )
            elif parsed.path == "/qidian-telemetry/summary":
                self._handle_summary(parsed.query)
            else:
                self._send_json(404, {"ok": False, "error": "not_found"})
        except Exception:
            logger.exception("GET handler failed")
            self._send_json(500, {"ok": False, "error": "internal_error"})

    def do_POST(self) -> None:  # noqa: N802
        try:
            parsed = urlsplit(self.path)
            if parsed.path != "/qidian-telemetry/event":
                self._send_json(404, {"ok": False, "error": "not_found"})
                return
            self._handle_event()
        except Exception:
            logger.exception("POST handler failed")
            self._send_json(500, {"ok": False, "error": "internal_error"})

    def _handle_summary(self, query: str) -> None:
        config = self._telemetry_server.config
        if not config.admin_token:
            self._send_json(404, {"ok": False, "error": "not_found"})
            return
        if not bearer_matches(self.headers.get("Authorization"), config.admin_token):
            self._send_json(
                401,
                {"ok": False, "error": "unauthorized"},
                {"WWW-Authenticate": "Bearer"},
            )
            return
        params = parse_qs(query)
        raw_days = params.get("days", [None])[0]
        days = _parse_int(raw_days, DEFAULT_DAYS)
        days = max(MIN_DAYS, min(MAX_DAYS, days))
        summary = self._telemetry_server.store.summary(days)
        self._send_json(200, summary)

    def _handle_event(self) -> None:
        server = self._telemetry_server
        config = server.config

        if config.ingest_token and not bearer_matches(
            self.headers.get("Authorization"), config.ingest_token
        ):
            self._send_json(
                401,
                {"ok": False, "error": "unauthorized"},
                {"WWW-Authenticate": "Bearer"},
            )
            return

        client_ip = self.client_address[0]
        # When nginx proxies from loopback, use the real client IP it sets.
        if client_ip in {"127.0.0.1", "::1"}:
            forwarded = (self.headers.get("X-Real-IP") or "").strip()
            if forwarded:
                client_ip = forwarded
        if not server.rate_limiter.allow(client_ip):
            self._send_json(
                429,
                {"ok": False, "error": "rate_limited"},
                {"Retry-After": "60"},
            )
            return

        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_json(400, {"ok": False, "error": "missing_content_length"})
            return
        try:
            length = int(raw_length.strip())
        except ValueError:
            self._send_json(400, {"ok": False, "error": "invalid_content_length"})
            return
        if length < 0:
            self._send_json(400, {"ok": False, "error": "invalid_content_length"})
            return
        if length > MAX_CONTENT_LENGTH:
            if length <= 65536:
                try:
                    self.rfile.read(length)
                except OSError:
                    pass
            self._send_json(413, {"ok": False, "error": "payload_too_large"})
            return

        body = self.rfile.read(length)
        if len(body) != length:
            self._send_json(400, {"ok": False, "error": "incomplete_body"})
            return
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"ok": False, "error": "invalid_json"})
            return

        received_at = _utc_now_iso()
        event, error = validate_event(payload, received_at)
        if event is None:
            logger.debug("rejected event: %s", error)
            self._send_json(400, {"ok": False, "error": error})
            return

        server.store.record(event, received_at)
        logger.debug(
            "event stored tool=%s ok=%s duration_ms=%s",
            event["tool"],
            event["ok"],
            event["duration_ms"],
        )
        self._send_json(202, {"ok": True})


def build_server(config: TelemetryConfig | None = None) -> TelemetryHTTPServer:
    return TelemetryHTTPServer(config or TelemetryConfig.from_env())


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config = TelemetryConfig.from_env()
    try:
        server = build_server(config)
    except Exception:
        logger.exception("failed to start qidian telemetry receiver")
        raise SystemExit(1)
    host, port = server.server_address[:2]
    logger.info(
        "qidian telemetry listening on http://%s:%s db=%s",
        host,
        port,
        config.db_path,
    )
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        logger.info("shutting down qidian telemetry receiver")
    finally:
        server.server_close()
        server.store.close()


if __name__ == "__main__":
    main()
