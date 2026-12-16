from src.payments.event_publisher import InMemoryEventPublisher
from src.payments.event_subscribers import (
    handle_commission_credited,
    handle_funds_captured,
    handle_funds_held,
    handle_funds_released,
    handle_wallet_credited,
    handle_wallet_debited,
)
from src.payments.wallet_events import (
    CommissionCredited,
    FundsCaptured,
    FundsHeld,
    FundsReleased,
    WalletCredited,
    WalletDebited,
)


def create_event_publisher():
    publisher = InMemoryEventPublisher()

    publisher.subscribe(WalletCredited, handle_wallet_credited)
    publisher.subscribe(WalletDebited, handle_wallet_debited)
    publisher.subscribe(FundsHeld, handle_funds_held)
    publisher.subscribe(FundsReleased, handle_funds_released)
    publisher.subscribe(FundsCaptured, handle_funds_captured)
    publisher.subscribe(CommissionCredited, handle_commission_credited)

    return publisher