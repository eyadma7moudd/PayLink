"""Application composition for the biller API.

The composition root receives infrastructure objects from the host
application. It does not read credentials or open a database connection at
import time.
"""

from dataclasses import dataclass
from datetime import timedelta

from fastapi import FastAPI
from sqlalchemy.orm import Session

from src.billers.biller_repositories import (
    SqlAlchemyBillerRepository,
    SqlAlchemyBillerServiceRepository,
    SqlAlchemyBillInquiryRepository,
    SqlAlchemyCallbackLogRepository,
)
from src.billers.catalog_service import BillerCatalogService, FeeCalculator
from src.integrations.adapters.base import BillerAdapter
from src.integrations.biller_adapter_factory import DefaultBillerAdapterFactory
from src.integrations.callbacks import PaymentCallbackPort
from src.integrations.topupnet_callback_service import TopUpNetCallbackService


@dataclass(frozen=True)
class BillerApplicationServices:
    catalog: BillerCatalogService
    callbacks: TopUpNetCallbackService


def build_biller_services(
    *,
    session: Session,
    adapters: dict[str, BillerAdapter],
    fee_calculator: FeeCalculator,
    payment_callbacks: PaymentCallbackPort,
    inquiry_ttl: timedelta,
) -> BillerApplicationServices:
    """Build all biller services from already-created infrastructure.

    The caller owns the session lifecycle and transaction boundaries. The
    adapter clients and fee calculator are also supplied by the host app,
    keeping credentials and Member 2/Payment Processing logic out of this
    module.
    """

    billers = SqlAlchemyBillerRepository(session)
    services = SqlAlchemyBillerServiceRepository(session)
    inquiries = SqlAlchemyBillInquiryRepository(session)
    logs = SqlAlchemyCallbackLogRepository(session)
    factory = DefaultBillerAdapterFactory(adapters)

    return BillerApplicationServices(
        catalog=BillerCatalogService(
            billers = billers,
            services=services,
            inquiries=inquiries,
            adapter_resolver=factory,
            fee_calculator=fee_calculator,
            inquiry_ttl=inquiry_ttl,
            commit=session.commit,
            rollback=session.rollback,
        ),
        callbacks=TopUpNetCallbackService(
            logs=logs,
            payments=payment_callbacks,
            commit=session.commit,
            rollback=session.rollback,
        ),
    )


def install_biller_services(
    app: FastAPI,
    services: BillerApplicationServices,
) -> None:
    """Expose composed services to the biller router through app state."""

    app.state.biller_catalog_service = services.catalog
    app.state.topupnet_callback_service = services.callbacks
