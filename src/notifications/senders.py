"""Default channel senders for SMS, Email, and Push notifications."""

import logging

from src.notifications.ports import (
    ChannelSender,
    NotificationDeliveryError,
    UserContact,
)

logger = logging.getLogger("paylink.notifications.senders")


class LoggingChannelSender:
    """Simulated provider sender that logs deliveries (can be swapped for real gateways)."""

    def __init__(self, channel: str) -> None:
        self._channel = channel

    def send(self, contact: UserContact, message: str) -> None:
        destination = {
            "SMS": contact.phone_number,
            "EMAIL": contact.email,
            "PUSH": contact.device_token or f"user:{contact.user_id}",
        }.get(self._channel)
        if not destination:
            raise NotificationDeliveryError(
                f"No destination available for {self._channel}"
            )
        logger.info("[%s] -> %s: %s", self._channel, destination, message)


def default_channel_senders() -> dict[str, ChannelSender]:
    return {
        "SMS": LoggingChannelSender("SMS"),
        "EMAIL": LoggingChannelSender("EMAIL"),
        "PUSH": LoggingChannelSender("PUSH"),
    }
