from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True)
class WalletEvent:
    wallet_id: UUID
    amount: Decimal
    occurred_at: datetime


@dataclass(frozen=True)
class WalletCredited(WalletEvent):
    reference: str


@dataclass(frozen=True)
class WalletDebited(WalletEvent):
    reference: str


@dataclass(frozen=True)
class FundsHeld(WalletEvent):
    payment_id: UUID


@dataclass(frozen=True)
class FundsReleased(WalletEvent):
    payment_id: UUID


@dataclass(frozen=True)
class FundsCaptured(WalletEvent):
    payment_id: UUID


@dataclass(frozen=True)
class CommissionCredited(WalletEvent):
    payment_id: UUID
    agent_id: UUID