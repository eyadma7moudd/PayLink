from typing import Protocol
from uuid import UUID

from src.billers.contracts import (
    BillerServiceView,
    InquiryRequest,
    InquiryResult,
)
from src.payments.ports import BillerGateway, BillerPayRequest, BillerResult


class BillerAdapter(BillerGateway, Protocol):
    """Common interface hiding each biller's external protocol."""

    def inquire(
        self,
        request: InquiryRequest,
    ) -> InquiryResult:
        ...

    def supports(self, service: BillerServiceView) -> bool:
        ...

    def pay(self, request: BillerPayRequest) -> BillerResult:
        ...

    def query_status(
        self,
        biller_service_id: UUID,
        reference: str,
    ) -> BillerResult:
        ...
