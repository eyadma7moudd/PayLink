from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.security import hash_password
from src.models.user import User
from src.services.wallet_service import create_wallet


def create_agent(db: Session, data) -> User:
    existing_user = db.scalar(
        select(User).where(
            (User.phone_number == data.phone_number)
            | (User.email == data.email)
        )
    )

    if existing_user:
        raise ValueError("Phone number or email is already registered.")

    agent = User(
        full_name=data.full_name,
        phone_number=data.phone_number,
        email=data.email,
        password_hash=hash_password(data.password),
        role="AGENT",
        status="ACTIVE",
    )

    db.add(agent)
    db.flush()

    create_wallet(db, agent.id)

    return agent