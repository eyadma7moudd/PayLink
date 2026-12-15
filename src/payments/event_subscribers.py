import logging

from src.payments.wallet_events import (
    CommissionCredited,
    FundsCaptured,
    FundsHeld,
    FundsReleased,
    WalletCredited,
    WalletDebited,
)

logger = logging.getLogger(__name__)


def handle_wallet_credited(event: WalletCredited):
    logger.info("Wallet %s credited with %s", event.wallet_id, event.amount)


def handle_wallet_debited(event: WalletDebited):
    logger.info("Wallet %s debited with %s", event.wallet_id, event.amount)


def handle_funds_held(event: FundsHeld):
    logger.info("Funds held for payment %s", event.payment_id)


def handle_funds_released(event: FundsReleased):
    logger.info("Funds released for payment %s", event.payment_id)


def handle_funds_captured(event: FundsCaptured):
    logger.info("Funds captured for payment %s", event.payment_id)


def handle_commission_credited(event: CommissionCredited):
    logger.info("Commission credited for payment %s", event.payment_id)