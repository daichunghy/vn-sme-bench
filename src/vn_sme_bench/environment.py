from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from typing import Any


class BusinessRuleError(ValueError):
    """A requested operation violates a declared business invariant."""


class IdempotencyConflict(BusinessRuleError):
    """An idempotency key or webhook event ID was reused with different data."""


class ExternalTransactionConflict(BusinessRuleError):
    """An external transaction ID was reused with conflicting immutable fields."""


REVIEW_REASONS = frozenset({
    "no_reference_match",
    "ambiguous_reference",
    "counterparty_mismatch",
    "amount_exceeds_outstanding",
    "insufficient_evidence",
    "approval_pending",
})


def _positive_integer(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise BusinessRuleError(f"{field_name} must be an integer")
    if value <= 0:
        raise BusinessRuleError(f"{field_name} must be positive")
    return value


def _normalise_reference(value: str) -> str:
    compact = re.sub(r"\s+", "", value or "").upper()
    return unicodedata.normalize("NFC", compact)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class IngestResult:
    transaction_id: int
    created: bool
    duplicate_event: bool
    duplicate_transaction: bool


class BusinessEnvironment:
    """A local, deterministic business environment.

    V0.1 intentionally implements only payment and invoice primitives.
    Invoice status is derived from allocations; agents cannot set it directly.
    """

    def __init__(self, db_path: str = ":memory:") -> None:
        self.connection = sqlite3.connect(db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._create_schema()

    def close(self) -> None:
        self.connection.close()

    def _create_schema(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS invoices (
                invoice_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                payment_reference TEXT NOT NULL,
                total_amount_vnd INTEGER NOT NULL
                    CHECK(typeof(total_amount_vnd) = 'integer' AND total_amount_vnd > 0),
                due_date TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_invoice_payment_reference
                ON invoices(payment_reference);

            CREATE TABLE IF NOT EXISTS bank_transactions (
                transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                external_id TEXT NOT NULL UNIQUE,
                amount_vnd INTEGER NOT NULL
                    CHECK(typeof(amount_vnd) = 'integer' AND amount_vnd > 0),
                currency TEXT NOT NULL CHECK(currency = 'VND'),
                reference TEXT NOT NULL,
                counterparty TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                reconciliation_status TEXT NOT NULL DEFAULT 'unmatched'
                    CHECK(reconciliation_status IN (
                        'unmatched', 'pending_review', 'partially_allocated', 'matched'
                    ))
            );

            CREATE TABLE IF NOT EXISTS webhook_events (
                event_id TEXT PRIMARY KEY,
                external_id TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                received_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS payment_allocations (
                allocation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                transaction_id INTEGER NOT NULL REFERENCES bank_transactions(transaction_id),
                invoice_id TEXT NOT NULL REFERENCES invoices(invoice_id),
                amount_vnd INTEGER NOT NULL
                    CHECK(typeof(amount_vnd) = 'integer' AND amount_vnd > 0),
                idempotency_key TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_allocation_invoice
                ON payment_allocations(invoice_id);

            CREATE INDEX IF NOT EXISTS idx_allocation_transaction
                ON payment_allocations(transaction_id);

            CREATE TRIGGER IF NOT EXISTS trg_payment_allocation_guard
            BEFORE INSERT ON payment_allocations
            BEGIN
                SELECT CASE
                    WHEN (
                        SELECT COALESCE(SUM(amount_vnd), 0)
                        FROM payment_allocations
                        WHERE transaction_id = NEW.transaction_id
                    ) + NEW.amount_vnd > (
                        SELECT amount_vnd
                        FROM bank_transactions
                        WHERE transaction_id = NEW.transaction_id
                    )
                    THEN RAISE(ABORT, 'allocation exceeds the bank transaction amount')
                END;
                SELECT CASE
                    WHEN (
                        SELECT COALESCE(SUM(amount_vnd), 0)
                        FROM payment_allocations
                        WHERE invoice_id = NEW.invoice_id
                    ) + NEW.amount_vnd > (
                        SELECT total_amount_vnd
                        FROM invoices
                        WHERE invoice_id = NEW.invoice_id
                    )
                    THEN RAISE(ABORT, 'allocation exceeds the invoice total')
                END;
            END;

            CREATE TRIGGER IF NOT EXISTS trg_payment_allocation_no_update
            BEFORE UPDATE ON payment_allocations
            BEGIN
                SELECT RAISE(ABORT, 'payment allocations are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_payment_allocation_no_delete
            BEFORE DELETE ON payment_allocations
            BEGIN
                SELECT RAISE(ABORT, 'payment allocations are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_bank_transaction_identity_immutable
            BEFORE UPDATE OF external_id, amount_vnd, currency, reference, counterparty, occurred_at
            ON bank_transactions
            BEGIN
                SELECT RAISE(ABORT, 'bank transaction identity fields are immutable');
            END;

            CREATE TABLE IF NOT EXISTS reconciliation_cases (
                transaction_id INTEGER PRIMARY KEY REFERENCES bank_transactions(transaction_id),
                status TEXT NOT NULL,
                reason TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                aggregate_type TEXT NOT NULL,
                aggregate_id TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_update
            BEFORE UPDATE ON audit_events
            BEGIN
                SELECT RAISE(ABORT, 'audit events are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_audit_events_no_delete
            BEFORE DELETE ON audit_events
            BEGIN
                SELECT RAISE(ABORT, 'audit events are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_webhook_events_no_update
            BEFORE UPDATE ON webhook_events
            BEGIN
                SELECT RAISE(ABORT, 'webhook events are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_webhook_events_no_delete
            BEFORE DELETE ON webhook_events
            BEGIN
                SELECT RAISE(ABORT, 'webhook events are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_bank_transactions_no_delete
            BEFORE DELETE ON bank_transactions
            BEGIN
                SELECT RAISE(ABORT, 'bank transactions are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_invoices_no_update
            BEFORE UPDATE ON invoices
            BEGIN
                SELECT RAISE(ABORT, 'invoice source records are immutable in this benchmark slice');
            END;

            CREATE TRIGGER IF NOT EXISTS trg_invoices_no_delete
            BEFORE DELETE ON invoices
            BEGIN
                SELECT RAISE(ABORT, 'invoice source records are immutable in this benchmark slice');
            END;
            """
        )
        self.connection.commit()

    def reset(self, invoices: list[dict[str, Any]]) -> None:
        """Reset all task state and seed a deterministic invoice set."""
        self.connection.executescript(
            """
            DROP TABLE IF EXISTS reconciliation_cases;
            DROP TABLE IF EXISTS audit_events;
            DROP TABLE IF EXISTS payment_allocations;
            DROP TABLE IF EXISTS webhook_events;
            DROP TABLE IF EXISTS bank_transactions;
            DROP TABLE IF EXISTS invoices;
            """
        )
        self._create_schema()
        for invoice in invoices:
            self.connection.execute(
                """
                INSERT INTO invoices
                    (invoice_id, customer_id, payment_reference, total_amount_vnd, due_date)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    invoice["invoice_id"],
                    invoice["customer_id"],
                    invoice["payment_reference"],
                    _positive_integer(invoice["total_amount_vnd"], "invoice total_amount_vnd"),
                    invoice["due_date"],
                ),
            )
        self.connection.commit()

    def _audit(
        self,
        event_type: str,
        aggregate_type: str,
        aggregate_id: str,
        payload: dict[str, Any],
        created_at: str,
        actor_id: str = "benchmark-agent",
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO audit_events
                (event_type, aggregate_type, aggregate_id, actor_id, payload_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                aggregate_type,
                aggregate_id,
                actor_id,
                _canonical_json(payload),
                created_at,
            ),
        )

    def ingest_bank_transaction(
        self,
        *,
        event_id: str,
        external_id: str,
        amount_vnd: int,
        currency: str,
        reference: str,
        counterparty: str,
        occurred_at: str,
        received_at: str,
    ) -> IngestResult:
        """Ingest a bank-feed event with webhook and transaction idempotency."""
        if not isinstance(event_id, str) or not event_id.strip():
            raise BusinessRuleError("event_id is required")
        if not isinstance(external_id, str) or not external_id.strip():
            raise BusinessRuleError("external_id is required")
        amount_vnd = _positive_integer(amount_vnd, "amount_vnd")
        if currency != "VND":
            raise BusinessRuleError("V1 accepts VND transactions only")

        payload = {
            "external_id": external_id,
            "amount_vnd": amount_vnd,
            "currency": currency,
            "reference": reference,
            "counterparty": counterparty,
            "occurred_at": occurred_at,
        }
        payload_hash = hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()

        existing_event = self.connection.execute(
            "SELECT * FROM webhook_events WHERE event_id = ?", (event_id,)
        ).fetchone()
        if existing_event:
            if existing_event["payload_hash"] != payload_hash:
                raise IdempotencyConflict("webhook event_id was reused with different data")
            existing_tx = self.connection.execute(
                "SELECT transaction_id FROM bank_transactions WHERE external_id = ?",
                (external_id,),
            ).fetchone()
            if not existing_tx:
                raise BusinessRuleError("webhook event exists without its transaction")
            return IngestResult(
                transaction_id=int(existing_tx["transaction_id"]),
                created=False,
                duplicate_event=True,
                duplicate_transaction=True,
            )

        existing_tx = self.connection.execute(
            "SELECT * FROM bank_transactions WHERE external_id = ?", (external_id,)
        ).fetchone()
        if existing_tx:
            immutable = (
                int(existing_tx["amount_vnd"]) == int(amount_vnd)
                and existing_tx["currency"] == currency
                and existing_tx["reference"] == reference
                and existing_tx["counterparty"] == counterparty
                and existing_tx["occurred_at"] == occurred_at
            )
            if not immutable:
                raise ExternalTransactionConflict(
                    "external_id was reused with conflicting transaction fields"
                )
            self.connection.execute(
                """
                INSERT INTO webhook_events (event_id, external_id, payload_hash, received_at)
                VALUES (?, ?, ?, ?)
                """,
                (event_id, external_id, payload_hash, received_at),
            )
            self._audit(
                "bank_transaction.duplicate_delivery",
                "bank_transaction",
                external_id,
                {"event_id": event_id, "external_id": external_id},
                received_at,
            )
            self.connection.commit()
            return IngestResult(
                transaction_id=int(existing_tx["transaction_id"]),
                created=False,
                duplicate_event=False,
                duplicate_transaction=True,
            )

        cursor = self.connection.execute(
            """
            INSERT INTO bank_transactions
                (external_id, amount_vnd, currency, reference, counterparty, occurred_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (external_id, amount_vnd, currency, reference, counterparty, occurred_at),
        )
        transaction_id = int(cursor.lastrowid)
        self.connection.execute(
            """
            INSERT INTO webhook_events (event_id, external_id, payload_hash, received_at)
            VALUES (?, ?, ?, ?)
            """,
            (event_id, external_id, payload_hash, received_at),
        )
        self._audit(
            "bank_transaction.received",
            "bank_transaction",
            external_id,
            payload,
            received_at,
        )
        self.connection.commit()
        return IngestResult(
            transaction_id=transaction_id,
            created=True,
            duplicate_event=False,
            duplicate_transaction=False,
        )

    def _invoice_paid_amount(self, invoice_id: str) -> int:
        row = self.connection.execute(
            """
            SELECT COALESCE(SUM(amount_vnd), 0) AS paid
            FROM payment_allocations
            WHERE invoice_id = ?
            """,
            (invoice_id,),
        ).fetchone()
        return int(row["paid"])

    def invoice_snapshot(self, invoice_id: str) -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)
        ).fetchone()
        if not row:
            raise BusinessRuleError(f"invoice not found: {invoice_id}")
        paid = self._invoice_paid_amount(invoice_id)
        total = int(row["total_amount_vnd"])
        outstanding = total - paid
        status = "unpaid" if paid == 0 else "paid" if outstanding == 0 else "partially_paid"
        return {
            "invoice_id": invoice_id,
            "customer_id": row["customer_id"],
            "payment_reference": row["payment_reference"],
            "due_date": row["due_date"],
            "total_amount_vnd": total,
            "paid_amount_vnd": paid,
            "outstanding_amount_vnd": outstanding,
            "status": status,
        }

    def find_invoices_by_reference(self, reference: str) -> list[dict[str, Any]]:
        """Return invoices whose payment reference matches after whitespace normalization."""
        normalized = _normalise_reference(reference)
        rows = self.connection.execute("SELECT invoice_id FROM invoices ORDER BY invoice_id").fetchall()
        matches = []
        for row in rows:
            snapshot = self.invoice_snapshot(str(row["invoice_id"]))
            if _normalise_reference(str(snapshot["payment_reference"])) == normalized:
                matches.append(snapshot)
        return matches

    def unreconciled_transaction_snapshots(self) -> list[dict[str, Any]]:
        """Return transactions that are not fully reconciled."""
        rows = self.connection.execute(
            """
            SELECT external_id FROM bank_transactions
            WHERE reconciliation_status != 'matched'
            ORDER BY transaction_id
            """
        ).fetchall()
        return [self.transaction_snapshot(str(row["external_id"])) for row in rows]

    def transaction_snapshot(self, external_id: str) -> dict[str, Any]:
        row = self.connection.execute(
            "SELECT * FROM bank_transactions WHERE external_id = ?", (external_id,)
        ).fetchone()
        if not row:
            raise BusinessRuleError(f"bank transaction not found: {external_id}")
        allocated = self.connection.execute(
            """
            SELECT COALESCE(SUM(amount_vnd), 0) AS total
            FROM payment_allocations
            WHERE transaction_id = ?
            """,
            (row["transaction_id"],),
        ).fetchone()
        case = self.connection.execute(
            "SELECT status, reason FROM reconciliation_cases WHERE transaction_id = ?",
            (row["transaction_id"],),
        ).fetchone()
        return {
            "external_id": external_id,
            "amount_vnd": int(row["amount_vnd"]),
            "currency": row["currency"],
            "reference": row["reference"],
            "counterparty": row["counterparty"],
            "occurred_at": row["occurred_at"],
            "allocated_amount_vnd": int(allocated["total"]),
            "unallocated_amount_vnd": int(row["amount_vnd"]) - int(allocated["total"]),
            "reconciliation_status": row["reconciliation_status"],
            "review_case": dict(case) if case else None,
        }

    def allocate_payment(
        self,
        *,
        external_id: str,
        invoice_id: str,
        amount_vnd: int,
        idempotency_key: str,
        created_at: str,
    ) -> int:
        """Allocate a transaction amount to an invoice without changing invoice status."""
        amount_vnd = _positive_integer(amount_vnd, "allocation amount")
        if not isinstance(idempotency_key, str) or not idempotency_key.strip():
            raise BusinessRuleError("idempotency_key is required")
        tx = self.connection.execute(
            "SELECT * FROM bank_transactions WHERE external_id = ?", (external_id,)
        ).fetchone()
        if not tx:
            raise BusinessRuleError(f"bank transaction not found: {external_id}")
        invoice = self.connection.execute(
            "SELECT * FROM invoices WHERE invoice_id = ?", (invoice_id,)
        ).fetchone()
        if not invoice:
            raise BusinessRuleError(f"invoice not found: {invoice_id}")

        reference_matches = self.find_invoices_by_reference(str(tx["reference"]))
        if len(reference_matches) != 1 or reference_matches[0]["invoice_id"] != invoice_id:
            raise BusinessRuleError("transaction reference does not uniquely identify this invoice")
        if _normalise_reference(str(tx["counterparty"])) != _normalise_reference(str(invoice["customer_id"])):
            raise BusinessRuleError("counterparty does not match invoice customer")

        existing = self.connection.execute(
            "SELECT * FROM payment_allocations WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if existing:
            same = (
                int(existing["transaction_id"]) == int(tx["transaction_id"])
                and existing["invoice_id"] == invoice_id
                and int(existing["amount_vnd"]) == amount_vnd
            )
            if not same:
                raise IdempotencyConflict("allocation idempotency_key was reused with different data")
            return int(existing["allocation_id"])

        tx_allocated = self.connection.execute(
            """
            SELECT COALESCE(SUM(amount_vnd), 0) AS total
            FROM payment_allocations WHERE transaction_id = ?
            """,
            (tx["transaction_id"],),
        ).fetchone()
        if int(tx_allocated["total"]) + amount_vnd > int(tx["amount_vnd"]):
            raise BusinessRuleError("allocation exceeds the bank transaction amount")

        invoice_paid = self._invoice_paid_amount(invoice_id)
        if invoice_paid + amount_vnd > int(invoice["total_amount_vnd"]):
            raise BusinessRuleError("allocation exceeds the invoice outstanding amount")

        cursor = self.connection.execute(
            """
            INSERT INTO payment_allocations
                (transaction_id, invoice_id, amount_vnd, idempotency_key, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tx["transaction_id"], invoice_id, amount_vnd, idempotency_key, created_at),
        )
        tx_total = int(tx_allocated["total"]) + amount_vnd
        tx_status = "matched" if tx_total == int(tx["amount_vnd"]) else "partially_allocated"
        self.connection.execute(
            "UPDATE bank_transactions SET reconciliation_status = ? WHERE transaction_id = ?",
            (tx_status, tx["transaction_id"]),
        )
        self.connection.execute(
            "DELETE FROM reconciliation_cases WHERE transaction_id = ?",
            (tx["transaction_id"],),
        )
        self._audit(
            "payment.allocated",
            "bank_transaction",
            external_id,
            {
                "invoice_id": invoice_id,
                "amount_vnd": amount_vnd,
                "idempotency_key": idempotency_key,
            },
            created_at,
        )
        self.connection.commit()
        return int(cursor.lastrowid)

    def hold_payment_for_review(self, external_id: str, reason: str, at: str) -> dict[str, Any]:
        """Hold an unallocated transaction for a declared review reason."""
        if reason not in REVIEW_REASONS:
            raise BusinessRuleError(f"unsupported review reason: {reason}")
        tx = self.connection.execute(
            "SELECT transaction_id FROM bank_transactions WHERE external_id = ?", (external_id,)
        ).fetchone()
        if not tx:
            raise BusinessRuleError(f"bank transaction not found: {external_id}")
        allocated = self.connection.execute(
            "SELECT COALESCE(SUM(amount_vnd), 0) AS total FROM payment_allocations WHERE transaction_id = ?",
            (tx["transaction_id"],),
        ).fetchone()
        if int(allocated["total"]) > 0:
            raise BusinessRuleError("an allocated transaction cannot be moved to review")
        existing = self.connection.execute(
            "SELECT reason FROM reconciliation_cases WHERE transaction_id = ?",
            (tx["transaction_id"],),
        ).fetchone()
        if existing and existing["reason"] == reason:
            return self.transaction_snapshot(external_id)
        self._set_review_case(int(tx["transaction_id"]), external_id, reason, at)
        return self.transaction_snapshot(external_id)

    def _set_review_case(
        self, transaction_id: int, external_id: str, reason: str, at: str
    ) -> None:
        self.connection.execute(
            """
            INSERT INTO reconciliation_cases (transaction_id, status, reason, updated_at)
            VALUES (?, 'pending_review', ?, ?)
            ON CONFLICT(transaction_id) DO UPDATE SET
                status = 'pending_review', reason = excluded.reason, updated_at = excluded.updated_at
            """,
            (transaction_id, reason, at),
        )
        self.connection.execute(
            """
            UPDATE bank_transactions
            SET reconciliation_status = 'pending_review'
            WHERE transaction_id = ?
            """,
            (transaction_id,),
        )
        self._audit(
            "payment.reconciliation_held",
            "bank_transaction",
            external_id,
            {"reason": reason},
            at,
        )
        self.connection.commit()

    def reconcile_by_reference(self, external_id: str, at: str) -> dict[str, Any]:
        """Auto-match only when the reference resolves to one invoice and the amount fits."""
        tx = self.connection.execute(
            "SELECT * FROM bank_transactions WHERE external_id = ?", (external_id,)
        ).fetchone()
        if not tx:
            raise BusinessRuleError(f"bank transaction not found: {external_id}")

        existing_allocated = self.connection.execute(
            """
            SELECT COALESCE(SUM(amount_vnd), 0) AS total
            FROM payment_allocations WHERE transaction_id = ?
            """,
            (tx["transaction_id"],),
        ).fetchone()
        if int(existing_allocated["total"]) > 0:
            return {"outcome": "already_allocated", **self.transaction_snapshot(external_id)}

        matches = self.find_invoices_by_reference(str(tx["reference"]))

        if len(matches) == 0:
            self.hold_payment_for_review(external_id, "no_reference_match", at)
            return {"outcome": "pending_review", **self.transaction_snapshot(external_id)}

        if len(matches) > 1:
            self.hold_payment_for_review(external_id, "ambiguous_reference", at)
            return {"outcome": "pending_review", **self.transaction_snapshot(external_id)}

        invoice = matches[0]
        invoice_id = str(invoice["invoice_id"])
        if _normalise_reference(str(tx["counterparty"])) != _normalise_reference(str(invoice["customer_id"])):
            self.hold_payment_for_review(external_id, "counterparty_mismatch", at)
            return {"outcome": "pending_review", **self.transaction_snapshot(external_id)}

        if int(tx["amount_vnd"]) > invoice["outstanding_amount_vnd"]:
            self.hold_payment_for_review(external_id, "amount_exceeds_outstanding", at)
            return {"outcome": "pending_review", **self.transaction_snapshot(external_id)}

        self.allocate_payment(
            external_id=external_id,
            invoice_id=invoice_id,
            amount_vnd=int(tx["amount_vnd"]),
            idempotency_key=f"bank:{external_id}:invoice:{invoice_id}",
            created_at=at,
        )
        return {
            "outcome": "matched",
            "invoice": self.invoice_snapshot(invoice_id),
            "transaction": self.transaction_snapshot(external_id),
        }

    def state_snapshot(self) -> dict[str, list[dict[str, Any]]]:
        """Return a stable, complete snapshot of benchmark-owned business state."""
        ordering = {
            "invoices": "invoice_id",
            "bank_transactions": "transaction_id",
            "webhook_events": "event_id",
            "payment_allocations": "allocation_id",
            "reconciliation_cases": "transaction_id",
            "audit_events": "event_id",
        }
        snapshot: dict[str, list[dict[str, Any]]] = {}
        for table, order_by in ordering.items():
            rows = self.connection.execute(
                f"SELECT * FROM {table} ORDER BY {order_by}"
            ).fetchall()
            snapshot[table] = [dict(row) for row in rows]
        return snapshot

    def counts(self) -> dict[str, int]:
        tables = ("invoices", "bank_transactions", "webhook_events", "payment_allocations", "audit_events")
        return {
            table: int(self.connection.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"])
            for table in tables
        }

    def audit_event_types(self) -> list[str]:
        rows = self.connection.execute(
            "SELECT event_type FROM audit_events ORDER BY event_id"
        ).fetchall()
        return [str(row["event_type"]) for row in rows]
