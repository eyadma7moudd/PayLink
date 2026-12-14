"""SQLAlchemy repository implementations for the biller module.

These repositories deliberately do not commit transactions. Transaction
boundaries belong to the application service or request handler that uses
them, which keeps them compatible with the rest of the project.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.bill_inquiry import BillInquiry
from src.models.biller import Biller
from src.models.biller_service import BillerService
from src.models.callback_log import CallbackLog


class SqlAlchemyBillerRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, biller: Biller) -> None:
        self._session.add(biller)

    def get(self, biller_id: UUID) -> Biller | None:
        return self._session.get(Biller, biller_id)

    def get_by_code(self, code: str) -> Biller | None:
        statement = select(Biller).where(Biller.code == code)
        return self._session.scalar(statement)

    def list_active(self) -> list[Biller]:
        statement = select(Biller).where(Biller.is_active.is_(True))
        return list(self._session.scalars(statement).all())

    def save(self, biller: Biller) -> None:
        self._session.add(biller)


class SqlAlchemyBillerServiceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, service: BillerService) -> None:
        self._session.add(service)

    def get(self, service_id: UUID) -> BillerService | None:
        return self._session.get(BillerService, service_id)

    def get_by_code(
        self, biller_id: UUID, code: str
    ) -> BillerService | None:
        statement = select(BillerService).where(
            BillerService.biller_id == biller_id,
            BillerService.code == code,
        )
        return self._session.scalar(statement)

    def list_active(self, biller_id: UUID | None = None) -> list[BillerService]:
        conditions = [BillerService.is_active.is_(True)]
        if biller_id is not None:
            conditions.append(BillerService.biller_id == biller_id)

        statement = select(BillerService).where(*conditions)
        return list(self._session.scalars(statement).all())

    def save(self, service: BillerService) -> None:
        self._session.add(service)


class SqlAlchemyBillInquiryRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, inquiry: BillInquiry) -> None:
        self._session.add(inquiry)

    def get(self, inquiry_id: UUID) -> BillInquiry | None:
        return self._session.get(BillInquiry, inquiry_id)

    def get_valid(
        self,
        inquiry_id: UUID,
        customer_id: UUID,
        now: datetime,
    ) -> BillInquiry | None:
        statement = select(BillInquiry).where(
            BillInquiry.id == inquiry_id,
            BillInquiry.customer_id == customer_id,
            BillInquiry.expires_at > now,
        )
        return self._session.scalar(statement)

    def save(self, inquiry: BillInquiry) -> None:
        self._session.add(inquiry)


class SqlAlchemyCallbackLogRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, callback: CallbackLog) -> None:
        self._session.add(callback)

    def save(self, callback: CallbackLog) -> None:
        self._session.add(callback)

    def find_by_provider_callback_id(
        self,
        provider: str,
        callback_id: str,
    ) -> CallbackLog | None:
        statement = select(CallbackLog).where(
            CallbackLog.provider == provider,
            CallbackLog.callback_id == callback_id,
        )
        return self._session.scalar(statement)
