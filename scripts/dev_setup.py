"""Local development only: creates demo users, wallets, and biller data.

Database schema is managed by Alembic migrations.
Run with: python -m scripts.dev_setup
"""

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select

import src.models  # noqa: F401  (registers every model)
from src.core.config import settings
from src.core.security import hash_password
from src.db.session import SessionLocal
from src.models.biller import Biller
from src.models.biller_service import BillerService
from src.models.fee_rule import FeeRule
from src.models.user import User
from src.models.wallet import Wallet
from src.services.ledger_service import record_entry

PASSWORD = "Password123"

# phone, name, role, starting balance
USERS = [
    ("01000000001", "Demo Customer", "CUSTOMER", Decimal("2000.00")),
    ("01000000002", "Demo Support", "SUPPORT", Decimal("0.00")),
    ("01000000003", "Demo Agent", "AGENT", Decimal("0.00")),
    ("01000000004", "Demo Admin", "ADMIN", Decimal("0.00")),
]

# biller code, name, protocol, base url, service code, service type, input field, fee rule, fee params
BILLERS = [
    (
        "ELECTROCO",
        "ElectroCo",
        "REST_JSON",
        settings.ELECTROCO_BASE_URL,
        "ELEC_BILL",
        "ELECTRICITY",
        "meter_number",
        "FIXED",
        {"fee": "5.00"},
    ),
    (
        "AQUACO",
        "AquaCo",
        "SOAP_XML",
        settings.AQUACO_BASE_URL,
        "WATER_BILL",
        "WATER",
        "meter_number",
        "FIXED",
        {"fee": "5.00"},
    ),
    (
        "TOPUPNET",
        "TopUpNet",
        "REST_JSON",
        settings.TOPUPNET_BASE_URL,
        "MOBILE_TOPUP",
        "MOBILE_TOPUP",
        "phone_number",
        "PERCENTAGE",
        {"rate": "0.02", "minimum": "1.00"},
    ),
]


def get_or_create_user(db, phone, name, role, balance):
    user = db.scalar(select(User).where(User.phone_number == phone))
    if user is None:
        user = User(
            full_name=name,
            phone_number=phone,
            email=f"{role.lower()}@paylink.test",
            password_hash=hash_password(PASSWORD),
            role=role,
            status="ACTIVE",
            verification_level="BASIC",
        )
        db.add(user)
        db.flush()

    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    if wallet is None:
        wallet = Wallet(user_id=user.id, currency="EGP")
        db.add(wallet)
        db.flush()
        if balance > 0:
            record_entry(
                db,
                wallet.id,
                f"SEED-{user.id}",
                "TOP_UP",
                "AVAILABLE",
                balance,
            )
    return user


def get_or_create_biller(db, row):
    code, name, protocol, base_url, service_code, service_type, field, fee, fee_params = row

    biller = db.scalar(select(Biller).where(Biller.code == code))
    if biller is None:
        biller = Biller(
            code=code, name=name, protocol=protocol, base_url=base_url, is_active=True
        )
        db.add(biller)
        db.flush()

    else:
        biller.base_url = base_url

    service = db.scalar(
        select(BillerService).where(
            BillerService.biller_id == biller.id, BillerService.code == service_code
        )
    )
    if service is None:
        service = BillerService(
            biller_id=biller.id,
            code=service_code,
            name=f"{name} service",
            service_type=service_type,
            required_fields=[field],
            min_amount=Decimal("5.00"),
            max_amount=Decimal("10000.00"),
            is_active=True,
        )
        db.add(service)
        db.flush()

    if db.scalar(select(FeeRule).where(FeeRule.biller_id == biller.id)) is None:
        db.add(
            FeeRule(
                biller_id=biller.id,
                strategy_type=fee,
                parameters=fee_params,
                updated_at=datetime.now(UTC),
            )
        )
        db.flush()

    return biller, service


def main():

    with SessionLocal() as db:
        users = {
            role: get_or_create_user(db, phone, name, role, balance)
            for phone, name, role, balance in USERS
        }
        services = [get_or_create_biller(db, row) for row in BILLERS]
        db.commit()

        print("Demo data initialized successfully.")
        print("Password for all demo users:", PASSWORD)
        for phone, _, role, _ in USERS:
            print(f"{role:<9}{phone}  id={users[role].id}")
        print()
        for biller, service in services:
            print(f"{biller.code:<10}service_id={service.id}")


if __name__ == "__main__":
    main()