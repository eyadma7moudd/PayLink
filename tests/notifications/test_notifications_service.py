from decimal import Decimal
from uuid import UUID, uuid4

from src.events.bus import InMemoryEventBus
from src.models.message_template import MessageTemplate
from src.models.notification import Notification
from src.notifications.observers import NotificationPaymentObserver
from src.notifications.ports import NotificationDeliveryError, UserContact
from src.notifications.service import NotificationService
from src.payments.events import PaymentCompleted
from tests.payments.test_payment_service import Harness


class InMemoryTemplateRepo:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], MessageTemplate] = {}

    def get_by_code_and_channel(self, code: str, channel: str):
        return self.items.get((code, channel))

    def list_all(self):
        return list(self.items.values())

    def save(self, template: MessageTemplate) -> None:
        self.items[(template.code, template.channel)] = template


class InMemoryNotificationRepo:
    def __init__(self) -> None:
        self.items: dict[UUID, Notification] = {}
        self.commits = 0

    def add(self, notification: Notification) -> None:
        self.items[notification.id] = notification

    def get(self, notification_id: UUID):
        return self.items.get(notification_id)

    def list_for_user(self, user_id: UUID, limit: int, offset: int):
        rows = [n for n in self.items.values() if n.user_id == user_id]
        return rows[offset : offset + limit]

    def list_pending_retries(self, max_attempts: int):
        return [
            n
            for n in self.items.values()
            if n.status == "PENDING" and n.attempts < max_attempts
        ]

    def commit(self) -> None:
        self.commits += 1


class FakeContacts:
    def __init__(self, customer_id: UUID) -> None:
        self.contacts = {
            customer_id: UserContact(
                user_id=customer_id,
                phone_number="+201001234567",
                email="sara@example.com",
                device_token="dev-token-1",
            )
        }

    def get_contact(self, user_id: UUID):
        return self.contacts.get(user_id)


class RecordingSender:
    def __init__(self, *, fail_times: int = 0) -> None:
        self.fail_times = fail_times
        self.calls: list[str] = []

    def send(self, contact: UserContact, message: str) -> None:
        self.calls.append(message)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise NotificationDeliveryError("SMS provider down")


def _make_service(
    *, customer_id: UUID, sms_sender: RecordingSender, push_sender: RecordingSender
):
    repo = InMemoryNotificationRepo()
    templates = InMemoryTemplateRepo()
    service = NotificationService(
        notifications=repo,
        templates=templates,
        contacts=FakeContacts(customer_id),
        senders={"SMS": sms_sender, "PUSH": push_sender},
    )
    return service, repo


def test_observer_dispatches_sms_and_push_on_payment_completed():
    sms = RecordingSender()
    push = RecordingSender()
    h = Harness()
    service, repo = _make_service(
        customer_id=h.customer_id, sms_sender=sms, push_sender=push
    )

    bus = InMemoryEventBus()
    observer = NotificationPaymentObserver(service)
    bus.subscribe(PaymentCompleted, observer.on_payment_event)

    h.service._publisher = bus
    payment = h.pay()

    assert payment.state == "Completed"
    assert len(sms.calls) == 1
    assert len(push.calls) == 1
    assert all(n.status == "SENT" for n in repo.items.values())


def test_hard_case_5_sms_down_does_not_reverse_payment_and_retries_3_times():
    """Hard case #5: SMS provider down -> payment completes, SMS retries 3 times, then UNDELIVERED."""
    sms = RecordingSender(fail_times=99)  # always down
    push = RecordingSender()
    h = Harness()
    service, repo = _make_service(
        customer_id=h.customer_id, sms_sender=sms, push_sender=push
    )

    bus = InMemoryEventBus()
    observer = NotificationPaymentObserver(service)
    bus.subscribe(PaymentCompleted, observer.on_payment_event)
    h.service._publisher = bus

    payment = h.pay()

    # Payment still completes and wallet hold is captured
    assert payment.state == "Completed"
    assert payment.id in h.wallet.captured

    sms_notifs = [n for n in repo.items.values() if n.channel == "SMS"]
    push_notifs = [n for n in repo.items.values() if n.channel == "PUSH"]
    assert len(push_notifs) == 1 and push_notifs[0].status == "SENT"
    assert len(sms_notifs) == 1
    sms_notif = sms_notifs[0]
    assert sms_notif.status == "PENDING"
    assert sms_notif.attempts == 1

    # Retry 1 & 2 -> still PENDING
    assert service.retry_pending() == 1
    assert sms_notif.status == "PENDING"
    assert sms_notif.attempts == 2

    assert service.retry_pending() == 1
    assert sms_notif.status == "PENDING"
    assert sms_notif.attempts == 3

    # Retry 3 -> exhausted -> UNDELIVERED
    assert service.retry_pending() == 1
    assert sms_notif.status == "UNDELIVERED"
    assert sms_notif.attempts == 4
    assert service.retry_pending() == 0


def test_sms_succeeds_on_second_retry():
    customer_id = uuid4()
    sms = RecordingSender(fail_times=2)
    push = RecordingSender()
    service, _repo = _make_service(customer_id=customer_id, sms_sender=sms, push_sender=push)

    notifs = service.notify_payment_failed(
        user_id=customer_id,
        payment_id=uuid4(),
        reference="PL-FAIL-1",
        total_amount=Decimal("102.50"),
        reason="AquaCo error 42",
    )
    sms_notif = next(n for n in notifs if n.channel == "SMS")
    assert sms_notif.status == "PENDING"

    service.retry_pending()
    assert sms_notif.status == "PENDING"

    service.retry_pending()
    assert sms_notif.status == "SENT"
    assert sms_notif.attempts == 3
