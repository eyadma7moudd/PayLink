from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from src.db.base import Base
from src.member4.models import MessageTemplate, Notification
from src.member4.services.notification_persistence import process_payment_notification
from src.member4.services.notifications import NotificationService


class Sender:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = 0

    def send(self, recipient, message):
        self.calls += 1
        if self.fail:
            raise RuntimeError("provider unavailable")


def make_session():
    engine = create_engine("sqlite:///:memory:")
    tables = [Base.metadata.tables[name] for name in (
        "message_templates", "notifications", "settlement_files", "settlement_records",
        "reconciliation_reports", "reconciliation_differences", "audit_log", "config_settings")]
    Base.metadata.create_all(engine, tables=tables)
    return Session(engine)


def test_templates_are_used_and_each_channel_is_persisted_independently():
    db = make_session()
    db.add_all([
        MessageTemplate(code="PAYMENT_OUTCOME", channel="sms", body="SMS {reference}: {status}"),
        MessageTemplate(code="PAYMENT_OUTCOME", channel="push", body="Push {reference}: {status}"),
        MessageTemplate(code="PAYMENT_OUTCOME", channel="email", body="Email {reference}: {status}"),
    ])
    db.commit()
    sms, push, email = Sender(), Sender(fail=True), Sender()
    rows = process_payment_notification(db, {
        "payment_reference": "P-100", "status": "Completed",
        "recipients": {"sms": "+201000", "push": "device-1", "email": "customer@example.com"},
    }, NotificationService({"sms": sms, "push": push, "email": email}))
    assert len(rows) == 3
    assert rows[0].payload["message"] == "SMS P-100: Completed"
    assert rows[0].status == "Delivered"
    by_channel = {row.channel: row for row in rows}
    assert by_channel["push"].status == "Undelivered"
    assert by_channel["email"].status == "Delivered"
    assert sms.calls == 1 and push.calls == 4 and email.calls == 1


def test_duplicate_event_does_not_send_twice():
    db = make_session()
    sms, push, email = Sender(), Sender(), Sender()
    service = NotificationService({"sms": sms, "push": push, "email": email})
    event = {"payment_reference": "P-101", "status": "Failed", "recipients": {"sms": "+201000", "push": "device-1", "email": "customer@example.com"}}
    process_payment_notification(db, event, service)
    process_payment_notification(db, event, service)
    assert sms.calls == 1 and push.calls == 1 and email.calls == 1
    assert db.query(Notification).count() == 3


def test_unknown_payment_creates_no_notification_records():
    db = make_session()
    service = NotificationService({"sms": Sender(), "push": Sender()})
    rows = process_payment_notification(db, {"payment_reference": "P-102", "status": "Unknown", "recipients": {}}, service)
    assert rows == []
    assert db.query(Notification).count() == 0


def test_audit_helper_appends_event():
    from src.member4.models import AuditLog
    from src.member4.services.audit import record_audit_event

    db = make_session()
    row = record_audit_event(db, actor_id="system", action="WALLET_CREDITED", entity_type="wallet", entity_reference="W-1", outcome="SUCCESS", details={"amount": "20.00"})
    db.commit()
    assert db.query(AuditLog).filter_by(action="WALLET_CREDITED").one().id == row.id
