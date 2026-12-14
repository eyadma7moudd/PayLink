from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.billers.biller_repositories import (
    SqlAlchemyBillerRepository,
    SqlAlchemyBillerServiceRepository,
    SqlAlchemyBillInquiryRepository,
    SqlAlchemyCallbackLogRepository,
)
from src.db.base import Base
from src.models.bill_inquiry import BillInquiry
from src.models.biller import Biller
from src.models.biller_service import BillerService
from src.models.callback_log import CallbackLog
from src.models.user import User


def make_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return Session(engine)


def make_biller(active=True):
    return Biller(
        id=uuid4(),
        code="ELECTROCO",
        name="ElectroCo",
        protocol="REST_JSON",
        base_url="https://electro.example",
        is_active=active,
    )


def make_service(biller_id, active=True):
    return BillerService(
        id=uuid4(),
        biller_id=biller_id,
        code="ELECTRICITY",
        name="Electricity",
        service_type="ELECTRICITY",
        required_fields=["meter_number"],
        min_amount=Decimal("5.00"),
        max_amount=Decimal("10000.00"),
        is_active=active,
    )


def test_biller_repository_persists_and_filters_active_billers():
    with make_session() as session:
        active = make_biller()
        inactive = make_biller()
        inactive.code = "AQUACO"
        inactive.is_active = False
        repository = SqlAlchemyBillerRepository(session)
        repository.add(active)
        repository.add(inactive)
        session.commit()

        assert repository.get(active.id).code == "ELECTROCO"
        assert repository.get_by_code("AQUACO").id == inactive.id
        assert [item.id for item in repository.list_active()] == [active.id]


def test_service_repository_filters_by_biller_and_active_status():
    with make_session() as session:
        biller = make_biller()
        other_biller = make_biller()
        other_biller.code = "AQUACO"
        active = make_service(biller.id)
        inactive = make_service(biller.id, active=False)
        inactive.code = "OLD_SERVICE"
        other = make_service(other_biller.id)
        other.code = "WATER"
        session.add_all([biller, other_biller, active, inactive, other])
        session.commit()
        repository = SqlAlchemyBillerServiceRepository(session)

        assert [item.id for item in repository.list_active(biller.id)] == [active.id]
        assert [item.id for item in repository.list_active()] == [active.id, other.id]


def test_inquiry_repository_returns_only_unexpired_customer_inquiries():
    with make_session() as session:
        user = User(
            id=uuid4(),
            full_name="Customer",
            phone_number="01000000000",
            email="customer@example.com",
            password_hash="hash",
            role="CUSTOMER",
            status="ACTIVE",
        )
        biller = make_biller()
        service = make_service(biller.id)
        valid = BillInquiry(
            id=uuid4(),
            biller_service_id=service.id,
            customer_id=user.id,
            input_values={"meter_number": "123"},
            bill_amount=Decimal("100.00"),
            fee_amount=Decimal("2.00"),
            total_amount=Decimal("102.00"),
            status="VALID",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
            biller_reference="EC-1",
        )
        expired = BillInquiry(
            id=uuid4(),
            biller_service_id=service.id,
            customer_id=user.id,
            input_values={"meter_number": "456"},
            bill_amount=Decimal("50.00"),
            fee_amount=Decimal("2.00"),
            total_amount=Decimal("52.00"),
            status="VALID",
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
            biller_reference="EC-2",
        )
        session.add_all([user, biller, service, valid, expired])
        session.commit()
        repository = SqlAlchemyBillInquiryRepository(session)

        result = repository.get_valid(valid.id, user.id, datetime.now(UTC))

        assert result.id == valid.id
        assert repository.get_valid(expired.id, user.id, datetime.now(UTC)) is None


def test_callback_log_repository_finds_provider_callback_id():
    with make_session() as session:
        callback = CallbackLog(
            id=uuid4(),
            provider="TOPUPNET",
            callback_id="callback-1",
            payment_reference="PL-1",
            payload={"status": "success"},
            result="ACCEPTED",
            is_duplicate=False,
        )
        repository = SqlAlchemyCallbackLogRepository(session)
        repository.add(callback)
        session.commit()

        found = repository.find_by_provider_callback_id("TOPUPNET", "callback-1")

        assert found.id == callback.id
        assert repository.find_by_provider_callback_id("TOPUPNET", "missing") is None
