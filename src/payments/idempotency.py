import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol
from uuid import UUID

IDEMPOTENCY_TTL = timedelta(hours=24)


class MissingIdempotencyKeyError(ValueError):
    pass


class IdempotencyConflictError(Exception):
    pass

class DuplicateIdempotencyKeyError(Exception):
    """A simultaneous request stored the same (customer, key) first."""

@dataclass(frozen=True)
class IdempotencyRecord:
    customer_id: UUID
    idem_key: str
    request_hash: str
    payment_id: UUID
    expires_at: datetime


class IdempotencyRepository(Protocol):
    def get(self, customer_id: UUID, idem_key: str) -> IdempotencyRecord | None: ...

    def save(self, record: IdempotencyRecord) -> None:
        """Insert, replacing any existing record for the same (customer, key)."""
        ...

def hash_request(payload: dict) -> str:
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), default=str
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class IdempotencyService:
    def __init__(self, repository: IdempotencyRepository):
        self._repo = repository

    def check(
        self,
        customer_id: UUID,
        idem_key: str | None,
        request_hash: str,
        now: datetime,
    ) -> UUID | None:
        if idem_key is None or not idem_key.strip():
            raise MissingIdempotencyKeyError("Idempotency key is required")

        existing = self._repo.get(customer_id, idem_key)

        if existing is None or existing.expires_at <= now:
            return None

        if existing.request_hash != request_hash:
            raise IdempotencyConflictError(
                "Idempotency key was already used with a different request"
            )

        return existing.payment_id

    def record(
        self,
        customer_id: UUID,
        idem_key: str,
        request_hash: str,
        payment_id: UUID,
        now: datetime,
    ) -> None:
        self._repo.save(
            IdempotencyRecord(
                customer_id=customer_id,
                idem_key=idem_key,
                request_hash=request_hash,
                payment_id=payment_id,
                expires_at=now + IDEMPOTENCY_TTL,
            )
        )