from datetime import datetime
from typing import Protocol
from uuid import UUID

from src.models.bill_inquiry import BillInquiry
from src.models.biller import Biller
from src.models.biller_service import BillerService
from src.models.callback_log import CallbackLog


class BillerRepository(Protocol):
    def add(self, biller: Biller) -> None:
        ...

    def get(self, biller_id: UUID) -> Biller | None:
        ...

    def get_by_code(self, code: str) -> Biller | None:
        ...

    def list_active(self) -> list[Biller]:
        ...

    def save(self, biller: Biller) -> None:
        ...


class BillerServiceRepository(Protocol):
    def add(self, service: BillerService) -> None:
        ...

    def get(self, service_id: UUID) -> BillerService | None:
        ...

    def get_by_code(self, biller_id: UUID, code: str) -> BillerService | None:
        ...

    def list_active(self, biller_id: UUID | None = None) -> list[BillerService]:
        ...

    def save(self, service: BillerService) -> None:
        ...


class BillInquiryRepository(Protocol):
    def add(self, inquiry: BillInquiry) -> None:
        ...

    def get(self, inquiry_id: UUID) -> BillInquiry | None:
        ...

    def get_valid(
        self,
        inquiry_id: UUID,
        customer_id: UUID,
        now: datetime,
    ) -> BillInquiry | None:
        ...

    def save(self, inquiry: BillInquiry) -> None:
        ...


class CallbackLogRepository(Protocol):
    def add(self, callback: CallbackLog) -> None:
        ...

    def save(self, callback: CallbackLog) -> None:
        ...

    def find_by_provider_callback_id(
        self,
        provider: str,
        callback_id: str,
    ) -> CallbackLog | None:
        ...

