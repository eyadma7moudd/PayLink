from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class WalletBalanceResponse(BaseModel):
    wallet_id: UUID
    currency: str
    available_balance: Decimal
    held_balance: Decimal


class WalletHistoryItem(BaseModel):
    id: UUID
    reference: str
    entry_type: str
    bucket: str
    amount: Decimal
    payment_id: UUID | None
    top_up_id: UUID | None
    hold_id: UUID | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class WalletHistoryResponse(BaseModel):
    wallet_id: UUID
    transactions: list[WalletHistoryItem]