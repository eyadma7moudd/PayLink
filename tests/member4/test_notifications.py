from src.member4.services.notifications import NotificationService


class Sender:
    def __init__(self, failures=0):
        self.failures = failures
        self.calls = 0

    def send(self, recipient, message):
        self.calls += 1
        if self.calls <= self.failures:
            raise RuntimeError("provider unavailable")


def test_only_final_payment_states_notify():
    sender = Sender()
    service = NotificationService({"sms": sender})
    assert service.update({"status": "Unknown", "recipients": {"sms": "010"}}) == []
    assert sender.calls == 0


def test_retries_three_times_after_initial_failure():
    sender = Sender(failures=3)
    result = NotificationService({"sms": sender}).update({"status": "Completed", "reference": "P1", "recipients": {"sms": "010"}})
    assert result[0]["status"] == "Delivered"
    assert result[0]["attempts"] == 4


def test_marks_undelivered_after_four_failed_attempts():
    sender = Sender(failures=10)
    result = NotificationService({"sms": sender}).update({"status": "Failed", "reference": "P2", "recipients": {"sms": "010"}})
    assert result[0]["status"] == "Undelivered"
    assert result[0]["attempts"] == 4


def test_email_channel_is_not_blocked_by_other_channel_outage():
    sms, email, push = Sender(failures=10), Sender(), Sender()
    results = NotificationService({"sms": sms, "email": email, "push": push}).update({
        "status": "Completed", "reference": "P-EMAIL",
        "recipients": {"sms": "+201000", "email": "customer@example.com", "push": "device-1"},
    })
    by_channel = {item["channel"]: item for item in results}
    assert by_channel["sms"]["status"] == "Undelivered"
    assert by_channel["email"]["status"] == "Delivered"
    assert by_channel["push"]["status"] == "Delivered"
