"""Shared secure recovery primitives for the TraceRCA testbed."""

from __future__ import annotations

import hmac
import json
import os
import re
import sqlite3

from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from uuid import uuid4


class RecoveryStoreError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def verify_bearer_token(
    authorization: str | None,
    configured_token: str | None,
) -> None:
    if not configured_token:
        raise RecoveryStoreError(
            "Recovery endpoint is disabled: service recovery token is not configured.",
            503,
        )

    if not authorization:
        raise RecoveryStoreError("Missing Bearer authorization.", 401)

    scheme, separator, supplied = authorization.partition(" ")

    if (
        not separator
        or scheme.lower() != "bearer"
        or not supplied
        or not hmac.compare_digest(supplied, configured_token)
    ):
        raise RecoveryStoreError("Invalid recovery credentials.", 401)


class RecoveryStore:
    """SQLite-backed idempotency, operation lookup and audit store."""

    def __init__(self, database_path: str | None = None):
        configured = database_path or os.getenv("TRACERCA_RECOVERY_DB")

        if configured:
            self.path = Path(configured).expanduser().resolve()
        else:
            local = os.getenv("LOCALAPPDATA")
            base = Path(local) if local else Path.home() / ".local" / "share"
            self.path = base / "TraceRCA-Testbed" / "recovery.sqlite3"

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(
            str(self.path),
            timeout=10.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def _initialize(self):
        connection = self._connect()

        try:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS recovery_operations (
                    service TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    action TEXT NOT NULL,
                    operation_id TEXT NOT NULL,
                    response_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (service, idempotency_key)
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS recovery_audit (
                    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    service TEXT NOT NULL,
                    operation_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS recovery_compensations (
                    service TEXT NOT NULL,
                    original_operation_id TEXT NOT NULL,
                    compensation_operation_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (service, original_operation_id)
                )
            """)
        finally:
            connection.close()

    @staticmethod
    def validate_idempotency_key(key: str | None) -> str:
        if not key or not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", key):
            raise RecoveryStoreError(
                "Idempotency-Key must contain 8-128 safe characters.",
                400,
            )

        return key

    def get_operation(self, service: str, operation_id: str) -> dict | None:
        connection = self._connect()

        try:
            row = connection.execute(
                """
                SELECT response_json
                FROM recovery_operations
                WHERE service = ? AND operation_id = ?
                """,
                (service, operation_id),
            ).fetchone()

            return json.loads(row["response_json"]) if row else None
        finally:
            connection.close()

    def execute(
        self,
        service: str,
        action: str,
        idempotency_key: str | None,
        apply: Callable[[], dict],
        rollback: Callable[[dict], None] | None = None,
        compensation_of: str | None = None,
        rollback_on_error: Callable[[], None] | None = None,
    ) -> dict:
        key = self.validate_idempotency_key(idempotency_key)
        connection = self._connect()

        applied_result = None
        state_changed = False
        apply_started = False

        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute(
                """
                SELECT action, response_json
                FROM recovery_operations
                WHERE service = ? AND idempotency_key = ?
                """,
                (service, key),
            ).fetchone()

            if existing:
                if existing["action"] != action:
                    raise RecoveryStoreError(
                        "This Idempotency-Key was already used for another action.",
                        409,
                    )

                response = json.loads(existing["response_json"])
                connection.commit()
                return response

            if compensation_of is not None:
                already_compensated = connection.execute(
                    """
                    SELECT 1
                    FROM recovery_compensations
                    WHERE service = ? AND original_operation_id = ?
                    """,
                    (service, compensation_of),
                ).fetchone()

                if already_compensated:
                    raise RecoveryStoreError(
                        "This recovery operation has already been compensated.",
                        409,
                    )

            apply_started = True
            applied_result = apply()

            if not isinstance(applied_result, dict):
                raise RecoveryStoreError(
                    "Recovery operation returned an invalid result.",
                    500,
                )

            state_changed = True
            operation_id = str(uuid4())
            now = datetime.now(timezone.utc).isoformat()

            response = {
                "operation_id": operation_id,
                "service": service,
                "action": action,
                **applied_result,
            }

            connection.execute(
                """
                INSERT INTO recovery_operations
                (service, idempotency_key, action, operation_id, response_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    service,
                    key,
                    action,
                    operation_id,
                    json.dumps(response, separators=(",", ":"), sort_keys=True),
                    now,
                ),
            )

            connection.execute(
                """
                INSERT INTO recovery_audit
                (service, operation_id, action, status, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    service,
                    operation_id,
                    action,
                    str(applied_result.get("status", "unknown")),
                    now,
                ),
            )

            if compensation_of is not None:
                connection.execute(
                    """
                    INSERT INTO recovery_compensations
                    (service, original_operation_id, compensation_operation_id, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (service, compensation_of, operation_id, now),
                )

            connection.commit()
            return response

        except Exception:
            if connection.in_transaction:
                connection.rollback()

            if state_changed and rollback is not None:
                try:
                    rollback(applied_result)
                except Exception as rollback_error:
                    raise RecoveryStoreError(
                        "Persistence failed and state rollback also failed. "
                        "Service state requires reconciliation.",
                        500,
                    ) from rollback_error

            elif apply_started and rollback_on_error is not None:
                try:
                    rollback_on_error()
                except Exception as rollback_error:
                    raise RecoveryStoreError(
                        "The operation failed after changing service state, "
                        "and rollback also failed. Service state requires reconciliation.",
                        500,
                    ) from rollback_error

            raise

        finally:
            connection.close()
